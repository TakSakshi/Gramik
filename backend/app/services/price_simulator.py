import logging
import random
import threading
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import PriceCurrent, PriceHistory, PriceRun
from app.services.alert_service import (
    process_price_run_alerts,
    send_group_price_update_notifications,
)
from app.services.clustering_service import recalculate_clusters
from app.services.config_service import get_config_value

logger = logging.getLogger(__name__)

_run_lock = threading.Lock()
_scheduler: Optional[BackgroundScheduler] = None
_simulator_running: bool = False


def run_price_ingestion(
    db: Session,
    variation_percent: float = 4.5,
    trigger_alerts: bool = True,
    price_overrides: Optional[Dict[tuple, float]] = None,
    existing_run_id: Optional[int] = None,
    change_probability: float = 0.45,
) -> Dict[str, Any]:
    """
    Execute an atomic price run:
    - Guard against overlapping runs
    - Prevent duplicate PriceHistory entries if the same run_id is processed twice
    - Update PriceCurrent & append PriceHistory
    - Recompute K-Means clusters and log cluster changes
    - Trigger threshold alerts
    """
    if not _run_lock.acquire(blocking=False):
        raise RuntimeError("A price simulator run is already in progress.")

    try:
        if existing_run_id is not None:
            run = db.query(PriceRun).filter(PriceRun.id == existing_run_id).first()
            if run is None:
                raise ValueError(f"PriceRun {existing_run_id} not found")
            if run.status == "COMPLETED":
                return {
                    "run_id": run.id,
                    "status": "SKIPPED_DUPLICATE",
                    "rows_in": run.rows_in,
                    "rows_changed": run.rows_changed,
                    "clusters_active": 0,
                    "changes_logged": 0,
                    "alerts": {"sent": 0, "skipped": 0, "failed": 0},
                }
        else:
            run = PriceRun(status="RUNNING", rows_in=0, rows_changed=0)
            db.add(run)
            db.flush()

        current_rows = db.query(PriceCurrent).all()
        rows_in = len(current_rows)
        rows_changed = 0
        now = datetime.now(timezone.utc)

        for pc in current_rows:
            # Duplicate-run protection per (run_id, sku_id, location_id)
            already_logged = (
                db.query(PriceHistory.id)
                .filter(
                    PriceHistory.run_id == run.id,
                    PriceHistory.sku_id == pc.sku_id,
                    PriceHistory.location_id == pc.location_id,
                )
                .first()
            )
            if already_logged:
                continue

            old_price = float(pc.price)
            key = (pc.sku_id, pc.location_id)

            if price_overrides is not None:
                if key in price_overrides:
                    new_price = max(1.0, round(float(price_overrides[key]), 2))
                else:
                    new_price = old_price
            else:
                if random.random() < change_probability:
                    delta_pct = random.uniform(-variation_percent, variation_percent)
                    # Encourage visible movement occasionally above alert threshold
                    if abs(delta_pct) < 0.5:
                        delta_pct = 2.6 if delta_pct >= 0 else -2.6
                    new_price = max(1.0, round(old_price * (1.0 + delta_pct / 100.0), 2))
                else:
                    new_price = old_price

            if abs(new_price - old_price) >= 0.01:
                rows_changed += 1
                pc.previous_price = Decimal(str(round(old_price, 2)))
                pc.price = Decimal(str(new_price))
                pc.updated_at = now
            else:
                pc.updated_at = now

            db.add(
                PriceHistory(
                    sku_id=pc.sku_id,
                    location_id=pc.location_id,
                    price=Decimal(str(new_price)),
                    previous_price=Decimal(str(round(old_price, 2))),
                    run_id=run.id,
                    recorded_at=now,
                )
            )

        db.flush()

        cluster_summary = recalculate_clusters(db, run_id=run.id)

        alert_summary = {"sent": 0, "skipped": 0, "failed": 0}
        group_alert_summary = {"sent": 0, "failed": 0, "recipients": 0, "provider": None, "error": None}
        if trigger_alerts:
            alert_summary = process_price_run_alerts(db, price_run_id=run.id)
            single_loc = next(iter(price_overrides.keys())) if price_overrides and len(price_overrides) == 1 else None
            group_alert_summary = send_group_price_update_notifications(
                db,
                price_run_id=run.id,
                single_sku_location=single_loc,
            )

        run.rows_in = rows_in
        run.rows_changed = rows_changed
        run.finished_at = datetime.now(timezone.utc)
        run.status = "COMPLETED"
        db.commit()

        return {
            "run_id": run.id,
            "status": run.status,
            "rows_in": rows_in,
            "rows_changed": rows_changed,
            "clusters_active": cluster_summary["clusters_active"],
            "changes_logged": cluster_summary["changes_logged"],
            "alerts": alert_summary,
            "group_alerts": group_alert_summary,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        _run_lock.release()


def _scheduled_job() -> None:
    db = SessionLocal()
    try:
        logger.info("Running scheduled price simulator job...")
        result = run_price_ingestion(db, variation_percent=4.5, trigger_alerts=True)
        logger.info("Scheduled price run completed: %s", result)
        try:
            import asyncio
            from app.websocket_manager import ws_manager

            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(ws_manager.broadcast("price_update_completed", result))
                loop.run_until_complete(ws_manager.broadcast("cluster_recalculated", result))
                if result["alerts"]["sent"] > 0:
                    loop.run_until_complete(ws_manager.broadcast("new_price_alert", result["alerts"]))
            finally:
                loop.close()
        except Exception as ws_exc:
            logger.debug("WebSocket broadcast skipped in scheduler thread: %s", ws_exc)
    except RuntimeError as lock_err:
        logger.warning("Skipping overlapping scheduled run: %s", lock_err)
    except Exception as exc:
        logger.exception("Scheduled price run failed: %s", exc)
    finally:
        db.close()


def start_simulator(interval_minutes: Optional[int] = None) -> Dict[str, Any]:
    global _scheduler, _simulator_running
    db = SessionLocal()
    try:
        mins = interval_minutes or int(float(get_config_value(db, "price_simulator_interval_minutes") or 2))
    finally:
        db.close()

    if _scheduler is None:
        _scheduler = BackgroundScheduler(timezone="UTC")
        _scheduler.start()

    if _scheduler.get_job("price_simulator_job"):
        _scheduler.remove_job("price_simulator_job")

    _scheduler.add_job(
        _scheduled_job,
        "interval",
        minutes=max(1, mins),
        id="price_simulator_job",
        max_instances=1,
        coalesce=True,
    )
    _simulator_running = True
    return get_simulator_status()


def stop_simulator() -> Dict[str, Any]:
    global _scheduler, _simulator_running
    if _scheduler and _scheduler.get_job("price_simulator_job"):
        _scheduler.remove_job("price_simulator_job")
    _simulator_running = False
    return get_simulator_status()


def get_simulator_status() -> Dict[str, Any]:
    job = _scheduler.get_job("price_simulator_job") if _scheduler else None
    next_run = job.next_run_time.isoformat() if job and job.next_run_time else None
    return {
        "running": _simulator_running and job is not None,
        "next_run_at": next_run,
    }
