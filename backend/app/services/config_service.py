from typing import Any, Dict
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import SystemConfig

DEFAULT_CONFIG_MAP: Dict[str, Dict[str, str]] = {
    "price_simulator_interval_minutes": {
        "default": lambda s: str(s.PRICE_SIMULATOR_INTERVAL_MINUTES),
        "description": "Interval in minutes for automated price simulator runs",
    },
    "price_alert_threshold_percent": {
        "default": lambda s: str(s.PRICE_ALERT_THRESHOLD_PERCENT),
        "description": "Minimum absolute percentage price change to trigger retailer alerts",
    },
    "clustering_default_k": {
        "default": lambda s: str(s.CLUSTERING_DEFAULT_K),
        "description": "Default K-Means cluster count per comparable SKU group",
    },
    "clustering_random_state": {
        "default": lambda s: str(s.CLUSTERING_RANDOM_STATE),
        "description": "Random state seed for reproducible K-Means clustering",
    },
    "messaging_provider": {
        "default": lambda s: s.MESSAGING_PROVIDER,
        "description": "Active messaging provider (simulator, twilio, meta)",
    },
    "auto_assign_agent": {
        "default": lambda s: "true",
        "description": "Automatically assign least-loaded active agent to new clusters and conversations",
    },
    "whatsapp_alert_recipients": {
        "default": lambda s: "",
        "description": "Comma-separated WhatsApp phone numbers to automatically notify on every price update",
    },
    "twilio_only_broadcast_group": {
        "default": lambda s: "true",
        "description": "When Twilio is active, send live WhatsApp calls only to the configured recipient group (not seeded demo numbers)",
    },
}


def get_config_value(db: Session, key: str) -> str:
    """Return persisted system_config value or fall back to environment defaults."""
    row = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    if row is not None:
        return row.value
    settings = get_settings()
    meta = DEFAULT_CONFIG_MAP.get(key)
    if meta:
        return meta["default"](settings)
    return ""


def set_config_value(db: Session, key: str, value: str, description: str | None = None) -> SystemConfig:
    """Upsert a system configuration key."""
    row = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    if row is None:
        desc = description or DEFAULT_CONFIG_MAP.get(key, {}).get("description", "")
        row = SystemConfig(key=key, value=str(value), description=desc)
        db.add(row)
    else:
        row.value = str(value)
        if description is not None:
            row.description = description
    db.flush()
    return row


def get_all_config(db: Session) -> Dict[str, Any]:
    """Return normalized system configuration dictionary (never includes secrets)."""
    return {
        "price_simulator_interval_minutes": int(float(get_config_value(db, "price_simulator_interval_minutes") or 2)),
        "price_alert_threshold_percent": float(get_config_value(db, "price_alert_threshold_percent") or 2.0),
        "clustering_default_k": int(get_config_value(db, "clustering_default_k") or 2),
        "clustering_random_state": int(get_config_value(db, "clustering_random_state") or 42),
        "messaging_provider": get_config_value(db, "messaging_provider") or "simulator",
        "auto_assign_agent": get_config_value(db, "auto_assign_agent").lower() == "true",
        "whatsapp_alert_recipients": get_config_value(db, "whatsapp_alert_recipients") or "",
        "twilio_only_broadcast_group": (get_config_value(db, "twilio_only_broadcast_group") or "true").lower() == "true",
    }
