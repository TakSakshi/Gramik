from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Cluster, Conversation, Message, Retailer, RetailerCluster
from app.schemas import AgentStatusUpdate
from app.security import get_current_agent

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("")
def list_agents(
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    agents = db.query(Agent).order_by(Agent.id.asc()).all()
    out = []
    for ag in agents:
        clusters = db.query(Cluster).filter(Cluster.agent_id == ag.id, Cluster.is_active.is_(True)).all()
        cluster_ids = [c.id for c in clusters]
        retailer_count = (
            db.query(func.count(func.distinct(RetailerCluster.retailer_id)))
            .filter(RetailerCluster.cluster_id.in_(cluster_ids))
            .scalar()
            if cluster_ids
            else 0
        )
        open_convs = (
            db.query(func.count(Conversation.id))
            .filter(Conversation.agent_id == ag.id, Conversation.status.in_(["OPEN", "WAITING_AGENT", "ACTIVE"]))
            .scalar()
            or 0
        )
        waiting_convs = (
            db.query(func.count(Conversation.id))
            .filter(Conversation.agent_id == ag.id, Conversation.status == "WAITING_AGENT")
            .scalar()
            or 0
        )
        active_convs = (
            db.query(func.count(Conversation.id))
            .filter(Conversation.agent_id == ag.id, Conversation.status == "ACTIVE")
            .scalar()
            or 0
        )
        resolved_convs = (
            db.query(func.count(Conversation.id))
            .filter(Conversation.agent_id == ag.id, Conversation.status == "RESOLVED")
            .scalar()
            or 0
        )
        out.append(
            {
                "id": ag.id,
                "name": ag.name,
                "phone": ag.phone,
                "email": ag.email,
                "role": ag.role,
                "active": ag.active,
                "created_at": ag.created_at,
                "assigned_clusters_count": len(clusters),
                "assigned_clusters": [{"id": c.id, "label": c.label} for c in clusters[:12]],
                "total_retailers": retailer_count,
                "open_conversations": open_convs,
                "waiting_conversations": waiting_convs,
                "active_conversations": active_convs,
                "resolved_conversations": resolved_convs,
            }
        )
    return out


@router.get("/{agent_id}")
def get_agent(
    agent_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    ag = db.query(Agent).filter(Agent.id == agent_id).first()
    if not ag:
        raise HTTPException(status_code=404, detail="Agent not found")
    clusters = db.query(Cluster).filter(Cluster.agent_id == ag.id, Cluster.is_active.is_(True)).all()
    cluster_ids = [c.id for c in clusters]
    retailer_count = (
        db.query(func.count(func.distinct(RetailerCluster.retailer_id)))
        .filter(RetailerCluster.cluster_id.in_(cluster_ids))
        .scalar()
        if cluster_ids
        else 0
    )
    return {
        "id": ag.id,
        "name": ag.name,
        "phone": ag.phone,
        "email": ag.email,
        "role": ag.role,
        "active": ag.active,
        "created_at": ag.created_at,
        "assigned_clusters": [{"id": c.id, "label": c.label, "avg_price": float(c.avg_price)} for c in clusters],
        "total_retailers": retailer_count,
    }


@router.patch("/{agent_id}")
def update_agent_status(
    agent_id: int,
    payload: AgentStatusUpdate,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    ag = db.query(Agent).filter(Agent.id == agent_id).first()
    if not ag:
        raise HTTPException(status_code=404, detail="Agent not found")
    ag.active = payload.active
    db.commit()
    db.refresh(ag)
    return {"id": ag.id, "name": ag.name, "active": ag.active}


@router.get("/{agent_id}/conversations")
def get_agent_conversations(
    agent_id: int,
    status_filter: str | None = None,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = (
        db.query(Conversation, Retailer)
        .join(Retailer, Conversation.retailer_id == Retailer.id)
        .filter(Conversation.agent_id == agent_id)
    )
    if status_filter:
        q = q.filter(Conversation.status == status_filter)
    rows = q.order_by(desc(Conversation.updated_at)).all()
    items = []
    for conv, ret in rows:
        last_msg = (
            db.query(Message)
            .filter(Message.conversation_id == conv.id)
            .order_by(desc(Message.timestamp), desc(Message.id))
            .first()
        )
        clusters = (
            db.query(Cluster)
            .join(RetailerCluster, RetailerCluster.cluster_id == Cluster.id)
            .filter(RetailerCluster.retailer_id == ret.id, Cluster.is_active.is_(True))
            .all()
        )
        items.append(
            {
                "id": conv.id,
                "retailer_id": ret.id,
                "retailer_name": ret.owner_name,
                "shop_name": ret.shop_name,
                "retailer_phone": ret.phone,
                "district": ret.district,
                "state": conv.state,
                "status": conv.status,
                "agent_id": conv.agent_id,
                "associated_clusters": [{"id": c.id, "label": c.label} for c in clusters[:5]],
                "latest_message": last_msg.body if last_msg else "",
                "updated_at": conv.updated_at,
            }
        )
    return items
