import hashlib
import hmac
import logging
import uuid
from typing import Any, Dict, Optional

import httpx

from app.config import Settings
from app.services.messaging.base import (
    MessagingProvider,
    NormalizedInboundMessage,
    SendMessageResult,
)
from app.services.messaging.simulator_provider import normalize_phone

logger = logging.getLogger(__name__)


class MetaWhatsAppProvider(MessagingProvider):
    """Meta WhatsApp Cloud API extension point."""

    name = "meta"

    def __init__(self, settings: Settings) -> None:
        self.token = settings.META_WHATSAPP_TOKEN or ""
        self.phone_number_id = settings.META_PHONE_NUMBER_ID or ""
        self.verify_token = settings.META_VERIFY_TOKEN or ""
        self.app_secret = settings.META_APP_SECRET or ""
        self.api_version = settings.META_API_VERSION or "v20.0"

    def is_configured(self) -> bool:
        return bool(self.token and self.phone_number_id)

    def send_message(
        self,
        to_phone: str,
        body: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendMessageResult:
        if not self.is_configured():
            return SendMessageResult(
                provider=self.name,
                wa_message_id=f"meta_unconfigured_{uuid.uuid4().hex[:10]}",
                status="FAILED",
                error="Meta WhatsApp credentials are not configured",
            )
        url = f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": normalize_phone(to_phone).lstrip("+"),
            "type": "text",
            "text": {"body": body},
        }
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                wa_id = (data.get("messages") or [{}])[0].get("id") or f"meta_{uuid.uuid4().hex[:12]}"
                return SendMessageResult(provider=self.name, wa_message_id=wa_id, status="SENT")
        except Exception as exc:
            logger.exception("Meta send_message failed: %s", exc)
            return SendMessageResult(
                provider=self.name,
                wa_message_id=f"meta_err_{uuid.uuid4().hex[:10]}",
                status="FAILED",
                error=str(exc),
            )

    def receive_webhook(self, payload: Dict[str, Any]) -> NormalizedInboundMessage:
        try:
            entry = (payload.get("entry") or [{}])[0]
            changes = (entry.get("changes") or [{}])[0]
            value = changes.get("value") or {}
            msg = (value.get("messages") or [{}])[0]
            from_phone = normalize_phone(str(msg.get("from") or ""))
            body = str((msg.get("text") or {}).get("body") or "").strip()
            wa_id = msg.get("id") or f"meta_in_{uuid.uuid4().hex[:12]}"
        except Exception:
            from_phone = ""
            body = ""
            wa_id = f"meta_in_{uuid.uuid4().hex[:12]}"

        return NormalizedInboundMessage(
            from_phone=from_phone,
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
        if not self.app_secret:
            return False
        sig_header = headers.get("x-hub-signature-256") or headers.get("X-Hub-Signature-256") or ""
        if not sig_header.startswith("sha256="):
            return False
        expected = "sha256=" + hmac.new(
            self.app_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, sig_header)

    def get_delivery_status(self, wa_message_id: str) -> str:
        return "SENT"
