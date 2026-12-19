from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Agent,
    Cluster,
    Conversation,
    Location,
    Message,
    NotificationLog,
    PriceCurrent,
    PriceHistory,
    Product,
    Retailer,
    RetailerCluster,
)
from app.schemas import ConversationAssignRequest, MessageCreateRequest
from app.security import get_current_agent
from app.services.routing_service import send_agent_reply
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _serialize_conversation_summary(db: Session, conv: Conversation, ret: Retailer, ag: Agent | None) -> dict:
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
    return {
        "id": conv.id,
        "retailer_id": ret.id,
        "retailer_name": ret.owner_name,
        "shop_name": ret.shop_name,
        "retailer_phone": ret.phone,
        "district": ret.district,
        "pin_code": ret.pin_code,
        "language": ret.language,
        "agent_id": conv.agent_id,
        "agent_name": ag.name if ag else None,
        "state": conv.state,
        "status": conv.status,
        "associated_clusters": [{"id": c.id, "label": c.label, "avg_price": float(c.avg_price)} for c in clusters[:6]],
        "latest_message": last_msg.body if last_msg else "",
        "updated_at": conv.updated_at,
        "created_at": conv.created_at,
    }


@router.get("")
def list_conversations(
    agent_id: int | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = (
        db.query(Conversation, Retailer, Agent)
        .join(Retailer, Conversation.retailer_id == Retailer.id)
        .outerjoin(Agent, Conversation.agent_id == Agent.id)
    )
    if agent_id is not None:
        q = q.filter(Conversation.agent_id == agent_id)
    if status:
        q = q.filter(Conversation.status == status)

    rows = q.order_by(desc(Conversation.updated_at), desc(Conversation.id)).all()
    return [_serialize_conversation_summary(db, conv, ret, ag) for conv, ret, ag in rows]


@router.get("/{conversation_id}")
def get_conversation_detail(
    conversation_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    row = (
        db.query(Conversation, Retailer, Agent)
        .join(Retailer, Conversation.retailer_id == Retailer.id)
        .outerjoin(Agent, Conversation.agent_id == Agent.id)
        .filter(Conversation.id == conversation_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv, ret, ag = row
    summary = _serialize_conversation_summary(db, conv, ret, ag)

    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.timestamp.asc(), Message.id.asc())
        .all()
    )
    summary["messages"] = [
        {
            "id": m.id,
            "conversation_id": m.conversation_id,
            "direction": m.direction,
            "body": m.body,
            "provider": m.provider,
            "wa_message_id": m.wa_message_id,
            "delivery_status": m.delivery_status,
            "agent_id": m.agent_id,
            "timestamp": m.timestamp,
        }
        for m in msgs
    ]

    # Current district prices for quick agent reference
    district_prices = (
        db.query(PriceCurrent, Product, Location)
        .join(Product, PriceCurrent.sku_id == Product.id)
        .join(Location, PriceCurrent.location_id == Location.id)
        .filter(Location.district == ret.district)
        .order_by(Product.id.asc())
        .limit(12)
        .all()
    )
    summary["current_prices"] = [
        {
            "sku_id": prod.id,
            "product_name": prod.name,
            "price": float(pc.price),
            "previous_price": float(pc.previous_price) if pc.previous_price else None,
            "dark_store": loc.dark_store_name,
            "updated_at": pc.updated_at,
        }
        for pc, prod, loc in district_prices
    ]

    # Recent alerts sent to this retailer
    alerts = (
        db.query(NotificationLog)
        .filter(NotificationLog.retailer_id == ret.id)
        .order_by(desc(NotificationLog.sent_at))
        .limit(5)
        .all()
    )
    summary["recent_alerts"] = [
        {
            "id": a.id,
            "message": a.message,
            "status": a.status,
            "sent_at": a.sent_at,
        }
        for a in alerts
    ]

    # 24-hour price trend for the primary/routed SKU
    ctx = conv.context_json or {}
    trend_sku_id = ctx.get("last_sku_id")
    if not trend_sku_id and summary["associated_clusters"]:
        cl0 = db.query(Cluster).filter(Cluster.id == summary["associated_clusters"][0]["id"]).first()
        trend_sku_id = cl0.sku_id if cl0 else None
    if not trend_sku_id:
        p0 = db.query(Product).order_by(Product.id.asc()).first()
        trend_sku_id = p0.id if p0 else None

    trend_points = []
    if trend_sku_id:
        since = datetime.now(timezone.utc) - timedelta(hours=36)
        t_rows = (
            db.query(PriceHistory.recorded_at, func.avg(PriceHistory.price))
            .join(Location, PriceHistory.location_id == Location.id)
            .filter(
                PriceHistory.sku_id == trend_sku_id,
                Location.district == ret.district,
                PriceHistory.recorded_at >= since,
            )
            .group_by(PriceHistory.recorded_at)
            .order_by(PriceHistory.recorded_at.asc())
            .all()
        )
        trend_points = [
            {"time": rec.strftime("%H:%M"), "price": round(float(avg_p), 2)}
            for rec, avg_p in t_rows[-24:]
        ]
    summary["price_trends_24h"] = trend_points

    return summary


@router.post("/{conversation_id}/assign")
async def assign_conversation(
    conversation_id: int,
    payload: ConversationAssignRequest,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    ag = db.query(Agent).filter(Agent.id == payload.agent_id).first()
    if not ag:
        raise HTTPException(status_code=404, detail="Agent not found")

    conv.agent_id = ag.id
    if conv.status == "OPEN":
        conv.status = "WAITING_AGENT"
        conv.state = "WAITING_AGENT"
    db.commit()
    db.refresh(conv)

    await ws_manager.broadcast(
        "new_agent_conversation",
        {"conversation_id": conv.id, "agent_id": ag.id, "status": conv.status},
    )
    return {"id": conv.id, "agent_id": conv.agent_id, "status": conv.status}


@router.post("/{conversation_id}/resolve")
async def resolve_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conv.status = "RESOLVED"
    conv.state = "IDLE"
    db.commit()
    db.refresh(conv)

    await ws_manager.broadcast(
        "conversation_resolved",
        {"conversation_id": conv.id, "agent_id": conv.agent_id, "status": conv.status},
    )
    return {"id": conv.id, "status": conv.status}


@router.post("/{conversation_id}/messages")
async def post_agent_message(
    conversation_id: int,
    payload: MessageCreateRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    try:
        res = send_agent_reply(
            db,
            conversation_id=conversation_id,
            agent_id=current_agent.id,
            body=payload.body,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    msg = res["message"]
    conv = res["conversation"]
    out = {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "retailer_id": msg.retailer_id,
        "agent_id": msg.agent_id,
        "direction": msg.direction,
        "body": msg.body,
        "provider": msg.provider,
        "wa_message_id": msg.wa_message_id,
        "delivery_status": msg.delivery_status,
        "timestamp": msg.timestamp,
        "conversation_status": conv.status,
    }
    await ws_manager.broadcast("agent_reply", out)
    return out
