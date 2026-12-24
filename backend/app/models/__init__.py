from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Product(Base):
    __tablename__ = "product"

    id = Column(Integer, primary_key=True, index=True)
    sku_code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False, index=True)
    aliases = Column(JSON, nullable=False, default=list)
    category = Column(String(100), nullable=False, index=True)
    brand = Column(String(100), nullable=False, index=True)
    pack_size = Column(String(50), nullable=False)
    unit = Column(String(30), nullable=False, default="bag")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    current_prices = relationship("PriceCurrent", back_populates="product")
    price_history = relationship("PriceHistory", back_populates="product")
    clusters = relationship("Cluster", back_populates="product")


class Location(Base):
    __tablename__ = "location"

    id = Column(Integer, primary_key=True, index=True)
    district = Column(String(100), nullable=False, index=True)
    dark_store_name = Column(String(150), nullable=False)
    pin_code = Column(String(12), nullable=False, index=True)
    address = Column(String(300), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("district", "dark_store_name", name="uq_location_district_store"),
    )

    current_prices = relationship("PriceCurrent", back_populates="location")


class PriceRun(Base):
    __tablename__ = "price_run"

    id = Column(Integer, primary_key=True, index=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    rows_in = Column(Integer, default=0, nullable=False)
    rows_changed = Column(Integer, default=0, nullable=False)
    status = Column(String(30), default="RUNNING", nullable=False, index=True)


class Agent(Base):
    __tablename__ = "agent"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    phone = Column(String(25), unique=True, nullable=False)
    email = Column(String(150), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="agent")
    active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    clusters = relationship("Cluster", back_populates="agent")
    conversations = relationship("Conversation", back_populates="agent")


class Cluster(Base):
    __tablename__ = "cluster"

    id = Column(Integer, primary_key=True, index=True)
    stable_cluster_key = Column(String(160), nullable=False, index=True)
    label = Column(String(255), nullable=False)
    sku_id = Column(Integer, ForeignKey("product.id"), nullable=False, index=True)
    method = Column(String(60), nullable=False, default="kmeans")
    min_price = Column(Numeric(10, 2), nullable=False)
    max_price = Column(Numeric(10, 2), nullable=False)
    avg_price = Column(Numeric(10, 2), nullable=False)
    member_count = Column(Integer, nullable=False, default=0)
    silhouette_score = Column(Float, nullable=True)
    agent_id = Column(Integer, ForeignKey("agent.id"), nullable=True, index=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    product = relationship("Product", back_populates="clusters")
    agent = relationship("Agent", back_populates="clusters")
    members = relationship("ClusterMember", back_populates="cluster", cascade="all, delete-orphan")
    retailer_links = relationship("RetailerCluster", back_populates="cluster", cascade="all, delete-orphan")


class PriceCurrent(Base):
    __tablename__ = "price_current"

    id = Column(Integer, primary_key=True, index=True)
    sku_id = Column(Integer, ForeignKey("product.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("location.id"), nullable=False, index=True)
    price = Column(Numeric(10, 2), nullable=False)
    previous_price = Column(Numeric(10, 2), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    cluster_id = Column(Integer, ForeignKey("cluster.id"), nullable=True, index=True)

    __table_args__ = (
        UniqueConstraint("sku_id", "location_id", name="uq_price_current_sku_location"),
    )

    product = relationship("Product", back_populates="current_prices")
    location = relationship("Location", back_populates="current_prices")
    cluster = relationship("Cluster")


class PriceHistory(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True, index=True)
    sku_id = Column(Integer, ForeignKey("product.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("location.id"), nullable=False, index=True)
    price = Column(Numeric(10, 2), nullable=False)
    previous_price = Column(Numeric(10, 2), nullable=True)
    run_id = Column(Integer, ForeignKey("price_run.id"), nullable=False, index=True)
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("run_id", "sku_id", "location_id", name="uq_price_history_run_sku_loc"),
        Index("ix_price_history_sku_loc_time", "sku_id", "location_id", "recorded_at"),
    )

    product = relationship("Product", back_populates="price_history")
    location = relationship("Location")
    price_run = relationship("PriceRun")


class ClusterMember(Base):
    __tablename__ = "cluster_member"

    id = Column(Integer, primary_key=True, index=True)
    cluster_id = Column(Integer, ForeignKey("cluster.id"), nullable=False, index=True)
    sku_id = Column(Integer, ForeignKey("product.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("location.id"), nullable=False, index=True)
    since_run_id = Column(Integer, ForeignKey("price_run.id"), nullable=True)

    __table_args__ = (
        UniqueConstraint("cluster_id", "sku_id", "location_id", name="uq_cluster_member"),
    )

    cluster = relationship("Cluster", back_populates="members")
    product = relationship("Product")
    location = relationship("Location")


class ClusterChangeLog(Base):
    __tablename__ = "cluster_change_log"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(Integer, ForeignKey("price_run.id"), nullable=False, index=True)
    cluster_id = Column(Integer, ForeignKey("cluster.id"), nullable=True, index=True)
    sku_id = Column(Integer, ForeignKey("product.id"), nullable=True, index=True)
    location_id = Column(Integer, ForeignKey("location.id"), nullable=True, index=True)
    change_type = Column(String(40), nullable=False, index=True)  # CREATED, REMOVED, RANGE_CHANGED, MEMBER_MOVED
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    cluster = relationship("Cluster")
    product = relationship("Product")
    location = relationship("Location")
    price_run = relationship("PriceRun")


class Retailer(Base):
    __tablename__ = "retailer"

    id = Column(Integer, primary_key=True, index=True)
    phone = Column(String(25), unique=True, nullable=False, index=True)
    shop_name = Column(String(200), nullable=False)
    owner_name = Column(String(150), nullable=False)
    pin_code = Column(String(12), nullable=False, index=True)
    district = Column(String(100), nullable=False, index=True)
    language = Column(String(10), nullable=False, default="hi")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    cluster_links = relationship("RetailerCluster", back_populates="retailer", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="retailer")
    orders = relationship("Order", back_populates="retailer")


class RetailerCluster(Base):
    __tablename__ = "retailer_cluster"

    id = Column(Integer, primary_key=True, index=True)
    retailer_id = Column(Integer, ForeignKey("retailer.id"), nullable=False, index=True)
    cluster_id = Column(Integer, ForeignKey("cluster.id"), nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("retailer_id", "cluster_id", name="uq_retailer_cluster"),
    )

    retailer = relationship("Retailer", back_populates="cluster_links")
    cluster = relationship("Cluster", back_populates="retailer_links")


class Conversation(Base):
    __tablename__ = "conversation"

    id = Column(Integer, primary_key=True, index=True)
    retailer_id = Column(Integer, ForeignKey("retailer.id"), nullable=False, index=True)
    agent_id = Column(Integer, ForeignKey("agent.id"), nullable=True, index=True)
    state = Column(String(50), nullable=False, default="IDLE", index=True)
    status = Column(String(30), nullable=False, default="OPEN", index=True)
    context_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False, index=True)

    retailer = relationship("Retailer", back_populates="conversations")
    agent = relationship("Agent", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", order_by="Message.timestamp")


class Message(Base):
    __tablename__ = "message"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversation.id"), nullable=False, index=True)
    retailer_id = Column(Integer, ForeignKey("retailer.id"), nullable=False, index=True)
    agent_id = Column(Integer, ForeignKey("agent.id"), nullable=True)
    direction = Column(String(20), nullable=False, index=True)  # INBOUND, OUTBOUND
    body = Column(Text, nullable=False)
    provider = Column(String(30), nullable=False, default="simulator")
    wa_message_id = Column(String(120), unique=True, nullable=True, index=True)
    delivery_status = Column(String(30), nullable=False, default="SENT")
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    conversation = relationship("Conversation", back_populates="messages")
    retailer = relationship("Retailer")
    agent = relationship("Agent")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(40), unique=True, nullable=False, index=True)
    retailer_id = Column(Integer, ForeignKey("retailer.id"), nullable=False, index=True)
    district = Column(String(100), nullable=True)
    status = Column(String(30), nullable=False, default="CONFIRMED", index=True)
    total = Column(Numeric(12, 2), nullable=False)
    price_locked = Column(Boolean, nullable=False, default=True)
    locked_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    retailer = relationship("Retailer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    sku_id = Column(Integer, ForeignKey("product.id"), nullable=False, index=True)
    location_id = Column(Integer, ForeignKey("location.id"), nullable=True)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)
    subtotal = Column(Numeric(12, 2), nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product")
    location = relationship("Location")


class NotificationLog(Base):
    __tablename__ = "notification_log"

    id = Column(Integer, primary_key=True, index=True)
    retailer_id = Column(Integer, ForeignKey("retailer.id"), nullable=False, index=True)
    cluster_id = Column(Integer, ForeignKey("cluster.id"), nullable=True, index=True)
    price_run_id = Column(Integer, ForeignKey("price_run.id"), nullable=False, index=True)
    message = Column(Text, nullable=False)
    notification_key = Column(String(180), unique=True, nullable=False, index=True)
    status = Column(String(30), nullable=False, default="SENT", index=True)
    retry_count = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)
    sent_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    retailer = relationship("Retailer")
    cluster = relationship("Cluster")
    price_run = relationship("PriceRun")


class SystemConfig(Base):
    __tablename__ = "system_config"

    key = Column(String(100), primary_key=True)
    value = Column(String(255), nullable=False)
    description = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
