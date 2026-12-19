from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Agent,
    Cluster,
    ClusterChangeLog,
    ClusterMember,
    Location,
    PriceCurrent,
    PriceHistory,
    PriceRun,
    Product,
    Retailer,
    RetailerCluster,
)
from app.security import get_current_agent
from app.services.clustering_service import recalculate_clusters
from app.websocket_manager import ws_manager

router = APIRouter(tags=["clusters"])


@router.get("/api/clusters")
def list_clusters(
    sku_id: int | None = None,
    agent_id: int | None = None,
    active_only: bool = True,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = (
        db.query(Cluster, Product, Agent)
        .join(Product, Cluster.sku_id == Product.id)
        .outerjoin(Agent, Cluster.agent_id == Agent.id)
    )
    if active_only:
        q = q.filter(Cluster.is_active.is_(True))
    if sku_id is not None:
        q = q.filter(Cluster.sku_id == sku_id)
    if agent_id is not None:
        q = q.filter(Cluster.agent_id == agent_id)

    rows = q.order_by(Cluster.id.asc()).all()
    results = []
    for cl, prod, ag in rows:
        member_locs = (
            db.query(Location)
            .join(ClusterMember, ClusterMember.location_id == Location.id)
            .filter(ClusterMember.cluster_id == cl.id)
            .all()
        )
        retailer_count = (
            db.query(func.count(RetailerCluster.id))
            .filter(RetailerCluster.cluster_id == cl.id)
            .scalar()
            or 0
        )
        results.append(
            {
                "id": cl.id,
                "stable_cluster_key": cl.stable_cluster_key,
                "label": cl.label,
                "sku_id": prod.id,
                "sku_code": prod.sku_code,
                "product_name": prod.name,
                "category": prod.category,
                "method": cl.method,
                "min_price": float(cl.min_price),
                "max_price": float(cl.max_price),
                "avg_price": float(cl.avg_price),
                "member_count": cl.member_count,
                "silhouette_score": cl.silhouette_score,
                "retailer_count": retailer_count,
                "districts": sorted({l.district for l in member_locs}),
                "locations": [f"{l.district} ({l.dark_store_name})" for l in member_locs],
                "agent_id": cl.agent_id,
                "agent_name": ag.name if ag else None,
                "updated_at": cl.updated_at,
                "is_active": cl.is_active,
            }
        )
    return results


@router.get("/api/clusters/{cluster_id}")
def get_cluster_detail(
    cluster_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    row = (
        db.query(Cluster, Product, Agent)
        .join(Product, Cluster.sku_id == Product.id)
        .outerjoin(Agent, Cluster.agent_id == Agent.id)
        .filter(Cluster.id == cluster_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Cluster not found")
    cl, prod, ag = row

    members = (
        db.query(ClusterMember, Location, PriceCurrent)
        .join(Location, ClusterMember.location_id == Location.id)
        .outerjoin(
            PriceCurrent,
            (PriceCurrent.sku_id == ClusterMember.sku_id)
            & (PriceCurrent.location_id == ClusterMember.location_id),
        )
        .filter(ClusterMember.cluster_id == cl.id)
        .all()
    )

    retailers = (
        db.query(Retailer)
        .join(RetailerCluster, RetailerCluster.retailer_id == Retailer.id)
        .filter(RetailerCluster.cluster_id == cl.id)
        .order_by(Retailer.id.asc())
        .all()
    )

    changes = (
        db.query(ClusterChangeLog)
        .filter(ClusterChangeLog.cluster_id == cl.id)
        .order_by(desc(ClusterChangeLog.created_at), desc(ClusterChangeLog.id))
        .limit(20)
        .all()
    )

    return {
        "id": cl.id,
        "stable_cluster_key": cl.stable_cluster_key,
        "label": cl.label,
        "sku_id": prod.id,
        "sku_code": prod.sku_code,
        "product_name": prod.name,
        "category": prod.category,
        "method": cl.method,
        "min_price": float(cl.min_price),
        "max_price": float(cl.max_price),
        "avg_price": float(cl.avg_price),
        "member_count": cl.member_count,
        "silhouette_score": cl.silhouette_score,
        "agent": {
            "id": ag.id,
            "name": ag.name,
            "phone": ag.phone,
            "email": ag.email,
            "active": ag.active,
        }
        if ag
        else None,
        "updated_at": cl.updated_at,
        "is_active": cl.is_active,
        "members": [
            {
                "location_id": loc.id,
                "district": loc.district,
                "dark_store_name": loc.dark_store_name,
                "pin_code": loc.pin_code,
                "current_price": float(pc.price) if pc else None,
                "previous_price": float(pc.previous_price) if pc and pc.previous_price else None,
                "since_run_id": cm.since_run_id,
            }
            for cm, loc, pc in members
        ],
        "retailers": [
            {
                "id": r.id,
                "shop_name": r.shop_name,
                "owner_name": r.owner_name,
                "phone": r.phone,
                "district": r.district,
                "language": r.language,
            }
            for r in retailers
        ],
        "recent_changes": [
            {
                "id": ch.id,
                "run_id": ch.run_id,
                "change_type": ch.change_type,
                "old_value": ch.old_value,
                "new_value": ch.new_value,
                "details": ch.details,
                "created_at": ch.created_at,
            }
            for ch in changes
        ],
    }


@router.get("/api/clusters/{cluster_id}/members")
def get_cluster_members(
    cluster_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    cl = db.query(Cluster).filter(Cluster.id == cluster_id).first()
    if not cl:
        raise HTTPException(status_code=404, detail="Cluster not found")
    members = (
        db.query(ClusterMember, Location, PriceCurrent)
        .join(Location, ClusterMember.location_id == Location.id)
        .outerjoin(
            PriceCurrent,
            (PriceCurrent.sku_id == ClusterMember.sku_id)
            & (PriceCurrent.location_id == ClusterMember.location_id),
        )
        .filter(ClusterMember.cluster_id == cluster_id)
        .all()
    )
    return [
        {
            "id": cm.id,
            "sku_id": cm.sku_id,
            "location_id": loc.id,
            "district": loc.district,
            "dark_store_name": loc.dark_store_name,
            "current_price": float(pc.price) if pc else None,
            "since_run_id": cm.since_run_id,
        }
        for cm, loc, pc in members
    ]


@router.get("/api/clusters/{cluster_id}/trends")
def get_cluster_trends(
    cluster_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    cl = db.query(Cluster).filter(Cluster.id == cluster_id).first()
    if not cl:
        raise HTTPException(status_code=404, detail="Cluster not found")
    loc_ids = [
        m.location_id
        for m in db.query(ClusterMember).filter(ClusterMember.cluster_id == cluster_id).all()
    ]
    if not loc_ids:
        return []
    rows = (
        db.query(
            PriceHistory.recorded_at,
            func.min(PriceHistory.price).label("min_p"),
            func.avg(PriceHistory.price).label("avg_p"),
            func.max(PriceHistory.price).label("max_p"),
        )
        .filter(PriceHistory.sku_id == cl.sku_id, PriceHistory.location_id.in_(loc_ids))
        .group_by(PriceHistory.recorded_at)
        .order_by(PriceHistory.recorded_at.asc())
        .all()
    )
    return [
        {
            "timestamp": rec.isoformat(),
            "time": rec.strftime("%H:%M"),
            "min_price": round(float(mn), 2),
            "avg_price": round(float(av), 2),
            "max_price": round(float(mx), 2),
        }
        for rec, mn, av, mx in rows[-24:]
    ]


@router.post("/api/clusters/recalculate")
async def trigger_recalculate_clusters(
    k: int | None = Query(None, ge=1, le=10),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    latest_run = db.query(PriceRun).order_by(desc(PriceRun.id)).first()
    if not latest_run:
        latest_run = PriceRun(status="COMPLETED", rows_in=0, rows_changed=0)
        db.add(latest_run)
        db.flush()

    summary = recalculate_clusters(db, run_id=latest_run.id, k_override=k)
    db.commit()
    await ws_manager.broadcast("cluster_recalculated", summary)
    return summary


@router.get("/api/cluster-changes")
def list_cluster_changes(
    change_type: str | None = None,
    run_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = (
        db.query(ClusterChangeLog, Product, Location, Cluster)
        .outerjoin(Product, ClusterChangeLog.sku_id == Product.id)
        .outerjoin(Location, ClusterChangeLog.location_id == Location.id)
        .outerjoin(Cluster, ClusterChangeLog.cluster_id == Cluster.id)
    )
    if change_type:
        q = q.filter(ClusterChangeLog.change_type == change_type)
    if run_id is not None:
        q = q.filter(ClusterChangeLog.run_id == run_id)

    total = q.count()
    rows = (
        q.order_by(desc(ClusterChangeLog.created_at), desc(ClusterChangeLog.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for ch, prod, loc, cl in rows:
        prev_p = None
        new_p = None
        if ch.sku_id and ch.location_id:
            ph = (
                db.query(PriceHistory)
                .filter(
                    PriceHistory.run_id == ch.run_id,
                    PriceHistory.sku_id == ch.sku_id,
                    PriceHistory.location_id == ch.location_id,
                )
                .first()
            )
            if ph:
                prev_p = float(ph.previous_price) if ph.previous_price is not None else None
                new_p = float(ph.price)

        prev_cluster = ch.old_value if ch.change_type in ("MEMBER_MOVED", "REMOVED") else None
        new_cluster = ch.new_value if ch.change_type in ("MEMBER_MOVED", "CREATED") else (cl.label if cl else None)

        items.append(
            {
                "id": ch.id,
                "timestamp": ch.created_at,
                "price_run_id": ch.run_id,
                "cluster_id": ch.cluster_id,
                "sku": prod.name if prod else None,
                "sku_code": prod.sku_code if prod else None,
                "location": f"{loc.district} - {loc.dark_store_name}" if loc else "All cluster locations",
                "previous_cluster": prev_cluster or ch.old_value,
                "new_cluster": new_cluster or ch.new_value,
                "previous_price": prev_p,
                "new_price": new_p,
                "change_type": ch.change_type,
                "details": ch.details,
            }
        )

    return {"total": total, "page": page, "page_size": page_size, "items": items}
