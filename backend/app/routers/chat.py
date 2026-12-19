from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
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
    Product,
    Retailer,
    RetailerCluster,
)
from app.schemas import MessageCreateRequest, SimulatorWebhookRequest
from app.services.chatbot_service import process_inbound_message
from app.services.messaging import SimulatorProvider
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _build_simulator_conversation_view(db: Session, conv: Conversation) -> dict:
    ret = db.query(Retailer).filter(Retailer.id == conv.retailer_id).first()
    ag = db.query(Agent).filter(Agent.id == conv.agent_id).first() if conv.agent_id else None
    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.timestamp.asc(), Message.id.asc())
        .all()
    )
    clusters = (
        db.query(Cluster)
        .join(RetailerCluster, RetailerCluster.cluster_id == Cluster.id)
        .filter(RetailerCluster.retailer_id == ret.id, Cluster.is_active.is_(True))
        .all()
    )
    prices = (
        db.query(PriceCurrent, Product, Location)
        .join(Product, PriceCurrent.sku_id == Product.id)
        .join(Location, PriceCurrent.location_id == Location.id)
        .filter(Location.district == ret.district)
        .order_by(Product.id.asc())
        .limit(10)
        .all()
    )
    alerts = (
        db.query(NotificationLog)
        .filter(NotificationLog.retailer_id == ret.id)
        .order_by(desc(NotificationLog.sent_at))
        .limit(5)
        .all()
    )
    return {
        "conversation_id": conv.id,
        "state": conv.state,
        "status": conv.status,
        "agent": {"id": ag.id, "name": ag.name, "phone": ag.phone} if ag else None,
        "retailer": {
            "id": ret.id,
            "phone": ret.phone,
            "shop_name": ret.shop_name,
            "owner_name": ret.owner_name,
            "district": ret.district,
            "pin_code": ret.pin_code,
            "language": ret.language,
        },
        "clusters": [{"id": c.id, "label": c.label, "avg_price": float(c.avg_price)} for c in clusters[:5]],
        "district_prices": [
            {
                "sku_id": prod.id,
                "product_name": prod.name,
                "price": float(pc.price),
                "previous_price": float(pc.previous_price) if pc.previous_price else None,
                "dark_store": loc.dark_store_name,
                "updated_at": pc.updated_at,
            }
            for pc, prod, loc in prices
        ],
        "recent_alerts": [
            {"id": a.id, "message": a.message, "status": a.status, "sent_at": a.sent_at}
            for a in alerts
        ],
        "messages": [
            {
                "id": m.id,
                "direction": m.direction,
                "body": m.body,
                "provider": m.provider,
                "wa_message_id": m.wa_message_id,
                "delivery_status": m.delivery_status,
                "agent_id": m.agent_id,
                "timestamp": m.timestamp,
            }
            for m in msgs
        ],
    }


@router.get("/retailers")
def list_simulator_retailers(
    search: str | None = None,
    limit: int = Query(30, ge=1, le=120),
    db: Session = Depends(get_db),
):
    """List retailers and their latest conversation summary for the WhatsApp Simulator sidebar."""
    q = db.query(Retailer)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Retailer.shop_name.ilike(like))
            | (Retailer.owner_name.ilike(like))
            | (Retailer.phone.ilike(like))
            | (Retailer.district.ilike(like))
        )
    retailers = q.order_by(Retailer.id.asc()).limit(limit).all()
    items = []
    for ret in retailers:
        conv = (
            db.query(Conversation)
            .filter(Conversation.retailer_id == ret.id)
            .order_by(desc(Conversation.updated_at), desc(Conversation.id))
            .first()
        )
        last_msg = None
        if conv:
            last_msg = (
                db.query(Message)
                .filter(Message.conversation_id == conv.id)
                .order_by(desc(Message.timestamp), desc(Message.id))
                .first()
            )
        items.append(
            {
                "retailer_id": ret.id,
                "phone": ret.phone,
                "shop_name": ret.shop_name,
                "owner_name": ret.owner_name,
                "district": ret.district,
                "language": ret.language,
                "conversation_id": conv.id if conv else None,
                "status": conv.status if conv else "OPEN",
                "state": conv.state if conv else "IDLE",
                "last_message": last_msg.body if last_msg else None,
                "last_message_at": last_msg.timestamp if last_msg else ret.created_at,
            }
        )
    return items


