"""FastAPI dependency providers pulling initialized services from app.state."""
from typing import Any

from fastapi import HTTPException, Request, WebSocket

from app.core.config import Settings
from app.managers.lobby_manager import LobbyManager
from app.managers.websocket_manager import WebSocketManager
from app.services.game.session_service import GameSessionService
from app.services.lobby.lobby_service import LobbyService
from app.services.pubsub import PubSubBroker


def get_app_settings(request: Request) -> Settings:
    """Return validated settings stored on app.state."""
    return request.app.state.settings


def get_session_service(request: Request) -> GameSessionService:
    """Return GameSessionService for HTTP routes."""
    service = getattr(request.app.state, "session_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Service not initialized")
    return service


def get_ws_session_service(websocket: WebSocket) -> GameSessionService | None:
    """Return GameSessionService for WebSocket routes."""
    return getattr(websocket.app.state, "session_service", None)


def get_ws_manager(websocket: WebSocket) -> WebSocketManager | None:
    """Return WebSocketManager for WebSocket routes."""
    return getattr(websocket.app.state, "websocket_manager", None)


def get_ws_game_service(websocket: WebSocket) -> Any | None:
    """Return GameService for WebSocket routes (omitted in public showcase)."""
    return getattr(websocket.app.state, "game_service", None)


def get_ws_lobby_service(websocket: WebSocket) -> LobbyService | None:
    """Return LobbyService for WebSocket routes."""
    return getattr(websocket.app.state, "lobby_service", None)


def get_ws_lobby_manager(websocket: WebSocket) -> LobbyManager | None:
    """Return LobbyManager for WebSocket routes."""
    return getattr(websocket.app.state, "lobby_manager", None)


def get_ws_game_loop_manager(websocket: WebSocket) -> Any | None:
    """Return GameLoopManager for WebSocket routes (omitted in public showcase)."""
    return getattr(websocket.app.state, "game_loop_manager", None)


def get_ws_pubsub_broker(websocket: WebSocket) -> PubSubBroker | None:
    """Return PubSubBroker for WebSocket routes."""
    return getattr(websocket.app.state, "pubsub_broker", None)


def get_ws_redis(websocket: WebSocket):
    """Return Redis client for WebSocket routes."""
    return getattr(websocket.app.state, "redis_client", None)

