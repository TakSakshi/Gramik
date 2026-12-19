from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class NormalizedInboundMessage:
    from_phone: str
    body: str
    wa_message_id: Optional[str]
    provider: str
    raw: Dict[str, Any]


@dataclass
class SendMessageResult:
    provider: str
    wa_message_id: str
    status: str  # SENT, DELIVERED, FAILED
    error: Optional[str] = None
    retryable: bool = True


class MessagingProvider(ABC):
    """Abstract interface for interchangeable WhatsApp messaging providers."""

    name: str = "base"

    @abstractmethod
    def send_message(
        self,
        to_phone: str,
        body: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendMessageResult:
        """Send an outbound WhatsApp message."""

    @abstractmethod
    def receive_webhook(self, payload: Dict[str, Any]) -> NormalizedInboundMessage:
        """Normalize an incoming provider webhook payload into internal format."""

    @abstractmethod
    def verify_webhook(
        self,
        headers: Dict[str, str],
        raw_body: bytes,
        url: str = "",
        form_params: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Verify incoming webhook authenticity / signature."""

    @abstractmethod
    def get_delivery_status(self, wa_message_id: str) -> str:
        """Check or return delivery status for an outbound message ID."""
