import json
import logging
from typing import Any, Dict, List, Optional
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages active WebSocket connections for real-time agent and dashboard updates."""

    def __init__(self) -> None:
        self.active_connections: List[Dict[str, Any]] = []

    async def connect(
        self,
        websocket: WebSocket,
        agent_id: Optional[int] = None,
        role: str = "agent",
        channel: str = "dashboard",
    ) -> None:
        await websocket.accept()
        self.active_connections.append(
            {
                "ws": websocket,
                "agent_id": agent_id,
                "role": role,
                "channel": channel,
            }
        )
        logger.info("WebSocket connected (agent_id=%s, role=%s, channel=%s)", agent_id, role, channel)

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections = [
            conn for conn in self.active_connections if conn["ws"] is not websocket
        ]

    async def broadcast(self, event_type: str, payload: Dict[str, Any]) -> None:
        """Broadcast an event JSON envelope to all connected clients."""
        message = json.dumps({"event": event_type, "data": payload}, default=str)
        stale: List[WebSocket] = []
        for conn in list(self.active_connections):
            try:
                await conn["ws"].send_text(message)
            except Exception:
                stale.append(conn["ws"])
        for ws in stale:
            self.disconnect(ws)

    async def send_to_agent(self, agent_id: int, event_type: str, payload: Dict[str, Any]) -> None:
        """Send an event to connections belonging to a specific agent or admins."""
        message = json.dumps({"event": event_type, "data": payload}, default=str)
        stale: List[WebSocket] = []
        for conn in list(self.active_connections):
            if conn["agent_id"] == agent_id or conn["role"] == "admin":
                try:
                    await conn["ws"].send_text(message)
                except Exception:
                    stale.append(conn["ws"])
        for ws in stale:
            self.disconnect(ws)


ws_manager = ConnectionManager()
