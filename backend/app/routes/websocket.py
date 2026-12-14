"""WebSocket routes for lobby matchmaking and active game rooms."""
import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.core.dependencies import (
    get_ws_game_loop_manager,
    get_ws_game_service,
    get_ws_lobby_manager,
    get_ws_lobby_service,
    get_ws_manager,
    get_ws_pubsub_broker,
    get_ws_redis,
    get_ws_session_service,
)
from app.core.metrics import metrics
from app.core.rate_limit import allow_rate_limited_request, resolve_client_ip
from app.core.security import is_valid_identifier
from app.managers.lobby_manager import LobbyManager
from app.managers.websocket_manager import WebSocketManager, select_ws_subprotocol
from app.routes.handlers.game_handler import (
    handle_game_pubsub,
    handle_game_ws,
    process_game_connection,
)
from app.routes.handlers.lobby_handler import (
    handle_lobby_pubsub,
    handle_lobby_ws,
    ws_timeout_killer,
)
from app.services.game.session_service import GameSessionService, SessionAccessError
from app.services.lobby.lobby_service import LobbyService, MaxRoomsReachedError
from app.services.pubsub import PubSubBroker

router = APIRouter()
logger = logging.getLogger(__name__)


def _get_client_ip(websocket: WebSocket) -> str:
    return resolve_client_ip(websocket)


def _is_allowed_ws_origin(websocket: WebSocket, settings) -> bool:
    """Enforce WebSocket Origin against cors_origins in production when Origin header is sent."""
    if not settings or getattr(settings, "environment", "development") != "production":
        return True
    allowed = getattr(settings, "cors_origins", ["*"])
    if not allowed or "*" in allowed:
        return True
    headers = getattr(websocket, "headers", None)
    origin = headers.get("origin") if headers and hasattr(headers, "get") else None
    if not origin:
        return True
    normalized = origin.strip().rstrip("/").lower()
    allowed_set = {str(item).strip().rstrip("/").lower() for item in allowed if item}
    return normalized in allowed_set


def _extract_ws_token(websocket: WebSocket, query_token: str | None) -> str | None:
    auth = websocket.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    header_token = websocket.headers.get("x-session-token")
    if header_token:
        return header_token.strip()
    protocols_raw = websocket.headers.get("sec-websocket-protocol", "")
    if protocols_raw:
        for proto in protocols_raw.split(","):
            item = proto.strip()
            if item.startswith("jwt.") and len(item) > 4:
                return item[4:]
    settings = getattr(getattr(websocket, "app", None), "state", None)
    cfg = getattr(settings, "settings", None)
    if query_token and getattr(cfg, "environment", "development") != "production":
        return query_token
    return None


async def _allow_ws_connection(
    scope: str,
    websocket: WebSocket,
    window: int,
    max_connections: int,
    redis_client=None,
) -> bool:
    client_host = _get_client_ip(websocket)
    return await allow_rate_limited_request(
        f"ws:{scope}",
        client_host,
        window,
        max_connections,
        redis_client=redis_client,
    )


async def _reject_ws_before_session(websocket: WebSocket, code: int, reason: str) -> None:
    subprotocol = select_ws_subprotocol(websocket)
    try:
        if subprotocol:
            await websocket.accept(subprotocol=subprotocol)
        else:
            await websocket.accept()
        await websocket.close(code=code, reason=reason)
    except Exception:
        pass


