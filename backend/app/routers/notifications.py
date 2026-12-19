import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    Agent,
    Cluster,
    Conversation,
    Location,
    Message,
    NotificationLog,
    PriceCurrent,
    PriceRun,
    Product,
    Retailer,
)
from app.schemas import SendCropMessageRequest, TestNotificationRequest
from app.security import get_current_agent
from app.services.alert_service import SUCCESS_STATUSES, parse_recipient_phones
from app.services.config_service import get_config_value
from app.services.messaging import get_messaging_provider, normalize_phone
from app.services.messaging.twilio_provider import TwilioWhatsAppProvider
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def _build_crop_broadcast_message(
    db: Session,
    sku_ids: list[int],
    district: str,
    custom_message: str | None,
    language: str,
    shop_name: str,
) -> str:
    lines: list[str] = []
    if language == "en":
        lines.append(f"Namaste {shop_name}! Gramik Crop Rate Update ({district}):")
    else:
        lines.append(f"Namaste {shop_name}! Gramik Fasal & Krishi Rate Update ({district}):")

    if sku_ids:
        lines.append("")
        rows = (
            db.query(PriceCurrent, Product, Location)
            .join(Product, PriceCurrent.sku_id == Product.id)
            .join(Location, PriceCurrent.location_id == Location.id)
            .filter(PriceCurrent.sku_id.in_(sku_ids), Location.district == district)
            .order_by(Product.id.asc())
            .all()
        )
        seen_skus = set()
        for pc, prod, loc in rows:
            if prod.id in seen_skus:
                continue
            seen_skus.add(prod.id)
            p_val = float(pc.price)
            p_disp = f"{int(round(p_val))}" if abs(p_val - round(p_val)) < 0.05 else f"{p_val:.2f}"
            lines.append(f"- {prod.name}: Rs. {p_disp}/{prod.unit} ({loc.dark_store_name})")

        # Fallback for any SKU without an entry in that exact district
        missing = [sid for sid in sku_ids if sid not in seen_skus]
        for sid in missing:
            row = (
                db.query(PriceCurrent, Product, Location)
                .join(Product, PriceCurrent.sku_id == Product.id)
                .join(Location, PriceCurrent.location_id == Location.id)
                .filter(PriceCurrent.sku_id == sid)
                .first()
            )
            if row:
                pc, prod, loc = row
                p_val = float(pc.price)
                p_disp = f"{int(round(p_val))}" if abs(p_val - round(p_val)) < 0.05 else f"{p_val:.2f}"
                lines.append(f"- {prod.name}: Rs. {p_disp}/{prod.unit} ({loc.district})")

    if custom_message and custom_message.strip():
        lines.append("")
        lines.append(custom_message.strip())

    ts = datetime.now(timezone.utc).strftime("%d %b %Y, %I:%M %p UTC")
    lines.append("")
    lines.append(f"Updated: {ts}")
    if language == "en":
        lines.append("Reply with product name for rates, '1' to order, or 'Agent' for support.")
    else:
        lines.append("Rate ke liye product naam likhein, order ke liye '1', ya 'Agent se baat' likhein.")
    return "\n".join(lines)