@router.get("/retailer/{retailer_id}/conversation")
def get_or_create_retailer_conversation_view(
    retailer_id: int,
    db: Session = Depends(get_db),
):
    ret = db.query(Retailer).filter(Retailer.id == retailer_id).first()
    if not ret:
        raise HTTPException(status_code=404, detail="Retailer not found")
    conv = (
        db.query(Conversation)
        .filter(Conversation.retailer_id == ret.id)
        .order_by(desc(Conversation.updated_at), desc(Conversation.id))
        .first()
    )
    if conv is None:
        conv = Conversation(retailer_id=ret.id, state="IDLE", status="OPEN", context_json={})
        db.add(conv)
        db.commit()
        db.refresh(conv)
    return _build_simulator_conversation_view(db, conv)


@router.post("/simulator/webhook")
async def simulator_webhook(
    payload: SimulatorWebhookRequest,
    db: Session = Depends(get_db),
):
    """Unified simulator webhook that executes the exact same pipeline as external WhatsApp providers."""
    provider = SimulatorProvider()
    norm = provider.receive_webhook(payload.model_dump())

    res = process_inbound_message(
        db,
        from_phone=norm.from_phone,
        body=norm.body,
        provider_name=norm.provider,
        wa_message_id=norm.wa_message_id,
    )

    conv = db.query(Conversation).filter(Conversation.id == res["conversation_id"]).first()

    if not res["duplicate"]:
        await ws_manager.broadcast(
            "new_retailer_message",
            {
                "conversation_id": res["conversation_id"],
                "retailer_id": res["retailer_id"],
                "body": norm.body,
                "reply": res["reply"],
                "status": conv.status if conv else "OPEN",
            },
        )
        if res["routed_to_agent"] and res["routed_info"]:
            await ws_manager.broadcast(
                "new_agent_conversation",
                {
                    "conversation_id": res["conversation_id"],
                    "retailer_id": res["retailer_id"],
                    "agent_id": res["routed_info"]["agent"].id,
                    "agent_name": res["routed_info"]["agent"].name,
                },
            )

    view = _build_simulator_conversation_view(db, conv)
    view["duplicate"] = res["duplicate"]
    view["reply"] = res["reply"]
    view["routed_to_agent"] = res["routed_to_agent"]
    return view


@router.get("/conversations/{conversation_id}")
def get_simulator_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return _build_simulator_conversation_view(db, conv)


@router.post("/conversations/{conversation_id}/message")
async def send_simulator_conversation_message(
    conversation_id: int,
    payload: MessageCreateRequest,
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    ret = db.query(Retailer).filter(Retailer.id == conv.retailer_id).first()
    if not ret:
        raise HTTPException(status_code=404, detail="Retailer not found")

    res = process_inbound_message(
        db,
        from_phone=ret.phone,
        body=payload.body,
        provider_name="simulator",
    )

    db.refresh(conv)
    await ws_manager.broadcast(
        "new_retailer_message",
        {
            "conversation_id": conv.id,
            "retailer_id": ret.id,
            "body": payload.body,
            "reply": res["reply"],
            "status": conv.status,
        },
    )
    if res["routed_to_agent"] and res["routed_info"]:
        await ws_manager.broadcast(
            "new_agent_conversation",
            {
                "conversation_id": conv.id,
                "retailer_id": ret.id,
                "agent_id": res["routed_info"]["agent"].id,
                "agent_name": res["routed_info"]["agent"].name,
            },
        )

    view = _build_simulator_conversation_view(db, conv)
    view["reply"] = res["reply"]
    view["routed_to_agent"] = res["routed_to_agent"]
    return view
