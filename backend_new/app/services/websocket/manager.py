"""WebSocket connection manager for real-time build logs."""
import asyncio
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import verify_token
from app.models import Build, BuildLog, ProjectMember, User


class ConnectionManager:
    """Manages WebSocket connections for real-time updates."""

    def __init__(self):
        # build_id -> set of WebSocket connections
        self.build_connections: Dict[str, Set[WebSocket]] = {}
        # user_id -> set of WebSocket connections (for notifications)
        self.user_connections: Dict[str, Set[WebSocket]] = {}
        # connection metadata
        self.connection_metadata: Dict[WebSocket, Dict] = {}

    async def connect(self, websocket: WebSocket, build_id: Optional[str] = None, user_id: Optional[str] = None):
        """Accept new WebSocket connection."""
        await websocket.accept()

        metadata = {
            "connected_at": datetime.now(timezone.utc),
            "build_id": build_id,
            "user_id": user_id,
        }
        self.connection_metadata[websocket] = metadata

        if build_id:
            if build_id not in self.build_connections:
                self.build_connections[build_id] = set()
            self.build_connections[build_id].add(websocket)

        if user_id:
            if user_id not in self.user_connections:
                self.user_connections[user_id] = set()
            self.user_connections[user_id].add(websocket)

    def disconnect(self, websocket: WebSocket):
        """Remove WebSocket connection."""
        metadata = self.connection_metadata.pop(websocket, {})
        build_id = metadata.get("build_id")
        user_id = metadata.get("user_id")

        if build_id and build_id in self.build_connections:
            self.build_connections[build_id].discard(websocket)
            if not self.build_connections[build_id]:
                del self.build_connections[build_id]

        if user_id and user_id in self.user_connections:
            self.user_connections[user_id].discard(websocket)
            if not self.user_connections[user_id]:
                del self.user_connections[user_id]

    async def send_personal_message(self, websocket: WebSocket, message: dict):
        """Send message to specific connection."""
        try:
            await websocket.send_json(message)
        except Exception:
            self.disconnect(websocket)

    async def broadcast_to_build(self, build_id: str, message: dict):
        """Broadcast message to all connections watching a build."""
        if build_id not in self.build_connections:
            return

        disconnected = set()
        for websocket in self.build_connections[build_id]:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.add(websocket)

        for ws in disconnected:
            self.disconnect(ws)

    async def broadcast_to_user(self, user_id: str, message: dict):
        """Broadcast message to all connections for a user."""
        if user_id not in self.user_connections:
            return

        disconnected = set()
        for websocket in self.user_connections[user_id]:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.add(websocket)

        for ws in disconnected:
            self.disconnect(ws)

    async def broadcast_to_all(self, message: dict):
        """Broadcast message to all connections."""
        all_connections = set()
        for connections in self.build_connections.values():
            all_connections.update(connections)
        for connections in self.user_connections.values():
            all_connections.update(connections)

        disconnected = set()
        for websocket in all_connections:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.add(websocket)

        for ws in disconnected:
            self.disconnect(ws)

    def get_build_viewers(self, build_id: str) -> int:
        """Get number of viewers for a build."""
        return len(self.build_connections.get(build_id, set()))

    def get_user_connections(self, user_id: str) -> int:
        """Get number of connections for a user."""
        return len(self.user_connections.get(user_id, set()))

    async def start(self):
        """Start background tasks."""
        # Start heartbeat task
        asyncio.create_task(self._heartbeat_task())

    async def stop(self):
        """Stop all connections."""
        for websocket in list(self.connection_metadata.keys()):
            try:
                await websocket.close()
            except Exception:
                pass
        self.build_connections.clear()
        self.user_connections.clear()
        self.connection_metadata.clear()

    async def _heartbeat_task(self):
        """Send periodic heartbeats to keep connections alive."""
        while True:
            await asyncio.sleep(30)
            await self.broadcast_to_all({
                "type": "heartbeat",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })


# WebSocket router
router = APIRouter()

# Global connection manager
_ws_manager = ConnectionManager()

# WebSocket router (exposed as router property on ws_manager for backward compat)
class _WSManagerWithRouter:
    def __init__(self, manager):
        self._manager = manager
        self._router = router

    def __getattr__(self, name):
        return getattr(self._manager, name)

    @property
    def router(self):
        return self._router