@router.websocket("/ws/lobby")
async def lobby_websocket_endpoint(
    websocket: WebSocket,
    room_id: str | None = None,
    player_id: str | None = None,
    token: str | None = None,
    websocket_manager: WebSocketManager | None = Depends(get_ws_manager),
    lobby_service: LobbyService | None = Depends(get_ws_lobby_service),
    lobby_manager: LobbyManager | None = Depends(get_ws_lobby_manager),
    session_service: GameSessionService | None = Depends(get_ws_session_service),
    pubsub_broker: PubSubBroker | None = Depends(get_ws_pubsub_broker),
    redis_client=Depends(get_ws_redis),
):
    """Handle lobby matchmaking, room assignment, and countdown updates."""
    if not websocket_manager or not lobby_service or not lobby_manager or not session_service:
        await websocket.close(code=1011, reason="Service not initialized")
        return

    settings = getattr(websocket.app.state, "settings", None)
    if not _is_allowed_ws_origin(websocket, settings):
        metrics.inc_ws_rejection("forbidden_origin")
        await _reject_ws_before_session(websocket, code=4003, reason="Forbidden WebSocket origin")
        return

    if settings and not await _allow_ws_connection(
        "lobby",
        websocket,
        settings.lobby_rate_limit_window_seconds,
        settings.lobby_rate_limit_max_connections,
        redis_client=redis_client,
    ):
        metrics.inc_ws_rejection("lobby_rate_limit")
        await _reject_ws_before_session(websocket, code=4029, reason="Too many lobby connection attempts")
        return

    if room_id is not None and not is_valid_identifier(room_id):
        room_id = None
    if player_id is not None and not is_valid_identifier(player_id):
        player_id = None

    resolved_token = _extract_ws_token(websocket, token)
    if room_id and player_id:
        if not session_service.verify_token(resolved_token, room_id, player_id):
            logger.warning(
                "Rejected unverified lobby reconnect attempt; issuing fresh identity",
                extra={"room_id": room_id, "player_id": player_id},
            )
            room_id = None
            player_id = None
    elif player_id and getattr(session_service.token_manager, "require_token", False):
        player_id = None

    try:
        room_id, player_id = await lobby_service.find_or_create_room(
            player_id=player_id,
            preferred_room_id=room_id,
        )
    except MaxRoomsReachedError:
        metrics.inc_ws_rejection("max_rooms_reached")
        await _reject_ws_before_session(websocket, code=1013, reason="Server room capacity reached")
        return

    await websocket_manager.connect_lobby(websocket, room_id, player_id)

    logger.info(
        "Lobby WS connected",
        extra={"room_id": room_id, "player_id": player_id},
    )

    issued_token = session_service.issue_token(room_id, player_id)
    await websocket_manager.send_message(
        websocket,
        {
            "type": "set_local_storage",
            "status": "waiting",
            "player_id": player_id,
            "room_id": room_id,
            "token": issued_token,
            "map_type": "polska_wojewodztwa",
        },
    )

    max_ws_bytes = settings.ws_max_message_bytes if settings else 65536
    max_ws_msgs_per_sec = settings.ws_max_messages_per_second if settings else 20

    tasks: list[asyncio.Task] = []
    pending: set[asyncio.Task] = set()
    try:
        pubsub_ready = asyncio.Event()
        ws_task = asyncio.create_task(
            handle_lobby_ws(
                websocket,
                max_message_bytes=max_ws_bytes,
                max_messages_per_second=max_ws_msgs_per_sec,
            )
        )
        pubsub_task = asyncio.create_task(
            handle_lobby_pubsub(
                room_id,
                websocket,
                redis_client,
                websocket_manager,
                pubsub_broker=pubsub_broker,
                ready_event=pubsub_ready,
            )
        )
        timeout_task = asyncio.create_task(ws_timeout_killer(websocket))
        tasks = [ws_task, pubsub_task, timeout_task]

        try:
            await asyncio.wait_for(pubsub_ready.wait(), timeout=5.0)
        except TimeoutError:
            logger.warning("Timed out waiting for lobby Pub/Sub subscribe in room %s", room_id)

        await lobby_manager.reset_bot_countdown(room_id)
        await lobby_manager.on_players_changed(room_id)

        players_ids = await lobby_service.get_all_players_ids(room_id)
        bot_countdown = lobby_manager.get_bot_countdown_data(room_id)

        current_players_payload = {
            "type": "update_players",
            "players": len(players_ids),
        }
        if bot_countdown:
            current_players_payload["start_time"] = bot_countdown["start_time"]
            current_players_payload["interval"] = bot_countdown["interval"]

        await websocket_manager.send_message(websocket, current_players_payload)

        if bot_countdown:
            await websocket_manager.send_message(
                websocket,
                {
                    "type": "bot_countdown",
                    "start_time": bot_countdown["start_time"],
                    "interval": bot_countdown["interval"],
                },
            )

        _, pending = await asyncio.wait(
            tasks,
            return_when=asyncio.FIRST_COMPLETED,
        )
    except WebSocketDisconnect:
        logger.info("Player %s disconnected from lobby room %s", player_id, room_id)
    except Exception:
        logger.exception("Error in lobby WebSocket for player %s in room %s", player_id, room_id)
    finally:
        to_cancel = pending if pending else set(tasks)
        for task in to_cancel:
            if not task.done():
                task.cancel()
        for task in to_cancel:
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass

        is_last = await websocket_manager.disconnect_lobby(room_id, player_id, websocket)
        if is_last and redis_client is not None:
            is_game_active = False
            try:
                is_game_active = bool(await redis_client.get(f"game:{room_id}"))
            except Exception as exc:
                logger.warning("Redis check failed during lobby cleanup for %s: %s", room_id, exc)
            if not is_game_active:
                await lobby_service.remove_user_from_room(room_id, player_id)
                await lobby_manager.on_players_changed(room_id)


