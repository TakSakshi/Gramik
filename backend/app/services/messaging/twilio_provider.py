import logging
import re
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
        self.account_sid = (settings.TWILIO_ACCOUNT_SID or "").strip()
        self.auth_token = (settings.TWILIO_AUTH_TOKEN or "").strip()
        self.from_number = (settings.TWILIO_WHATSAPP_FROM or "").strip()
        self.backend_url = (settings.BACKEND_URL or "").strip().rstrip("/")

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
                else f"whatsapp:{normalize_phone(self.from_number)}"
            )
            create_kwargs: Dict[str, Any] = {"body": body, "from_": from_wa, "to": to_wa}
            if self.backend_url.startswith("https://"):
                create_kwargs["status_callback"] = f"{self.backend_url}/api/webhooks/twilio/status"
            msg = client.messages.create(**create_kwargs)
            return SendMessageResult(
                provider=self.name,
                wa_message_id=msg.sid,
                status=(msg.status or "SENT").upper(),
            )
        except Exception as exc:
            logger.exception("Twilio send_message failed: %s", exc)
            status_code = getattr(exc, "status", None)
            err_code = getattr(exc, "code", None)
            clean_err = re.sub(r"\x1b\[[0-9;]*m", "", str(exc)).strip()
            clean_err = re.sub(r"\s+", " ", clean_err)
            if err_code == 63038 or "63038" in clean_err:
                clean_err = (
                    "Twilio Sandbox daily limit (50 messages/day) reached on this account (code 63038). "
                    "It resets automatically after 24 hours."
                )
            retryable = not (
                err_code == 63038
                or "63038" in clean_err
                or (isinstance(status_code, int) and 400 <= status_code < 500 and status_code != 429)
            )
            return SendMessageResult(
                provider=self.name,
                wa_message_id=f"twilio_err_{uuid.uuid4().hex[:10]}",
                status="FAILED",
                error=clean_err,
                retryable=retryable,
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