# Wrap ws_manager to expose router
ws_manager = _WSManagerWithRouter(_ws_manager)


@router.websocket("/builds/{build_id}/logs")
async def build_logs_websocket(
    websocket: WebSocket,
    build_id: UUID,
    token: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """WebSocket endpoint for real-time build logs."""
    # Authenticate via token
    user = None
    if token:
        try:
            payload = verify_token(token)
            user_id = payload.get("sub")
            if user_id:
                result = await db.execute(
                    select(User).where(User.id == UUID(user_id))
                )
                user = result.scalar_one_or_none()
        except Exception:
            pass

    # Verify build exists and user has access
    build = await db.get(Build, build_id)
    if not build:
        await websocket.close(code=4004, reason="Build not found")
        return

    if user:
        # Check project membership
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == build.project_id,
                ProjectMember.user_id == user.id,
            )
        )
        if not member.scalar_one_or_none():
            await websocket.close(code=4003, reason="Not a member of this project")
            return
    else:
        # Allow anonymous for public builds? For now, require auth
        await websocket.close(code=4001, reason="Authentication required")
        return

    # Connect
    await ws_manager.connect(websocket, str(build_id), str(user.id))

    try:
        # Send existing logs
        logs_result = await db.execute(
            select(BuildLog)
            .where(BuildLog.build_id == build_id)
            .order_by(BuildLog.timestamp)
            .limit(500)
        )
        logs = logs_result.scalars().all()

        await websocket.send_json({
            "type": "initial_logs",
            "build_id": str(build_id),
            "logs": [
                {
                    "id": str(log.id),
                    "stream": log.stream,
                    "content": log.content,
                    "timestamp": log.timestamp.isoformat(),
                    "sequence": log.sequence,
                }
                for log in logs
            ],
        })

        # Send build status
        await websocket.send_json({
            "type": "build_status",
            "build_id": str(build_id),
            "status": build.status.value,
            "progress": build.progress,
            "current_step": build.current_step,
        })

        # Keep connection alive, handle incoming messages
        while True:
            data = await websocket.receive_json()

            # Handle client messages (ping, subscribe, etc.)
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})
            elif data.get("type") == "subscribe":
                # Could subscribe to additional events
                pass

    except WebSocketDisconnect:
        pass
    except Exception as e:
        # Log error
        pass
    finally:
        ws_manager.disconnect(websocket)


@router.websocket("/notifications")
async def notifications_websocket(
    websocket: WebSocket,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """WebSocket endpoint for real-time notifications."""
    # Authenticate
    try:
        payload = verify_token(token)
        user_id = payload.get("sub")
        if not user_id:
            await websocket.close(code=4001, reason="Invalid token")
            return

        result = await db.execute(select(User).where(User.id == UUID(user_id)))
        user = result.scalar_one_or_none()
        if not user or not user.is_active:
            await websocket.close(code=4001, reason="User not found or inactive")
            return
    except Exception:
        await websocket.close(code=4001, reason="Authentication required")
        return

    # Connect
    await ws_manager.connect(websocket, user_id=str(user.id))

    try:
        await websocket.send_json({
            "type": "connected",
            "user_id": str(user.id),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        while True:
            data = await websocket.receive_json()
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})

    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(websocket)


@router.websocket("/dashboard")
async def dashboard_websocket(
    websocket: WebSocket,
    token: str = Query(...),
    project_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """WebSocket endpoint for real-time dashboard updates."""
    # Authenticate
    try:
        payload = verify_token(token)
        user_id = payload.get("sub")
        if not user_id:
            await websocket.close(code=4001, reason="Invalid token")
            return

        result = await db.execute(select(User).where(User.id == UUID(user_id)))
        user = result.scalar_one_or_none()
        if not user or not user.is_active:
            await websocket.close(code=4001, reason="User not found or inactive")
            return
    except Exception:
        await websocket.close(code=4001, reason="Authentication required")
        return

    # Verify project access if specified
    if project_id:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user.id,
            )
        )
        if not member.scalar_one_or_none():
            await websocket.close(code=4003, reason="Not a member of this project")
            return

    # Connect
    await ws_manager.connect(websocket, user_id=str(user.id))

    try:
        await websocket.send_json({
            "type": "connected",
            "user_id": str(user.id),
            "project_id": str(project_id) if project_id else None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        while True:
            data = await websocket.receive_json()
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})

    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(websocket)