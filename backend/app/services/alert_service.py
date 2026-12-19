import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy.orm import Session

from app.models import (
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
from app.services.config_service import get_config_value
from app.services.messaging import SimulatorProvider, get_messaging_provider, normalize_phone

logger = logging.getLogger(__name__)

SUCCESS_STATUSES = ("QUEUED", "ACCEPTED", "SENT", "DELIVERED", "READ")


def parse_recipient_phones(raw: str | None) -> List[str]:
    """Parse comma/newline/space-separated phone numbers into unique normalized E.164 strings."""
    if not raw:
        return []
    tokens = re.split(r"[,;\n\r]+", raw)
    out: List[str] = []
    seen: Set[str] = set()
    for tok in tokens:
        norm = normalize_phone(tok)
        if norm and len(norm) >= 10 and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def format_price_alert_message(
    cluster_label: str,
    product_name: str,
    old_price: float,
    new_price: float,
    pct_change: float,
    timestamp_str: str,
) -> str:
    """Format price alert message matching assignment Section 7 specification."""
    sign = "+" if pct_change > 0 else ""
    old_disp = f"{int(round(old_price))}" if abs(old_price - round(old_price)) < 0.05 else f"{old_price:.2f}"
    new_disp = f"{int(round(new_price))}" if abs(new_price - round(new_price)) < 0.05 else f"{new_price:.2f}"
    return (
        f"Rate update - {cluster_label}\n\n"
        f"{product_name}:\n"
        f"Rs. {old_disp} -> Rs. {new_disp}\n"
        f"({sign}{pct_change:.1f}%)\n\n"
        f"Updated: {timestamp_str}\n\n"
        f"1. Order karein\n"
        f"2. Agent se baat karein"
    )


def _get_or_create_retailer_conversation(db: Session, retailer: Retailer) -> Conversation:
    conv = (
        db.query(Conversation)
        .filter(Conversation.retailer_id == retailer.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .first()
    )
    if conv is None:
        conv = Conversation(
            retailer_id=retailer.id,
            state="IDLE",
            status="OPEN",
            context_json={},
        )
        db.add(conv)
        db.flush()
    return conv


def _get_or_create_group_retailer(db: Session, phone: str) -> Retailer:
    ret = db.query(Retailer).filter(Retailer.phone == phone).first()
    if ret is None:
        ret = Retailer(
            phone=phone,
            shop_name=f"WhatsApp Alert ({phone[-4:]})",
            owner_name="Subscribed Customer",
            pin_code="226001",
            district="Lucknow",
            language="hi",
        )
        db.add(ret)
        db.flush()
    return ret


def send_group_price_update_notifications(
    db: Session,
    price_run_id: int,
    single_sku_location: Optional[Tuple[int, int]] = None,
) -> Dict[str, Any]:
    """
    Automatically send WhatsApp price notifications to the configured alert recipient group
    whenever a price update or simulator run occurs.
    """
    raw_recipients = get_config_value(db, "whatsapp_alert_recipients")
    phones = parse_recipient_phones(raw_recipients)
    if not phones:
        return {"sent": 0, "failed": 0, "recipients": 0, "provider": None, "error": None}

    provider = get_messaging_provider(db)
    ts = datetime.now(timezone.utc).strftime("%d %b %Y, %I:%M %p UTC")

    body: Optional[str] = None
    primary_sku_id: Optional[int] = None
    primary_cluster_id: Optional[int] = None

    if single_sku_location is not None:
        sku_id, loc_id = single_sku_location
        hist = (
            db.query(PriceHistory)
            .filter(
                PriceHistory.run_id == price_run_id,
                PriceHistory.sku_id == sku_id,
                PriceHistory.location_id == loc_id,
            )
            .first()
        )
        pc = (
            db.query(PriceCurrent)
            .filter(PriceCurrent.sku_id == sku_id, PriceCurrent.location_id == loc_id)
            .first()
        )
        prod = db.query(Product).filter(Product.id == sku_id).first()
        loc = db.query(Location).filter(Location.id == loc_id).first()
        cl = db.query(Cluster).filter(Cluster.id == pc.cluster_id).first() if pc and pc.cluster_id else None

        if prod and loc and (hist or pc):
            new_p = float(hist.price if hist else pc.price)
            old_p = float(hist.previous_price if hist and hist.previous_price is not None else new_p)
            pct = ((new_p - old_p) / old_p) * 100.0 if old_p > 0 else 0.0
            cluster_label = cl.label if cl else f"{prod.name} | {loc.district}"
            body = format_price_alert_message(
                cluster_label=cluster_label,
                product_name=f"{prod.name} ({loc.district} - {loc.dark_store_name})",
                old_price=old_p,
                new_price=new_p,
                pct_change=pct,
                timestamp_str=ts,
            )
            primary_sku_id = prod.id
            primary_cluster_id = cl.id if cl else None
    else:
        rows = (
            db.query(PriceHistory, Product, Location)
            .join(Product, PriceHistory.sku_id == Product.id)
            .join(Location, PriceHistory.location_id == Location.id)
            .filter(
                PriceHistory.run_id == price_run_id,
                PriceHistory.previous_price.isnot(None),
            )
            .all()
        )
        changed = []
        for hist, prod, loc in rows:
            old_p = float(hist.previous_price or 0)
            new_p = float(hist.price or 0)
            if old_p > 0 and abs(new_p - old_p) >= 0.01:
                pct = ((new_p - old_p) / old_p) * 100.0
                changed.append((abs(pct), pct, old_p, new_p, prod, loc))

        if changed:
            changed.sort(key=lambda x: x[0], reverse=True)
            top_items = changed[:8]
            lines = [f"Gramik Price Update (Run #{price_run_id})", ""]
            for _, pct, old_p, new_p, prod, loc in top_items:
                sign = "+" if pct > 0 else ""
                lines.append(
                    f"- {prod.name} ({loc.district}): Rs. {old_p:.0f} -> Rs. {new_p:.0f} ({sign}{pct:.1f}%)"
                )
            lines.extend([
                "",
                f"Updated: {ts}",
                "",
                "1. Order karein",
                "2. Agent se baat karein",
            ])
            body = "\n".join(lines)
            primary_sku_id = top_items[0][4].id

    if not body:
        return {"sent": 0, "failed": 0, "recipients": len(phones), "provider": provider.name, "error": None}

    sent_count = 0
    failed_count = 0
    last_error: Optional[str] = None

    for phone in phones:
        notification_key = f"group:run:{price_run_id}:{phone}"
        existing = (
            db.query(NotificationLog)
            .filter(NotificationLog.notification_key == notification_key)
            .first()
        )
        if existing and existing.status in SUCCESS_STATUSES:
            continue

        ret = _get_or_create_group_retailer(db, phone)
        res = provider.send_message(phone, body)

        if existing is None:
            notif = NotificationLog(
                retailer_id=ret.id,
                cluster_id=primary_cluster_id,
                price_run_id=price_run_id,
                message=body,
                notification_key=notification_key,
                status=res.status,
                retry_count=0,
                error_message=res.error,
            )
            db.add(notif)
        else:
            existing.status = res.status
            existing.error_message = res.error
            existing.message = body

        if res.status in SUCCESS_STATUSES:
            sent_count += 1
            conv = _get_or_create_retailer_conversation(db, ret)
            if primary_sku_id:
                ctx = dict(conv.context_json or {})
                ctx["last_sku_id"] = primary_sku_id
                conv.context_json = ctx
                if conv.state == "IDLE":
                    conv.state = "SKU_MENU"
            db.add(
                Message(
                    conversation_id=conv.id,
                    retailer_id=ret.id,
                    direction="OUTBOUND",
                    body=body,
                    provider=res.provider,
                    wa_message_id=res.wa_message_id,
                    delivery_status=res.status,
                )
            )
        else:
            failed_count += 1
            last_error = res.error
            if res.error and "63038" in res.error:
                break

    db.flush()
    return {
        "sent": sent_count,
        "failed": failed_count,
        "recipients": len(phones),
        "provider": provider.name,
        "error": last_error,
    }


def process_price_run_alerts(
    db: Session,
    price_run_id: int,
    threshold_override: Optional[float] = None,
) -> Dict[str, int]:
    """
    Detect price changes meeting/exceeding configured threshold for a given price_run_id,
    target only affected retailers via retailer_cluster & product relevance,
    enforce idempotency via notification_key, and deliver via active MessagingProvider.
    """
    threshold = (
        float(threshold_override)
        if threshold_override is not None
        else float(get_config_value(db, "price_alert_threshold_percent") or 2.0)
    )
    provider = get_messaging_provider(db)

    # Protect Twilio Sandbox quota: when twilio_only_broadcast_group=true and group numbers are configured,
    # record cluster-level demo notifications via SimulatorProvider while Twilio sends to the real group.
    has_group = bool(parse_recipient_phones(get_config_value(db, "whatsapp_alert_recipients")))
    only_group = (get_config_value(db, "twilio_only_broadcast_group") or "true").lower() == "true"
    if provider.name == "twilio" and only_group and has_group:
        provider = SimulatorProvider()

    history_rows = (
        db.query(PriceHistory)
        .filter(
            PriceHistory.run_id == price_run_id,
            PriceHistory.previous_price.isnot(None),
        )
        .all()
    )

    sent_count = 0
    skipped_count = 0
    failed_count = 0
    notified_pairs: Set[str] = set()

    for hist in history_rows:
        old_p = float(hist.previous_price or 0)
        new_p = float(hist.price or 0)
        if old_p <= 0:
            continue

        pct_change = ((new_p - old_p) / old_p) * 100.0
        if abs(pct_change) < threshold:
            continue

        pc = (
            db.query(PriceCurrent)
            .filter(
                PriceCurrent.sku_id == hist.sku_id,
                PriceCurrent.location_id == hist.location_id,
            )
            .first()
        )
        if not pc or not pc.cluster_id:
            continue

        cluster = db.query(Cluster).filter(Cluster.id == pc.cluster_id).first()
        product = db.query(Product).filter(Product.id == hist.sku_id).first()
        location = db.query(Location).filter(Location.id == hist.location_id).first()
        if not cluster or not product or not location:
            continue

        linked_retailers: List[Retailer] = (
            db.query(Retailer)
            .join(RetailerCluster, RetailerCluster.retailer_id == Retailer.id)
            .filter(
                RetailerCluster.cluster_id == cluster.id,
                Retailer.district == location.district,
            )
            .all()
        )
        if not linked_retailers:
            linked_retailers = (
                db.query(Retailer)
                .join(RetailerCluster, RetailerCluster.retailer_id == Retailer.id)
                .join(Cluster, Cluster.id == RetailerCluster.cluster_id)
                .filter(
                    Cluster.sku_id == product.id,
                    Retailer.district == location.district,
                )
                .distinct()
                .all()
            )

        ts = hist.recorded_at.astimezone(timezone.utc).strftime("%d %b %Y, %I:%M %p UTC")
        body = format_price_alert_message(
            cluster_label=cluster.label,
            product_name=product.name,
            old_price=old_p,
            new_price=new_p,
            pct_change=pct_change,
            timestamp_str=ts,
        )

        for retailer in linked_retailers:
            notification_key = f"run:{price_run_id}:retailer:{retailer.id}:sku:{product.id}"
            if notification_key in notified_pairs:
                continue
            notified_pairs.add(notification_key)

            existing = (
                db.query(NotificationLog)
                .filter(NotificationLog.notification_key == notification_key)
                .first()
            )
            if existing and existing.status in SUCCESS_STATUSES:
                skipped_count += 1
                continue

            max_attempts = 2
            attempts = existing.retry_count if existing else 0
            result = None
            for _ in range(max_attempts):
                attempts += 1
                result = provider.send_message(retailer.phone, body)
                if result.status in SUCCESS_STATUSES or not getattr(result, "retryable", True):
                    break

            final_status = result.status if result else "FAILED"
            final_error = result.error if result else "Unknown delivery error"

            if existing is None:
                notif = NotificationLog(
                    retailer_id=retailer.id,
                    cluster_id=cluster.id,
                    price_run_id=price_run_id,
                    message=body,
                    notification_key=notification_key,
                    status=final_status,
                    retry_count=attempts - 1,
                    error_message=final_error,
                )
                db.add(notif)
            else:
                existing.status = final_status
                existing.retry_count = attempts - 1
                existing.error_message = final_error
                existing.message = body

            if final_status in SUCCESS_STATUSES:
                sent_count += 1
                conv = _get_or_create_retailer_conversation(db, retailer)
                ctx = dict(conv.context_json or {})
                ctx["last_sku_id"] = product.id
                ctx["last_location_id"] = location.id
                conv.context_json = ctx
                if conv.state == "IDLE":
                    conv.state = "SKU_MENU"
                db.add(
                    Message(
                        conversation_id=conv.id,
                        retailer_id=retailer.id,
                        direction="OUTBOUND",
                        body=body,
                        provider=result.provider,
                        wa_message_id=result.wa_message_id,
                        delivery_status=final_status,
                    )
                )
            else:
                failed_count += 1
                if final_error and "63038" in final_error:
                    logger.warning("Twilio daily limit reached (63038); halting remaining alerts in run %s.", price_run_id)
                    break

    db.flush()
    return {"sent": sent_count, "skipped": skipped_count, "failed": failed_count}
