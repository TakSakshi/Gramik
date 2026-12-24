from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class AgentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    phone: str
    email: str
    role: str
    active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    agent: AgentSummary


class ProductCreate(BaseModel):
    sku_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=200)
    aliases: List[str] = Field(default_factory=list)
    category: str = Field(..., min_length=2, max_length=100)
    brand: str = Field(..., min_length=1, max_length=100)
    pack_size: str = Field(..., min_length=1, max_length=50)
    unit: str = Field(default="bag", max_length=30)


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    aliases: Optional[List[str]] = None
    category: Optional[str] = None
    brand: Optional[str] = None
    pack_size: Optional[str] = None
    unit: Optional[str] = None


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sku_code: str
    name: str
    aliases: List[str]
    category: str
    brand: str
    pack_size: str
    unit: str
    created_at: datetime


class PriceUpdateManualRequest(BaseModel):
    sku_id: int
    location_id: int
    new_price: float = Field(..., gt=0)
    trigger_alerts: bool = True


class PriceRunRequest(BaseModel):
    variation_percent: float = Field(default=4.5, ge=0.1, le=25.0)
    trigger_alerts: bool = True


class RetailerCreate(BaseModel):
    phone: str = Field(..., min_length=10, max_length=25)
    shop_name: str = Field(..., min_length=2, max_length=200)
    owner_name: str = Field(..., min_length=2, max_length=150)
    pin_code: str = Field(..., min_length=6, max_length=12)
    district: str = Field(..., min_length=2, max_length=100)
    language: str = Field(default="hi", pattern="^(hi|en)$")
    cluster_ids: Optional[List[int]] = None


class RetailerUpdate(BaseModel):
    shop_name: Optional[str] = None
    owner_name: Optional[str] = None
    pin_code: Optional[str] = None
    district: Optional[str] = None
    language: Optional[str] = Field(default=None, pattern="^(hi|en)$")
    cluster_ids: Optional[List[int]] = None


class OrderItemInput(BaseModel):
    sku_id: int
    quantity: int = Field(..., gt=0)
    location_id: Optional[int] = None


class OrderCreate(BaseModel):
    retailer_id: int
    district: Optional[str] = None
    items: List[OrderItemInput] = Field(..., min_length=1)


class OrderStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(CONFIRMED|PROCESSING|DISPATCHED|DELIVERED|CANCELLED)$")


class ConversationAssignRequest(BaseModel):
    agent_id: int


class MessageCreateRequest(BaseModel):
    body: str = Field(..., min_length=1)


class SimulatorWebhookRequest(BaseModel):
    phone: str = Field(..., min_length=8)
    message: str = Field(..., min_length=1)
    wa_message_id: Optional[str] = None


class SettingsUpdateRequest(BaseModel):
    price_simulator_interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    price_alert_threshold_percent: Optional[float] = Field(default=None, ge=0.1, le=50.0)
    clustering_default_k: Optional[int] = Field(default=None, ge=1, le=10)
    clustering_random_state: Optional[int] = Field(default=None, ge=0, le=99999)
    messaging_provider: Optional[str] = Field(default=None, pattern="^(simulator|twilio|meta)$")
    auto_assign_agent: Optional[bool] = None
    whatsapp_alert_recipients: Optional[str] = None
    twilio_only_broadcast_group: Optional[bool] = None


class AgentStatusUpdate(BaseModel):
    active: bool


class TestNotificationRequest(BaseModel):
    retailer_id: int
    message: Optional[str] = None


class SendCropMessageRequest(BaseModel):
    retailer_id: Optional[int] = None
    phone: Optional[str] = None
    use_sandbox_default: bool = False
    use_alert_group: bool = False
    sku_ids: List[int] = Field(default_factory=list)
    district: str = Field(default="Lucknow")
    custom_message: Optional[str] = None
    language: str = Field(default="hi", pattern="^(hi|en)$")
    provider_override: Optional[str] = Field(default=None, pattern="^(simulator|twilio|meta)$")
