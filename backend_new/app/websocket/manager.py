"""WebSocket connection manager for real-time build logs."""
import json
import asyncio
from typing import Dict, List, Set, Optional
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from pydantic import BaseModel


# Create router for WebSocket endpoints
ws_router = APIRouter(prefix="/ws", tags=["WebSocket"])


class LogMessage(BaseModel):
    """Log message structure for WebSocket."""
    sequence: int
    timestamp: str
    level: str
    message: str
    is_sensitive: bool = False


class BuildStatusMessage(BaseModel):
    """Build status update message."""
    build_id: str
    status: str
    progress: Optional[int] = None
    message: Optional[str] = None


class ConnectionManager:
    """Manages WebSocket connections for build log streaming."""

    def __init__(self):
        self._router = ws_router
        # build_id -> set of WebSocket connections
        self.active_connections: Dict[str, Set[WebSocket]] = {}
        # websocket -> build_id (for cleanup)
        self.connection_build_map: Dict[WebSocket, str] = {}
        # build_id -> last sequence number sent (for reconnection)
        self.last_sequence: Dict[str, int] = {}

    @property
    def router(self):
        return self._router

    async def connect(self, websocket: WebSocket, build_id: str) -> None:
        """Accept a new WebSocket connection for a build."""
        await websocket.accept()

        if build_id not in self.active_connections:
            self.active_connections[build_id] = set()

        self.active_connections[build_id].add(websocket)
        self.connection_build_map[websocket] = build_id

        # Send missed logs if reconnecting
        last_seq = self.last_sequence.get(build_id, 0)
        if last_seq > 0:
            await self.send_missed_logs(websocket, build_id, last_seq)

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket connection."""
        build_id = self.connection_build_map.pop(websocket, None)
        if build_id and build_id in self.active_connections:
            self.active_connections[build_id].discard(websocket)
            if not self.active_connections[build_id]:
                del self.active_connections[build_id]

    async def send_log(self, build_id: str, log: LogMessage) -> None:
        """Send a log message to all connections for a build."""
        if build_id not in self.active_connections:
            return

        self.last_sequence[build_id] = log.sequence

        message = log.model_dump_json()
        dead_connections = set()

        for connection in self.active_connections[build_id]:
            try:
                await connection.send_text(message)
            except Exception:
                dead_connections.add(connection)

        # Clean up dead connections
        for conn in dead_connections:
            self.disconnect(conn)

    async def send_status(self, build_id: str, status: BuildStatusMessage) -> None:
        """Send a build status update."""
        if build_id not in self.active_connections:
            return

        message = {
            "type": "status",
            "data": status.model_dump(),
        }
        message_json = json.dumps(message)

        dead_connections = set()
        for connection in self.active_connections[build_id]:
            try:
                await connection.send_text(message_json)
            except Exception:
                dead_connections.add(connection)

        for conn in dead_connections:
            self.disconnect(conn)

    async def send_missed_logs(
        self,
        websocket: WebSocket,
        build_id: str,
        from_sequence: int,
    ) -> None:
        """Send missed logs for reconnection (placeholder - implement with DB)."""
        # This would fetch from database in a real implementation
        # For now, send a reconnection notification
        try:
            await websocket.send_text(json.dumps({
                "type": "reconnect",
                "data": {
                    "message": f"Reconnected. Resuming from sequence {from_sequence}",
                    "from_sequence": from_sequence,
                },
            }))
        except Exception:
            self.disconnect(websocket)

    async def broadcast(self, message: dict) -> None:
        """Broadcast a message to all connections."""
        message_json = json.dumps(message)
        for build_id, connections in self.active_connections.items():
            dead = set()
            for conn in connections:
                try:
                    await conn.send_text(message_json)
                except Exception:
                    dead.add(conn)
            for conn in dead:
                self.disconnect(conn)

    def get_connection_count(self, build_id: str) -> int:
        """Get number of active connections for a build."""
        return len(self.active_connections.get(build_id, set()))

    def get_total_connections(self) -> int:
        """Get total number of active connections."""
        return sum(len(conns) for conns in self.active_connections.values())


# Global instance
ws_manager = ConnectionManager()


@ws_router.websocket("/build/{build_id}")
async def websocket_endpoint(websocket: WebSocket, build_id: str, token: str = Query(...)):
    """WebSocket endpoint handler with authentication."""
    # TODO: Validate token here
    # For now, accept all connections
    await ws_manager.connect(websocket, build_id)

    try:
        while True:
            # Keep connection alive, handle incoming messages (ping/pong)
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                if msg.get("type") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)