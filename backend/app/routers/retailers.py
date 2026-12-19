from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Agent,
    Cluster,
    ClusterMember,
    Conversation,
    Location,
    Message,
    Order,
    OrderItem,
    Product,
    Retailer,
    RetailerCluster,
)
from app.schemas import RetailerCreate, RetailerUpdate
from app.security import get_current_agent
from app.services.messaging import normalize_phone

router = APIRouter(prefix="/api/retailers", tags=["retailers"])


def _serialize_retailer(db: Session, r: Retailer) -> dict:
    clusters = (
        db.query(Cluster, Agent)
        .join(RetailerCluster, RetailerCluster.cluster_id == Cluster.id)
        .outerjoin(Agent, Cluster.agent_id == Agent.id)
        .filter(RetailerCluster.retailer_id == r.id, Cluster.is_active.is_(True))
        .all()
    )
    assigned_agents = sorted({ag.name for _, ag in clusters if ag})
    return {
        "id": r.id,
        "phone": r.phone,
        "shop_name": r.shop_name,
        "owner_name": r.owner_name,
        "pin_code": r.pin_code,
        "district": r.district,
        "language": r.language,
        "created_at": r.created_at,
        "clusters": [{"id": cl.id, "label": cl.label, "agent_name": ag.name if ag else None} for cl, ag in clusters],
        "assigned_agent": assigned_agents[0] if assigned_agents else None,
    }


@router.get("")
def list_retailers(
    search: str | None = None,
    district: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    q = db.query(Retailer)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Retailer.shop_name.ilike(like))
            | (Retailer.owner_name.ilike(like))
            | (Retailer.phone.ilike(like))
            | (Retailer.pin_code.ilike(like))
        )
    if district:
        q = q.filter(Retailer.district == district)

    total = q.count()
    rows = q.order_by(Retailer.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_retailer(db, r) for r in rows],
    }


@router.get("/{retailer_id}")
def get_retailer_profile(
    retailer_id: int,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    r = db.query(Retailer).filter(Retailer.id == retailer_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Retailer not found")

    base = _serialize_retailer(db, r)
    orders = (
        db.query(Order)
        .filter(Order.retailer_id == r.id)
        .order_by(desc(Order.created_at))
        .all()
    )
    order_list = []
    for o in orders:
        items = (
            db.query(OrderItem, Product)
            .join(Product, OrderItem.sku_id == Product.id)
            .filter(OrderItem.order_id == o.id)
            .all()
        )
        order_list.append(
            {
                "id": o.id,
                "order_number": o.order_number,
                "status": o.status,
                "total": float(o.total),
                "created_at": o.created_at,
                "items": [
                    {
                        "sku_id": it.sku_id,
                        "product_name": prod.name,
                        "quantity": it.quantity,
                        "unit_price": float(it.unit_price),
                        "subtotal": float(it.subtotal),
                    }
                    for it, prod in items
                ],
            }
        )

    convs = (
        db.query(Conversation, Agent)
        .outerjoin(Agent, Conversation.agent_id == Agent.id)
        .filter(Conversation.retailer_id == r.id)
        .order_by(desc(Conversation.updated_at))
        .all()
    )
    conv_list = []
    for c, ag in convs:
        msgs = (
            db.query(Message)
            .filter(Message.conversation_id == c.id)
            .order_by(Message.timestamp.asc())
            .all()
        )
        conv_list.append(
            {
                "id": c.id,
                "state": c.state,
                "status": c.status,
                "agent_name": ag.name if ag else None,
                "updated_at": c.updated_at,
                "messages": [
                    {
                        "id": m.id,
                        "direction": m.direction,
                        "body": m.body,
                        "delivery_status": m.delivery_status,
                        "timestamp": m.timestamp,
                    }
                    for m in msgs
                ],
            }
        )

    base["orders"] = order_list
    base["conversations"] = conv_list
    return base


@router.post("", status_code=status.HTTP_201_CREATED)
def create_retailer(
    payload: RetailerCreate,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    phone = normalize_phone(payload.phone)
    if db.query(Retailer).filter(Retailer.phone == phone).first():
        raise HTTPException(status_code=409, detail="Retailer phone already registered")

    r = Retailer(
        phone=phone,
        shop_name=payload.shop_name,
        owner_name=payload.owner_name,
        pin_code=payload.pin_code,
        district=payload.district,
        language=payload.language,
    )
    db.add(r)
    db.flush()

    if payload.cluster_ids:
        for cid in payload.cluster_ids:
            if db.query(Cluster).filter(Cluster.id == cid).first():
                db.add(RetailerCluster(retailer_id=r.id, cluster_id=cid))
    else:
        district_clusters = (
            db.query(Cluster)
            .join(ClusterMember, ClusterMember.cluster_id == Cluster.id)
            .join(Location, Location.id == ClusterMember.location_id)
            .filter(Cluster.is_active.is_(True), Location.district == r.district)
            .distinct()
            .limit(5)
            .all()
        )
        for cl in district_clusters:
            db.add(RetailerCluster(retailer_id=r.id, cluster_id=cl.id))

    db.commit()
    db.refresh(r)
    return _serialize_retailer(db, r)


@router.put("/{retailer_id}")
def update_retailer(
    retailer_id: int,
    payload: RetailerUpdate,
    db: Session = Depends(get_db),
    _: Agent = Depends(get_current_agent),
):
    r = db.query(Retailer).filter(Retailer.id == retailer_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Retailer not found")

    data = payload.model_dump(exclude_unset=True)
    cluster_ids = data.pop("cluster_ids", None)
    for k, v in data.items():
        setattr(r, k, v)

    if cluster_ids is not None:
        db.query(RetailerCluster).filter(RetailerCluster.retailer_id == r.id).delete()
        for cid in cluster_ids:
            if db.query(Cluster).filter(Cluster.id == cid).first():
                db.add(RetailerCluster(retailer_id=r.id, cluster_id=cid))

    db.commit()
    db.refresh(r)
    return _serialize_retailer(db, r)
