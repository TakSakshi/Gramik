from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Cluster, Location, PriceCurrent, PriceHistory, PriceRun, Product
from app.schemas import PriceRunRequest, PriceUpdateManualRequest
from app.security import get_current_agent
from app.services.price_simulator import (
    get_simulator_status,
    run_price_ingestion,
    start_simulator,
    stop_simulator,
)
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/api/prices", tags=["prices"])


@router.get("")
def list_current_prices(
    search: str | None = None,
    sku_id: int | None = None,
    district: str | None = None,
    category: str | None = None,
    sort_by: str = Query("updated_at", pattern="^(price|updated_at|product_name|district|pct_change)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=250),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = (
        db.query(PriceCurrent, Product, Location, Cluster)
        .join(Product, PriceCurrent.sku_id == Product.id)
        .join(Location, PriceCurrent.location_id == Location.id)
        .outerjoin(Cluster, PriceCurrent.cluster_id == Cluster.id)
    )
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Product.name.ilike(like))
            | (Product.sku_code.ilike(like))
            | (Product.brand.ilike(like))
            | (Location.district.ilike(like))
            | (Location.dark_store_name.ilike(like))
        )
    if sku_id is not None:
        q = q.filter(PriceCurrent.sku_id == sku_id)
    if district:
        q = q.filter(Location.district == district)
    if category:
        q = q.filter(Product.category == category)

    rows = q.all()
    items = []
    for pc, prod, loc, cl in rows:
        curr_p = float(pc.price)
        prev_p = float(pc.previous_price) if pc.previous_price is not None else curr_p
        pct_change = round(((curr_p - prev_p) / prev_p) * 100.0, 2) if prev_p > 0 else 0.0
        items.append(
            {
                "id": pc.id,
                "sku_id": prod.id,
                "sku_code": prod.sku_code,
                "product_name": prod.name,
                "brand": prod.brand,
                "pack_size": prod.pack_size,
                "unit": prod.unit,
                "category": prod.category,
                "location_id": loc.id,
                "district": loc.district,
                "dark_store": loc.dark_store_name,
                "current_price": curr_p,
                "previous_price": prev_p,
                "pct_change": pct_change,
                "updated_at": pc.updated_at,
                "cluster_id": pc.cluster_id,
                "cluster_label": cl.label if cl else None,
            }
        )

    reverse = sort_dir == "desc"
    if sort_by == "price":
        items.sort(key=lambda x: x["current_price"], reverse=reverse)
    elif sort_by == "product_name":
        items.sort(key=lambda x: x["product_name"].lower(), reverse=reverse)
    elif sort_by == "district":
        items.sort(key=lambda x: x["district"].lower(), reverse=reverse)
    elif sort_by == "pct_change":
        items.sort(key=lambda x: x["pct_change"], reverse=reverse)
    else:
        items.sort(key=lambda x: (x["updated_at"], x["id"]), reverse=reverse)

    total = len(items)
    start = (page - 1) * page_size
    paged = items[start : start + page_size]

    return {"total": total, "page": page, "page_size": page_size, "items": paged}


