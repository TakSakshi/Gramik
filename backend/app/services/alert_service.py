import logging
from datetime import timezone
from typing import Dict, List, Optional, Set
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
from app.services.messaging import get_messaging_provider

logger = logging.getLogger(__name__)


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

        # Target only retailers in the affected location's district linked to this cluster (or SKU)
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
            if existing and existing.status in ("SENT", "DELIVERED"):
                skipped_count += 1
                continue

            # Send with retry handling (up to 2 attempts on failure)
            max_attempts = 2
            attempts = existing.retry_count if existing else 0
            result = None
            for _ in range(max_attempts):
                attempts += 1
                result = provider.send_message(retailer.phone, body)
                if result.status in ("SENT", "DELIVERED"):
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

            if final_status in ("SENT", "DELIVERED"):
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

    db.flush()
    return {"sent": sent_count, "skipped": skipped_count, "failed": failed_count}
