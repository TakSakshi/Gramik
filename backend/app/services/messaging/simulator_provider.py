import uuid
from typing import Any, Dict, Optional

from app.services.messaging.base import (
    MessagingProvider,
    NormalizedInboundMessage,
    SendMessageResult,
)


def normalize_phone(phone: str) -> str:
    cleaned = phone.strip().replace("whatsapp:", "").replace(" ", "")
    if cleaned and not cleaned.startswith("+") and cleaned.isdigit():
        if len(cleaned) == 10:
            cleaned = "+91" + cleaned
        elif len(cleaned) == 12 and cleaned.startswith("91"):
            cleaned = "+" + cleaned
    return cleaned


class SimulatorProvider(MessagingProvider):
    """Built-in WhatsApp-style simulator messaging provider."""

    name = "simulator"

    def send_message(
        self,
        to_phone: str,
        body: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendMessageResult:
        msg_id = f"sim_{uuid.uuid4().hex[:16]}"
        return SendMessageResult(
            provider=self.name,
            wa_message_id=msg_id,
            status="DELIVERED",
        )

    def receive_webhook(self, payload: Dict[str, Any]) -> NormalizedInboundMessage:
        phone = normalize_phone(str(payload.get("phone") or payload.get("from") or ""))
        body = str(payload.get("message") or payload.get("body") or "").strip()
        wa_id = payload.get("wa_message_id") or f"sim_in_{uuid.uuid4().hex[:14]}"
        return NormalizedInboundMessage(
            from_phone=phone,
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
        return True

    def get_delivery_status(self, wa_message_id: str) -> str:
        return "DELIVERED"
