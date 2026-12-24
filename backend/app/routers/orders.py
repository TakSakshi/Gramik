from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Location, Order, OrderItem, PriceCurrent, Product, Retailer
from app.schemas import OrderCreate, OrderStatusUpdate
from app.security import get_current_agent
from app.services.chatbot_service import _generate_order_number
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/api/orders", tags=["orders"])


def _lookup_current_price(
    db: Session, sku_id: int, district: str | None, location_id: int | None
) -> tuple[PriceCurrent | None, Location | None]:
    if location_id is not None:
        row = (
            db.query(PriceCurrent, Location)
            .join(Location, PriceCurrent.location_id == Location.id)
            .filter(PriceCurrent.sku_id == sku_id, PriceCurrent.location_id == location_id)
            .first()
        )
        if row:
            return row
    if district:
        row = (
            db.query(PriceCurrent, Location)
            .join(Location, PriceCurrent.location_id == Location.id)
            .filter(PriceCurrent.sku_id == sku_id, Location.district == district)
            .order_by(PriceCurrent.updated_at.desc())
            .first()
        )
        if row:
            return row
    row = (
        db.query(PriceCurrent, Location)
        .join(Location, PriceCurrent.location_id == Location.id)
        .filter(PriceCurrent.sku_id == sku_id)
        .order_by(PriceCurrent.updated_at.desc())
        .first()
    )
    return row if row else (None, None)


def _serialize_order(db: Session, o: Order, ret: Retailer) -> dict:
    order_district = o.district or ret.district
    items = (
        db.query(OrderItem, Product, Location)
        .join(Product, OrderItem.sku_id == Product.id)
        .outerjoin(Location, OrderItem.location_id == Location.id)
        .filter(OrderItem.order_id == o.id)
        .all()
    )

    serialized_items = []
    market_total = 0.0

    for it, prod, item_loc in items:
        locked_unit = float(it.unit_price)
        locked_sub = float(it.subtotal)
        pc, loc = _lookup_current_price(db, prod.id, order_district, it.location_id)
        market_unit = float(pc.price) if pc else locked_unit
        market_sub = round(market_unit * it.quantity, 2)
        market_total += market_sub
        price_diff = round(market_unit - locked_unit, 2)

        serialized_items.append(
            {
                "id": it.id,
                "sku_id": prod.id,
                "sku_code": prod.sku_code,
                "product_name": prod.name,
                "unit": prod.unit,
                "pack_size": prod.pack_size,
                "location_id": it.location_id or (loc.id if loc else None),
                "dark_store": item_loc.dark_store_name if item_loc else (loc.dark_store_name if loc else None),
                "quantity": it.quantity,
                "unit_price": locked_unit,
                "subtotal": locked_sub,
                "current_market_price": market_unit,
                "current_market_subtotal": market_sub,
                "price_diff": price_diff,
            }
        )

    locked_total = float(o.total)
    return {
        "id": o.id,
        "order_number": o.order_number,
        "retailer_id": ret.id,
        "retailer_name": ret.owner_name,
        "shop_name": ret.shop_name,
        "retailer_phone": ret.phone,
        "district": order_district,
        "status": o.status,
        "price_locked": bool(o.price_locked),
        "locked_at": o.locked_at,
        "total": locked_total,
        "current_market_total": round(market_total, 2),
        "market_diff": round(market_total - locked_total, 2),
        "created_at": o.created_at,
        "items": serialized_items,
    }


@router.get("")
def list_orders(
    status_filter: str | None = Query(None, alias="status"),
    retailer_id: int | None = None,
    search: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = db.query(Order, Retailer).join(Retailer, Order.retailer_id == Retailer.id)
    if status_filter:
        q = q.filter(Order.status == status_filter)
    if retailer_id is not None:
        q = q.filter(Order.retailer_id == retailer_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Order.order_number.ilike(like))
            | (Retailer.shop_name.ilike(like))
            | (Retailer.owner_name.ilike(like))
            | (Retailer.phone.ilike(like))
        )

    total = q.count()
    rows = (
        q.order_by(desc(Order.created_at), desc(Order.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_order(db, o, ret) for o, ret in rows],
    }


@router.get("/{order_id}")
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    row = (
        db.query(Order, Retailer)
        .join(Retailer, Order.retailer_id == Retailer.id)
        .filter(Order.id == order_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Order not found")
    return _serialize_order(db, row[0], row[1])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    ret = db.query(Retailer).filter(Retailer.id == payload.retailer_id).first()
    if not ret:
        raise HTTPException(status_code=404, detail="Retailer not found")

    target_district = payload.district or ret.district
    now = datetime.now(timezone.utc)

    try:
        order_num = _generate_order_number(db)
        order = Order(
            order_number=order_num,
            retailer_id=ret.id,
            district=target_district,
            status="CONFIRMED",
            total=Decimal("0.00"),
            price_locked=True,
            locked_at=now,
        )
        db.add(order)
        db.flush()

        grand_total = Decimal("0.00")
        for item_in in payload.items:
            prod = db.query(Product).filter(Product.id == item_in.sku_id).first()
            if not prod:
                raise HTTPException(status_code=404, detail=f"Product {item_in.sku_id} not found")
            pc, loc = _lookup_current_price(db, prod.id, target_district, item_in.location_id)
            if not pc:
                raise HTTPException(status_code=400, detail=f"No active price for {prod.name}")

            unit_p = Decimal(str(pc.price))
            sub = unit_p * item_in.quantity
            grand_total += sub
            db.add(
                OrderItem(
                    order_id=order.id,
                    sku_id=prod.id,
                    location_id=loc.id if loc else None,
                    quantity=item_in.quantity,
                    unit_price=unit_p,
                    subtotal=sub,
                )
            )

        order.total = grand_total
        db.commit()
        db.refresh(order)
        serialized = _serialize_order(db, order, ret)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    await ws_manager.broadcast(
        "order_created",
        {"order_id": order.id, "order_number": order.order_number, "total": float(order.total)},
    )
    return serialized


@router.put("/{order_id}/status")
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    row = (
        db.query(Order, Retailer)
        .join(Retailer, Order.retailer_id == Retailer.id)
        .filter(Order.id == order_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Order not found")
    o, ret = row
    o.status = payload.status
    db.commit()
    db.refresh(o)
    return _serialize_order(db, o, ret)
