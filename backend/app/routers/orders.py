from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Location, Order, OrderItem, PriceCurrent, Product, Retailer
from app.schemas import OrderCreate, OrderStatusUpdate
from app.security import get_current_agent
from app.services.chatbot_service import _generate_order_number

router = APIRouter(prefix="/api/orders", tags=["orders"])


def _serialize_order(db: Session, o: Order, ret: Retailer) -> dict:
    items = (
        db.query(OrderItem, Product)
        .join(Product, OrderItem.sku_id == Product.id)
        .filter(OrderItem.order_id == o.id)
        .all()
    )
    return {
        "id": o.id,
        "order_number": o.order_number,
        "retailer_id": ret.id,
        "retailer_name": ret.owner_name,
        "shop_name": ret.shop_name,
        "retailer_phone": ret.phone,
        "district": ret.district,
        "status": o.status,
        "total": float(o.total),
        "created_at": o.created_at,
        "items": [
            {
                "id": it.id,
                "sku_id": prod.id,
                "sku_code": prod.sku_code,
                "product_name": prod.name,
                "quantity": it.quantity,
                "unit_price": float(it.unit_price),
                "subtotal": float(it.subtotal),
            }
            for it, prod in items
        ],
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
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    ret = db.query(Retailer).filter(Retailer.id == payload.retailer_id).first()
    if not ret:
        raise HTTPException(status_code=404, detail="Retailer not found")

    try:
        order_num = _generate_order_number(db)
        order = Order(order_number=order_num, retailer_id=ret.id, status="CONFIRMED", total=Decimal("0.00"))
        db.add(order)
        db.flush()

        grand_total = Decimal("0.00")
        for item_in in payload.items:
            prod = db.query(Product).filter(Product.id == item_in.sku_id).first()
            if not prod:
                raise HTTPException(status_code=404, detail=f"Product {item_in.sku_id} not found")
            pc = (
                db.query(PriceCurrent)
                .join(Location, PriceCurrent.location_id == Location.id)
                .filter(PriceCurrent.sku_id == prod.id, Location.district == ret.district)
                .first()
            )
            if not pc:
                pc = db.query(PriceCurrent).filter(PriceCurrent.sku_id == prod.id).first()
            if not pc:
                raise HTTPException(status_code=400, detail=f"No active price for {prod.name}")

            unit_p = Decimal(str(pc.price))
            sub = unit_p * item_in.quantity
            grand_total += sub
            db.add(
                OrderItem(
                    order_id=order.id,
                    sku_id=prod.id,
                    quantity=item_in.quantity,
                    unit_price=unit_p,
                    subtotal=sub,
                )
            )

        order.total = grand_total
        db.commit()
        db.refresh(order)
        return _serialize_order(db, order, ret)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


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
