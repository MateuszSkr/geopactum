"""WebSocket handlers for active game rooms and resilient Pub/Sub forwarding."""
import asyncio
import json
import logging
from typing import Any

import redis.asyncio as redis
from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.routes.handlers.ws_common import iter_ws_json_messages
from app.services.pubsub import PubSubBroker

logger = logging.getLogger(__name__)


async def process_game_connection(
    room_id: str,
    player_id: str,
    websocket_manager,
    websocket: WebSocket,
    redis_client: redis.Redis,
    game_service: Any,
    round_service: Any,
):
    """Send initial game state and player identification data upon connection."""
    round_service_data = await round_service.get_room_state_connected_data()
    user_data = await game_service.get_single_user_data(room_id, player_id)
    if not user_data:
        await websocket.close(code=4004, reason="Player data not found")
        return
    connected_data = await round_service.get_connection_data(player_id, user_data["frontend_id"])
    await websocket.send_json({
        "type": "connected",
        "data": connected_data,
        "set_identify_data": user_data,
        "room_state": round_service_data,
    })


async def handle_game_ws(
    room_id: str,
    player_id: str,
    websocket: WebSocket,
    game_service: Any,
    redis_client: redis.Redis,
    round_service: Any,
    max_message_bytes: int = 65536,
    max_messages_per_second: int = 20,
    heartbeat_interval_seconds: float = 30.0,
    max_missed_heartbeats: int = 2,
):
    """Validate and dispatch incoming WebSocket messages from the game client with heartbeat liveness."""
    try:
        async for raw_json in iter_ws_json_messages(
            websocket,
            max_message_bytes=max_message_bytes,
            max_messages_per_second=max_messages_per_second,
            heartbeat_interval_seconds=heartbeat_interval_seconds,
            max_missed_heartbeats=max_missed_heartbeats,
            context_label=f"game WS player {player_id} room {room_id}",
            log_extra={"room_id": room_id, "player_id": player_id},
            log_malformed=True,
        ):
            if not isinstance(raw_json, dict) or not isinstance(raw_json.get("type"), str):
                logger.warning(
                    "Ignored malformed WS message from player %s in room %s",
                    player_id,
                    room_id,
                    extra={"room_id": room_id, "player_id": player_id},
                )
                continue

            msg_type = raw_json["type"]
            data = raw_json.get("data") or {}
            if msg_type == "update_region_selection":
                if round_service.room_state.get("phase") != "region_selection":
                    continue
                region_id_raw = str(data.get("region_id", "")).strip() if isinstance(data, dict) else ""
                if not region_id_raw:
                    continue
                frontend_id, region_id = await round_service.add_region_owner(player_id, region_id_raw)
                if frontend_id and region_id:
                    await round_service.publish_region_selection(frontend_id, region_id)
            elif msg_type == "end_round" and round_service.is_accepting_moves():
                # Full EndRoundPayload validation schemas are omitted in this public showcase.
                if isinstance(data, dict) and player_id in data and not round_service.is_player_eliminated(player_id):
                    await round_service.add_move({player_id: data[player_id]})
                    try:
                        await websocket.send_text(
                            json.dumps(
                                {
                                    "type": "round_moves_ack",
                                    "round": round_service.room_state.get("current_round"),
                                }
                            )
                        )
                    except Exception:
                        pass
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception(
            "Unexpected error in handle_game_ws for player %s in room %s",
            player_id,
            room_id,
        )


async def handle_game_pubsub(
    websocket_manager,
    websocket: WebSocket,
    redis_client: redis.Redis,
    game_service: Any,
    room_id: str,
    player_id: str,
    round_service: Any,
    pubsub_broker: PubSubBroker | None = None,
    ready_event: asyncio.Event | None = None,
):
    """Listen for Redis PubSub/Stream game updates with retry/dedup and forward to client."""
    broker = pubsub_broker or PubSubBroker(redis_client)
    channel = f"game:updates:{room_id}"

    async def on_message(data_dict: dict) -> bool:
        if websocket.application_state != WebSocketState.CONNECTED:
            return False

        msg_type = data_dict.get("type")
        try:
            if msg_type == "update_region_selection":
                await websocket_manager.send_message(websocket, data_dict)
            elif msg_type == "start_round":
                data = await round_service.get_start_round_updated_data(player_id)
                if data:
                    await websocket_manager.send_message(websocket, data)
            elif msg_type in ("end_round", "game_over"):
                await websocket_manager.send_message(websocket, data_dict)
            elif msg_type == "end_region_selection":
                data = await round_service.get_public_updated_data()
                enriched = dict(data_dict)
                enriched["players"] = data["players"]
                enriched["regions"] = data["regions"]
                await websocket_manager.send_message(websocket, enriched)
        except (WebSocketDisconnect, RuntimeError):
            return False
        return True

    await broker.subscribe_loop(
        channel=channel,
        on_message=on_message,
        ready_event=ready_event,
        should_continue=lambda: websocket.application_state == WebSocketState.CONNECTED,
    )