@router.websocket("/ws/game/{room_id}/{player_id}")
async def game_websocket_endpoint(
    room_id: str,
    player_id: str,
    websocket: WebSocket,
    token: str | None = None,
    websocket_manager: WebSocketManager | None = Depends(get_ws_manager),
    game_service: Any | None = Depends(get_ws_game_service),
    game_loop_manager: Any | None = Depends(get_ws_game_loop_manager),
    session_service: GameSessionService | None = Depends(get_ws_session_service),
    pubsub_broker: PubSubBroker | None = Depends(get_ws_pubsub_broker),
    redis_client=Depends(get_ws_redis),
):
    """Handle active gameplay WebSocket connections, state sync, and round events."""
    if not websocket_manager or not game_service or not game_loop_manager or not session_service:
        await _reject_ws_before_session(websocket, code=1011, reason="Service not initialized")
        return

    if not is_valid_identifier(room_id) or not is_valid_identifier(player_id):
        metrics.inc_ws_rejection("invalid_identifier")
        await _reject_ws_before_session(websocket, code=4003, reason="Invalid room or player identifier")
        return

    settings = getattr(websocket.app.state, "settings", None)
    if not _is_allowed_ws_origin(websocket, settings):
        metrics.inc_ws_rejection("forbidden_origin")
        await _reject_ws_before_session(websocket, code=4003, reason="Forbidden WebSocket origin")
        return

    if settings and not await _allow_ws_connection(
        "game",
        websocket,
        settings.game_rate_limit_window_seconds,
        settings.game_rate_limit_max_connections,
        redis_client=redis_client,
    ):
        metrics.inc_ws_rejection("game_rate_limit")
        await _reject_ws_before_session(websocket, code=4029, reason="Too many game connection attempts")
        return

    resolved_token = _extract_ws_token(websocket, token)
    try:
        round_service = await session_service.authorize_and_prepare_game_ws(
            room_id=room_id,
            player_id=player_id,
            token=resolved_token,
        )
    except SessionAccessError as exc:
        metrics.inc_ws_rejection(exc.detail)
        logger.info("Rejected game WS for room %s player %s: %s", room_id, player_id, exc.detail)
        await _reject_ws_before_session(websocket, code=exc.ws_code, reason=exc.detail)
        return

    connected = await websocket_manager.connect_game(websocket, room_id, player_id)
    if not connected:
        return

    max_ws_bytes = settings.ws_max_message_bytes if settings else 65536
    max_ws_msgs_per_sec = settings.ws_max_messages_per_second if settings else 20
    ws_task: asyncio.Task | None = None
    pubsub_task: asyncio.Task | None = None
    try:
        pubsub_ready = asyncio.Event()
        ws_task = asyncio.create_task(
            handle_game_ws(
                room_id,
                player_id,
                websocket,
                game_service,
                redis_client,
                round_service,
                max_message_bytes=max_ws_bytes,
                max_messages_per_second=max_ws_msgs_per_sec,
            )
        )
        pubsub_task = asyncio.create_task(
            handle_game_pubsub(
                websocket_manager,
                websocket,
                redis_client,
                game_service,
                room_id,
                player_id,
                round_service,
                pubsub_broker=pubsub_broker,
                ready_event=pubsub_ready,
            )
        )

        try:
            await asyncio.wait_for(pubsub_ready.wait(), timeout=5.0)
        except TimeoutError:
            logger.warning("Timed out waiting for game Pub/Sub subscribe in room %s", room_id)

        await process_game_connection(
            room_id,
            player_id,
            websocket_manager,
            websocket,
            redis_client,
            game_service,
            round_service,
        )

        _, pending = await asyncio.wait(
            [ws_task, pubsub_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
    except (WebSocketDisconnect, Exception) as exc:
        logger.info("Player %s disconnected from room %s: %s", player_id, room_id, exc)
    finally:
        for task in (ws_task, pubsub_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass

        is_empty = await websocket_manager.disconnect_game(room_id, player_id, websocket)
        if is_empty:
            logger.info("Room %s has no active connections after disconnect of player %s.", room_id, player_id)
            current_phase = round_service.room_state.get("phase") if round_service else "in_game"
            is_finished = (
                (round_service and getattr(round_service, "is_finished", False))
                or current_phase in ("finished", "game_over")
            )
            if is_finished:
                logger.info("Room %s is already finished. Skipping pause.", room_id)
            else:
                await game_loop_manager.schedule_empty_room_handling(room_id)
        else:
            logger.info("Player %s left room %s, but active players remain. Game continues.", player_id, room_id)
