import logging
from typing import Dict, Optional
from sqlalchemy.orm import Session

from app.config import get_settings
from app.services.config_service import get_config_value
from app.services.messaging.base import MessagingProvider
from app.services.messaging.meta_provider import MetaWhatsAppProvider
from app.services.messaging.simulator_provider import SimulatorProvider
from app.services.messaging.twilio_provider import TwilioWhatsAppProvider

logger = logging.getLogger(__name__)


def get_messaging_provider(
    db: Optional[Session] = None,
    provider_override: Optional[str] = None,
) -> MessagingProvider:
    """
    Resolve configured messaging provider.
    Falls back cleanly to SimulatorProvider if external credentials are missing.
    """
    settings = get_settings()
    selected = (
        provider_override
        or (get_config_value(db, "messaging_provider") if db is not None else settings.MESSAGING_PROVIDER)
        or "simulator"
    ).lower().strip()

    if selected == "twilio":
        provider = TwilioWhatsAppProvider(settings)
        if provider.is_configured():
            return provider
        logger.warning("Twilio selected but credentials missing; falling back to SimulatorProvider.")
        return SimulatorProvider()

    if selected == "meta":
        provider = MetaWhatsAppProvider(settings)
        if provider.is_configured():
            return provider
        logger.warning("Meta WhatsApp selected but credentials missing; falling back to SimulatorProvider.")
        return SimulatorProvider()

    return SimulatorProvider()


def get_provider_status_summary() -> Dict[str, Dict[str, object]]:
    """Return safe, secret-free readiness flags for all providers."""
    settings = get_settings()
    twilio_p = TwilioWhatsAppProvider(settings)
    meta_p = MetaWhatsAppProvider(settings)
    return {
        "simulator": {"configured": True, "description": "Built-in WhatsApp simulator"},
        "twilio": {
            "configured": twilio_p.is_configured(),
            "description": "Twilio WhatsApp Sandbox (requires TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM)",
        },
        "meta": {
            "configured": meta_p.is_configured(),
            "description": "Meta WhatsApp Cloud API (requires META_WHATSAPP_TOKEN, META_PHONE_NUMBER_ID)",
        },
    }