@router.get("/twilio-config")
def get_twilio_config_status(
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    """Return secret-free messaging provider & Twilio sandbox readiness."""
    settings = get_settings()
    tw = TwilioWhatsAppProvider(settings)
    raw_group = get_config_value(db, "whatsapp_alert_recipients")
    return {
        "active_provider": get_config_value(db, "messaging_provider") or "simulator",
        "twilio_configured": tw.is_configured(),
        "has_default_recipient": bool(settings.TWILIO_WHATSAPP_TO),
        "alert_group_phones": parse_recipient_phones(raw_group),
    }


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


@router.post("/send-crop-message")
async def send_crop_message(
    payload: SendCropMessageRequest,
    db: Session = Depends(get_db),
    current_agent: Agent = Depends(get_current_agent),
):
    """Send live crop price & advisory updates to a customer or alert group via active MessagingProvider."""
    settings = get_settings()
    target_phones: list[str] = []
    primary_ret: Retailer | None = None

    if payload.use_alert_group:
        target_phones = parse_recipient_phones(get_config_value(db, "whatsapp_alert_recipients"))
        if not target_phones:
            raise HTTPException(status_code=400, detail="No WhatsApp alert group numbers configured in Settings")
    elif payload.retailer_id is not None:
        primary_ret = db.query(Retailer).filter(Retailer.id == payload.retailer_id).first()
        if not primary_ret:
            raise HTTPException(status_code=404, detail="Retailer not found")
        target_phones = [primary_ret.phone]
    elif payload.use_sandbox_default:
        if not settings.TWILIO_WHATSAPP_TO:
            raise HTTPException(status_code=400, detail="TWILIO_WHATSAPP_TO is not set in environment")
        target_phones = [normalize_phone(settings.TWILIO_WHATSAPP_TO)]
    elif payload.phone:
        target_phones = parse_recipient_phones(payload.phone)
    else:
        raise HTTPException(status_code=400, detail="Provide retailer_id, phone, use_alert_group, or use_sandbox_default=true")

    if not target_phones:
        raise HTTPException(status_code=400, detail="Valid WhatsApp phone number is required")

    if not payload.sku_ids and not (payload.custom_message and payload.custom_message.strip()):
        raise HTTPException(status_code=400, detail="Select at least one crop/product or enter a custom message")

    run = db.query(PriceRun).order_by(desc(PriceRun.id)).first()
    if not run:
        run = PriceRun(status="COMPLETED", rows_in=0, rows_changed=0)
        db.add(run)
        db.flush()

    provider = get_messaging_provider(db, provider_override=payload.provider_override)
    results = []

    for phone in target_phones:
        ret = primary_ret if (primary_ret and primary_ret.phone == phone) else db.query(Retailer).filter(Retailer.phone == phone).first()
        if ret is None:
            ret = Retailer(
                phone=phone,
                shop_name=f"WhatsApp Customer ({phone[-4:]})",
                owner_name="Subscribed Customer",
                pin_code="226001",
                district=payload.district,
                language=payload.language,
            )
            db.add(ret)
            db.flush()

        district = payload.district or ret.district
        if payload.sku_ids:
            msg_body = _build_crop_broadcast_message(
                db=db,
                sku_ids=payload.sku_ids,
                district=district,
                custom_message=payload.custom_message,
                language=payload.language,
                shop_name=ret.shop_name,
            )
        else:
            msg_body = payload.custom_message.strip()

        res = provider.send_message(phone, msg_body)
        notif = NotificationLog(
            retailer_id=ret.id,
            cluster_id=None,
            price_run_id=run.id,
            message=msg_body,
            notification_key=f"crop:{uuid.uuid4().hex[:16]}",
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

        if payload.sku_ids:
            ctx = dict(conv.context_json or {})
            ctx["last_sku_id"] = payload.sku_ids[0]
            conv.context_json = ctx
            if conv.state == "IDLE":
                conv.state = "SKU_MENU"

        db.add(
            Message(
                conversation_id=conv.id,
                retailer_id=ret.id,
                agent_id=current_agent.id,
                direction="OUTBOUND",
                body=msg_body,
                provider=res.provider,
                wa_message_id=res.wa_message_id,
                delivery_status=res.status,
            )
        )
        db.flush()
        results.append({
            "id": notif.id,
            "retailer_id": ret.id,
            "shop_name": ret.shop_name,
            "recipient_phone": phone,
            "provider": res.provider,
            "wa_message_id": res.wa_message_id,
            "status": res.status,
            "error_message": res.error,
            "message": msg_body,
        })

    db.commit()
    sent_ok = sum(1 for r in results if r["status"] in SUCCESS_STATUSES)
    await ws_manager.broadcast(
        "new_price_alert",
        {"sent": sent_ok, "total": len(results), "provider": provider.name},
    )

    first = dict(results[0])
    first["sent_count"] = sent_ok
    first["total_recipients"] = len(results)
    first["results"] = results
    return first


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
