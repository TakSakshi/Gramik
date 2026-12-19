import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Cluster, Conversation, Message, NotificationLog, PriceRun, Retailer
from app.schemas import TestNotificationRequest
from app.security import get_current_agent
from app.services.messaging import get_messaging_provider
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    status_filter: str | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=200),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = (
        db.query(NotificationLog, Retailer, Cluster)
        .join(Retailer, NotificationLog.retailer_id == Retailer.id)
        .outerjoin(Cluster, NotificationLog.cluster_id == Cluster.id)
    )
    if status_filter:
        q = q.filter(NotificationLog.status == status_filter)

    total = q.count()
    rows = (
        q.order_by(desc(NotificationLog.sent_at), desc(NotificationLog.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": nl.id,
                "retailer_id": ret.id,
                "shop_name": ret.shop_name,
                "retailer_phone": ret.phone,
                "district": ret.district,
                "cluster_id": nl.cluster_id,
                "cluster_label": cl.label if cl else None,
                "price_run_id": nl.price_run_id,
                "message": nl.message,
                "notification_key": nl.notification_key,
                "status": nl.status,
                "retry_count": nl.retry_count,
                "error_message": nl.error_message,
                "sent_at": nl.sent_at,
            }
            for nl, ret, cl in rows
        ],
    }


@router.post("/test")
async def send_test_notification(
    payload: TestNotificationRequest,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    ret = db.query(Retailer).filter(Retailer.id == payload.retailer_id).first()
    if not ret:
        raise HTTPException(status_code=404, detail="Retailer not found")

    run = db.query(PriceRun).order_by(desc(PriceRun.id)).first()
    if not run:
        run = PriceRun(status="COMPLETED", rows_in=0, rows_changed=0)
        db.add(run)
        db.flush()

    msg_body = payload.message or (
        f"Rate update - Test Alert ({ret.district})\n\n"
        f"DAP 50kg:\nRs. 1350 -> Rs. 1390\n(+3.0%)\n\n"
        f"1. Order karein\n2. Agent se baat karein"
    )
    provider = get_messaging_provider(db)
    res = provider.send_message(ret.phone, msg_body)

    notif = NotificationLog(
        retailer_id=ret.id,
        cluster_id=None,
        price_run_id=run.id,
        message=msg_body,
        notification_key=f"test:{uuid.uuid4().hex[:16]}",
        status=res.status,
        retry_count=0,
        error_message=res.error,
    )
    db.add(notif)

    conv = (
        db.query(Conversation)
        .filter(Conversation.retailer_id == ret.id)
        .order_by(desc(Conversation.updated_at))
        .first()
    )
    if conv is None:
        conv = Conversation(retailer_id=ret.id, state="IDLE", status="OPEN", context_json={})
        db.add(conv)
        db.flush()

    db.add(
        Message(
            conversation_id=conv.id,
            retailer_id=ret.id,
            direction="OUTBOUND",
            body=msg_body,
            provider=res.provider,
            wa_message_id=res.wa_message_id,
            delivery_status=res.status,
        )
    )
    db.commit()
    await ws_manager.broadcast("new_price_alert", {"retailer_id": ret.id, "status": res.status})
    return {"id": notif.id, "status": res.status, "provider": res.provider, "message": msg_body}
