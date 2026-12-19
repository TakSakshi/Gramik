import logging
import uuid
from typing import Any, Dict, Optional

from twilio.request_validator import RequestValidator
from twilio.rest import Client

from app.config import Settings
from app.services.messaging.base import (
    MessagingProvider,
    NormalizedInboundMessage,
    SendMessageResult,
)
from app.services.messaging.simulator_provider import normalize_phone

logger = logging.getLogger(__name__)


class TwilioWhatsAppProvider(MessagingProvider):
    """Twilio WhatsApp Sandbox / Business API integration."""

    name = "twilio"

    def __init__(self, settings: Settings) -> None:
        self.account_sid = settings.TWILIO_ACCOUNT_SID or ""
        self.auth_token = settings.TWILIO_AUTH_TOKEN or ""
        self.from_number = settings.TWILIO_WHATSAPP_FROM or ""

    def is_configured(self) -> bool:
        return bool(self.account_sid and self.auth_token and self.from_number)

    def send_message(
        self,
        to_phone: str,
        body: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendMessageResult:
        if not self.is_configured():
            return SendMessageResult(
                provider=self.name,
                wa_message_id=f"twilio_unconfigured_{uuid.uuid4().hex[:10]}",
                status="FAILED",
                error="Twilio credentials are not configured",
            )
        try:
            client = Client(self.account_sid, self.auth_token)
            to_wa = to_phone if to_phone.startswith("whatsapp:") else f"whatsapp:{normalize_phone(to_phone)}"
            from_wa = (
                self.from_number
                if self.from_number.startswith("whatsapp:")
                else f"whatsapp:{self.from_number}"
            )
            msg = client.messages.create(body=body, from_=from_wa, to=to_wa)
            return SendMessageResult(
                provider=self.name,
                wa_message_id=msg.sid,
                status=(msg.status or "SENT").upper(),
            )
        except Exception as exc:
            logger.exception("Twilio send_message failed: %s", exc)
            return SendMessageResult(
                provider=self.name,
                wa_message_id=f"twilio_err_{uuid.uuid4().hex[:10]}",
                status="FAILED",
                error=str(exc),
            )

    def receive_webhook(self, payload: Dict[str, Any]) -> NormalizedInboundMessage:
        from_raw = str(payload.get("From") or payload.get("from") or "")
        body = str(payload.get("Body") or payload.get("body") or "").strip()
        wa_id = payload.get("MessageSid") or payload.get("SmsMessageSid") or f"tw_{uuid.uuid4().hex[:12]}"
        return NormalizedInboundMessage(
            from_phone=normalize_phone(from_raw),
            body=body,
            wa_message_id=str(wa_id),
            provider=self.name,
            raw=payload,
        )

    def verify_webhook(
        self,
        headers: Dict[str, str],
        raw_body: bytes,
        url: str = "",
        form_params: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if not self.auth_token:
            return False
        signature = headers.get("x-twilio-signature") or headers.get("X-Twilio-Signature") or ""
        if not signature:
            return False
        validator = RequestValidator(self.auth_token)
        return bool(validator.validate(url, form_params or {}, signature))

    def get_delivery_status(self, wa_message_id: str) -> str:
        if not self.is_configured():
            return "UNKNOWN"
        try:
            client = Client(self.account_sid, self.auth_token)
            msg = client.messages(wa_message_id).fetch()
            return (msg.status or "SENT").upper()
        except Exception:
            return "UNKNOWN"
