from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Agent,
    Cluster,
    ClusterChangeLog,
    Conversation,
    Location,
    NotificationLog,
    Order,
    PriceCurrent,
    PriceHistory,
    PriceRun,
    Product,
    Retailer,
)
from app.security import get_current_agent

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    total_products = db.query(func.count(Product.id)).scalar() or 0
    total_retailers = db.query(func.count(Retailer.id)).scalar() or 0
    total_districts = db.query(func.count(func.distinct(Location.district))).scalar() or 0
    total_agents = db.query(func.count(Agent.id)).filter(Agent.role == "agent").scalar() or 0
    active_clusters = db.query(func.count(Cluster.id)).filter(Cluster.is_active.is_(True)).scalar() or 0
    total_price_updates = db.query(func.count(PriceRun.id)).scalar() or 0
    price_changes_detected = (
        db.query(func.sum(PriceRun.rows_changed)).scalar() or 0
    )
    pending_conversations = (
        db.query(func.count(Conversation.id))
        .filter(Conversation.status.in_(["WAITING_AGENT", "ACTIVE"]))
        .scalar()
        or 0
    )
    total_orders = db.query(func.count(Order.id)).scalar() or 0
    total_alerts = db.query(func.count(NotificationLog.id)).scalar() or 0

    return {
        "total_products": total_products,
        "total_retailers": total_retailers,
        "total_districts": total_districts,
        "total_agents": total_agents,
        "current_price_clusters": active_clusters,
        "total_price_updates": total_price_updates,
        "price_changes_detected": int(price_changes_detected),
        "pending_agent_conversations": pending_conversations,
        "total_orders": total_orders,
        "total_alerts_sent": total_alerts,
    }


