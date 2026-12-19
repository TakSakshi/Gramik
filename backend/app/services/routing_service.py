import logging
from typing import Any, Dict, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Agent,
    Cluster,
    ClusterMember,
    Conversation,
    Location,
    Message,
    Retailer,
    RetailerCluster,
)
from app.services.alert_service import parse_recipient_phones
from app.services.config_service import get_config_value
from app.services.messaging import SimulatorProvider, get_messaging_provider

logger = logging.getLogger(__name__)


def find_relevant_cluster_for_retailer(
    db: Session,
    retailer: Retailer,
    sku_id: Optional[int] = None,
) -> Optional[Cluster]:
    """Identify the most relevant active cluster for a retailer and optional SKU."""
    q = (
        db.query(Cluster)
        .join(RetailerCluster, RetailerCluster.cluster_id == Cluster.id)
        .filter(RetailerCluster.retailer_id == retailer.id, Cluster.is_active.is_(True))
    )
    if sku_id is not None:
        matched = q.filter(Cluster.sku_id == sku_id).first()
        if matched:
            return matched

    first_linked = q.first()
    if first_linked:
        return first_linked

    # Fallback: cluster in retailer's district
    q_dist = (
        db.query(Cluster)
        .join(ClusterMember, ClusterMember.cluster_id == Cluster.id)
        .join(Location, Location.id == ClusterMember.location_id)
        .filter(Cluster.is_active.is_(True), Location.district == retailer.district)
    )
    if sku_id is not None:
        matched_dist = q_dist.filter(Cluster.sku_id == sku_id).first()
        if matched_dist:
            return matched_dist

    return q_dist.first() or db.query(Cluster).filter(Cluster.is_active.is_(True)).first()


def find_least_loaded_active_agent(db: Session, exclude_agent_id: Optional[int] = None) -> Optional[Agent]:
    """Pick an active agent with the fewest open/waiting/active conversations."""
    q = db.query(Agent).filter(Agent.active.is_(True))
    if exclude_agent_id is not None:
        q = q.filter(Agent.id != exclude_agent_id)
    agents = q.order_by(Agent.id.asc()).all()
    if not agents:
        return None

    open_counts = dict(
        db.query(Conversation.agent_id, func.count(Conversation.id))
        .filter(
            Conversation.agent_id.isnot(None),
            Conversation.status.in_(["OPEN", "WAITING_AGENT", "ACTIVE"]),
        )
        .group_by(Conversation.agent_id)
        .all()
    )
    # Prefer role='agent' over admin when tied
    return min(agents, key=lambda a: (open_counts.get(a.id, 0), 0 if a.role == "agent" else 1, a.id))


def assign_agent_to_conversation(
    db: Session,
    conversation: Conversation,
    sku_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Route a retailer conversation to the cluster's assigned agent.
    If that agent is inactive or missing, reassign to the least-loaded active agent
    while preserving the cluster association and logging the reassignment.
    """
    retailer = db.query(Retailer).filter(Retailer.id == conversation.retailer_id).first()
    cluster = find_relevant_cluster_for_retailer(db, retailer, sku_id=sku_id) if retailer else None

    target_agent: Optional[Agent] = None
    reassigned = False
    reason = "cluster_agent"

    if cluster and cluster.agent_id:
        candidate = db.query(Agent).filter(Agent.id == cluster.agent_id).first()
        if candidate and candidate.active:
            target_agent = candidate
        else:
            reassigned = True
            reason = f"cluster_agent_inactive (agent_id={cluster.agent_id})"

    if target_agent is None:
        target_agent = find_least_loaded_active_agent(db)
        if not reassigned:
            reason = "least_loaded_fallback"

    if target_agent is None:
        raise ValueError("No active agents available for routing")

    conversation.agent_id = target_agent.id
    conversation.status = "WAITING_AGENT"
    conversation.state = "WAITING_AGENT"
    ctx = dict(conversation.context_json or {})
    if cluster:
        ctx["routed_cluster_id"] = cluster.id
        ctx["routed_cluster_label"] = cluster.label
    if reassigned:
        ctx["reassignment_note"] = f"Reassigned to {target_agent.name} because {reason}"
        logger.info(
            "Conversation %s reassigned to agent %s (%s) [cluster_id=%s]",
            conversation.id,
            target_agent.id,
            reason,
            cluster.id if cluster else None,
        )
    conversation.context_json = ctx
    db.flush()

    return {
        "conversation_id": conversation.id,
        "agent": target_agent,
        "cluster": cluster,
        "reassigned": reassigned,
        "reason": reason,
    }


def send_agent_reply(
    db: Session,
    conversation_id: int,
    agent_id: int,
    body: str,
) -> Dict[str, Any]:
    """Persist an agent reply, deliver through active MessagingProvider, and update conversation."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise ValueError("Conversation not found")

    retailer = db.query(Retailer).filter(Retailer.id == conv.retailer_id).first()
    if not retailer:
        raise ValueError("Retailer not found")

    if conv.agent_id is None:
        conv.agent_id = agent_id

    provider = get_messaging_provider(db)
    if provider.name == "twilio":
        only_group = (get_config_value(db, "twilio_only_broadcast_group") or "true").lower() == "true"
        group_phones = parse_recipient_phones(get_config_value(db, "whatsapp_alert_recipients"))
        if only_group and group_phones and retailer.phone not in group_phones:
            provider = SimulatorProvider()
    send_res = provider.send_message(retailer.phone, body)

    msg = Message(
        conversation_id=conv.id,
        retailer_id=retailer.id,
        agent_id=agent_id,
        direction="OUTBOUND",
        body=body,
        provider=send_res.provider,
        wa_message_id=send_res.wa_message_id,
        delivery_status=send_res.status,
    )
    db.add(msg)
    conv.status = "ACTIVE"
    conv.state = "AGENT_ACTIVE"
    db.commit()
    db.refresh(msg)
    db.refresh(conv)

    return {
        "message": msg,
        "conversation": conv,
    }