@router.get("/locations")
def list_locations(
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    locs = db.query(Location).order_by(Location.district.asc(), Location.id.asc()).all()
    return [
        {
            "id": l.id,
            "district": l.district,
            "dark_store_name": l.dark_store_name,
            "pin_code": l.pin_code,
            "address": l.address,
        }
        for l in locs
    ]


@router.get("/history")
def get_price_history(
    sku_id: int | None = None,
    location_id: int | None = None,
    run_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = (
        db.query(PriceHistory, Product, Location)
        .join(Product, PriceHistory.sku_id == Product.id)
        .join(Location, PriceHistory.location_id == Location.id)
    )
    if sku_id is not None:
        q = q.filter(PriceHistory.sku_id == sku_id)
    if location_id is not None:
        q = q.filter(PriceHistory.location_id == location_id)
    if run_id is not None:
        q = q.filter(PriceHistory.run_id == run_id)

    total = q.count()
    rows = (
        q.order_by(desc(PriceHistory.recorded_at), desc(PriceHistory.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    items = []
    for ph, prod, loc in rows:
        p_val = float(ph.price)
        prev_val = float(ph.previous_price) if ph.previous_price is not None else p_val
        pct = round(((p_val - prev_val) / prev_val) * 100.0, 2) if prev_val > 0 else 0.0
        items.append(
            {
                "id": ph.id,
                "run_id": ph.run_id,
                "sku_id": prod.id,
                "sku_code": prod.sku_code,
                "product_name": prod.name,
                "location_id": loc.id,
                "district": loc.district,
                "dark_store": loc.dark_store_name,
                "price": p_val,
                "previous_price": prev_val,
                "pct_change": pct,
                "recorded_at": ph.recorded_at,
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/current/{sku_id}")
def get_current_price_for_sku(
    sku_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    prod = db.query(Product).filter(Product.id == sku_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")
    rows = (
        db.query(PriceCurrent, Location, Cluster)
        .join(Location, PriceCurrent.location_id == Location.id)
        .outerjoin(Cluster, PriceCurrent.cluster_id == Cluster.id)
        .filter(PriceCurrent.sku_id == sku_id)
        .order_by(asc(Location.district))
        .all()
    )
    return {
        "sku_id": prod.id,
        "sku_code": prod.sku_code,
        "product_name": prod.name,
        "locations": [
            {
                "location_id": loc.id,
                "district": loc.district,
                "dark_store": loc.dark_store_name,
                "price": float(pc.price),
                "previous_price": float(pc.previous_price) if pc.previous_price else None,
                "cluster_id": pc.cluster_id,
                "cluster_label": cl.label if cl else None,
                "updated_at": pc.updated_at,
            }
            for pc, loc, cl in rows
        ],
    }


@router.post("/run")
async def trigger_price_run(
    payload: PriceRunRequest | None = None,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    req = payload or PriceRunRequest()
    try:
        result = await run_in_threadpool(
            run_price_ingestion,
            db,
            req.variation_percent,
            req.trigger_alerts,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    await ws_manager.broadcast("price_update_completed", result)
    await ws_manager.broadcast("cluster_recalculated", result)
    if result["alerts"]["sent"] > 0:
        await ws_manager.broadcast("new_price_alert", result["alerts"])
    return result


@router.post("/update")
async def update_single_price(
    payload: PriceUpdateManualRequest,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    pc = (
        db.query(PriceCurrent)
        .filter(PriceCurrent.sku_id == payload.sku_id, PriceCurrent.location_id == payload.location_id)
        .first()
    )
    if not pc:
        raise HTTPException(status_code=404, detail="Price entry for SKU and location not found")

    try:
        result = await run_in_threadpool(
            run_price_ingestion,
            db,
            4.5,
            payload.trigger_alerts,
            {(payload.sku_id, payload.location_id): payload.new_price},
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    await ws_manager.broadcast("price_update_completed", result)
    await ws_manager.broadcast("cluster_recalculated", result)
    if result["alerts"]["sent"] > 0:
        await ws_manager.broadcast("new_price_alert", result["alerts"])
    return result


@router.get("/runs")
def list_price_runs(
    limit: int = Query(30, ge=1, le=200),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    runs = db.query(PriceRun).order_by(desc(PriceRun.id)).limit(limit).all()
    return [
        {
            "id": r.id,
            "started_at": r.started_at,
            "finished_at": r.finished_at,
            "rows_in": r.rows_in,
            "rows_changed": r.rows_changed,
            "status": r.status,
        }
        for r in runs
    ]


@router.get("/simulator/status")
def simulator_status(_: Agent = Depends(get_current_agent)):
    return get_simulator_status()


@router.post("/simulator/start")
def simulator_start(_: Agent = Depends(get_current_agent)):
    return start_simulator()


@router.post("/simulator/stop")
def simulator_stop(_: Agent = Depends(get_current_agent)):
    return stop_simulator()