@router.get("/price-trends")
def get_price_trends(
    sku_id: int | None = None,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    """24-hour price movement, district comparison, and price changes over time."""
    if sku_id is None:
        dap = db.query(Product).filter(Product.sku_code == "GRM-FERT-001").first()
        if not dap:
            dap = db.query(Product).order_by(Product.id.asc()).first()
        sku_id = dap.id if dap else None

    since = datetime.now(timezone.utc) - timedelta(hours=36)

    # 1. Price movement over 24 hours for selected SKU by district
    movement_series = []
    if sku_id:
        rows = (
            db.query(
                PriceHistory.recorded_at,
                Location.district,
                func.avg(PriceHistory.price).label("avg_price"),
            )
            .join(Location, PriceHistory.location_id == Location.id)
            .filter(PriceHistory.sku_id == sku_id, PriceHistory.recorded_at >= since)
            .group_by(PriceHistory.recorded_at, Location.district)
            .order_by(PriceHistory.recorded_at.asc())
            .all()
        )
        buckets = {}
        for rec_at, dist, avg_p in rows:
            ts_label = rec_at.astimezone(timezone.utc).strftime("%H:%M")
            iso_key = rec_at.isoformat()
            if iso_key not in buckets:
                buckets[iso_key] = {"time": ts_label, "timestamp": iso_key}
            buckets[iso_key][dist] = round(float(avg_p), 2)
        movement_series = list(buckets.values())[-24:]

    # 2. District-wise current price comparison for selected SKU (or top fertilisers)
    district_comparison = []
    if sku_id:
        dist_rows = (
            db.query(
                Location.district,
                func.min(PriceCurrent.price).label("min_price"),
                func.avg(PriceCurrent.price).label("avg_price"),
                func.max(PriceCurrent.price).label("max_price"),
            )
            .join(Location, PriceCurrent.location_id == Location.id)
            .filter(PriceCurrent.sku_id == sku_id)
            .group_by(Location.district)
            .order_by(Location.district.asc())
            .all()
        )
        district_comparison = [
            {
                "district": d,
                "min_price": round(float(mn), 2),
                "avg_price": round(float(av), 2),
                "max_price": round(float(mx), 2),
            }
            for d, mn, av, mx in dist_rows
        ]

    # 3. Price changes over time (across recent runs)
    runs = db.query(PriceRun).order_by(PriceRun.id.desc()).limit(24).all()
    changes_over_time = [
        {
            "run_id": f"#{r.id}",
            "time": r.started_at.astimezone(timezone.utc).strftime("%H:%M"),
            "rows_changed": r.rows_changed,
            "rows_in": r.rows_in,
        }
        for r in reversed(runs)
    ]

    return {
        "sku_id": sku_id,
        "price_movement_24h": movement_series,
        "district_comparison": district_comparison,
        "price_changes_over_time": changes_over_time,
    }


@router.get("/cluster-distribution")
def get_cluster_distribution(
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    """Number of SKU-location members in each cluster & clusters by category."""
    clusters = (
        db.query(Cluster, Product)
        .join(Product, Cluster.sku_id == Product.id)
        .filter(Cluster.is_active.is_(True))
        .order_by(Cluster.member_count.desc(), Cluster.id.asc())
        .all()
    )
    by_cluster = [
        {
            "cluster_id": cl.id,
            "name": f"#{cl.id} {prod.name[:16]}",
            "label": cl.label,
            "members": cl.member_count,
            "avg_price": float(cl.avg_price),
            "category": prod.category,
        }
        for cl, prod in clusters[:14]
    ]

    cat_rows = (
        db.query(Product.category, func.count(Cluster.id))
        .join(Product, Cluster.sku_id == Product.id)
        .filter(Cluster.is_active.is_(True))
        .group_by(Product.category)
        .all()
    )
    by_category = [{"category": cat, "clusters": cnt} for cat, cnt in cat_rows]

    return {"by_cluster": by_cluster, "by_category": by_category}


@router.get("/recent-activity")
def get_recent_activity(
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    recent_runs = db.query(PriceRun).order_by(PriceRun.id.desc()).limit(6).all()
    recent_changes = (
        db.query(ClusterChangeLog, Product)
        .outerjoin(Product, ClusterChangeLog.sku_id == Product.id)
        .order_by(ClusterChangeLog.created_at.desc(), ClusterChangeLog.id.desc())
        .limit(8)
        .all()
    )
    recent_alerts = (
        db.query(NotificationLog, Retailer)
        .join(Retailer, NotificationLog.retailer_id == Retailer.id)
        .order_by(NotificationLog.sent_at.desc(), NotificationLog.id.desc())
        .limit(8)
        .all()
    )
    price_change_rows = (
        db.query(PriceHistory, Product, Location)
        .join(Product, PriceHistory.sku_id == Product.id)
        .join(Location, PriceHistory.location_id == Location.id)
        .filter(
            PriceHistory.previous_price.isnot(None),
            PriceHistory.price != PriceHistory.previous_price,
        )
        .order_by(PriceHistory.recorded_at.desc(), PriceHistory.id.desc())
        .limit(12)
        .all()
    )

    recent_price_changes = []
    for ph, prod, loc in price_change_rows:
        old_p = float(ph.previous_price or 0)
        new_p = float(ph.price or 0)
        pct = round(((new_p - old_p) / old_p) * 100.0, 2) if old_p > 0 else 0.0
        recent_price_changes.append(
            {
                "id": ph.id,
                "run_id": ph.run_id,
                "sku_id": prod.id,
                "sku_code": prod.sku_code,
                "product_name": prod.name,
                "category": prod.category,
                "district": loc.district,
                "dark_store": loc.dark_store_name,
                "previous_price": old_p,
                "new_price": new_p,
                "pct_change": pct,
                "recorded_at": ph.recorded_at,
            }
        )

    return {
        "recent_price_changes": recent_price_changes,
        "recent_price_updates": [
            {
                "id": r.id,
                "started_at": r.started_at,
                "finished_at": r.finished_at,
                "rows_in": r.rows_in,
                "rows_changed": r.rows_changed,
                "status": r.status,
            }
            for r in recent_runs
        ],
        "recent_cluster_changes": [
            {
                "id": ch.id,
                "run_id": ch.run_id,
                "cluster_id": ch.cluster_id,
                "sku_name": prod.name if prod else None,
                "change_type": ch.change_type,
                "old_value": ch.old_value,
                "new_value": ch.new_value,
                "details": ch.details,
                "created_at": ch.created_at,
            }
            for ch, prod in recent_changes
        ],
        "recent_alerts": [
            {
                "id": nl.id,
                "retailer_id": nl.retailer_id,
                "shop_name": ret.shop_name,
                "district": ret.district,
                "status": nl.status,
                "message": nl.message,
                "sent_at": nl.sent_at,
            }
            for nl, ret in recent_alerts
        ],
    }
