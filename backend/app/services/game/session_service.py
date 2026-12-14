"""Application service mediating session checks, history access, and WS admission."""
from datetime import UTC, datetime
from typing import Any

from app.core.security import SessionTokenManager
from app.db.mongodb import MongoDBClient


class SessionAccessError(Exception):
    """Domain error mapping to HTTP/WebSocket rejection reasons."""

    def __init__(self, status_code: int, ws_code: int, detail: str):
        self.status_code = status_code
        self.ws_code = ws_code
        self.detail = detail
        super().__init__(detail)


class GameSessionService:
    """Handles session verification, token validation, and post-game history access."""

    def __init__(
        self,
        mongodb_client: MongoDBClient,
        redis_client: Any,
        game_loop_manager: Any | None,
        token_manager: SessionTokenManager,
    ):
        self.mongodb_client = mongodb_client
        self.redis_client = redis_client
        self.game_loop_manager = game_loop_manager
        self.token_manager = token_manager

    def issue_token(self, room_id: str, player_id: str) -> str:
        """Issue a signed session token for a player in a room."""
        return self.token_manager.issue_token(room_id, player_id)

    def verify_token(self, token: str | None, room_id: str, player_id: str) -> bool:
        """Verify player session token."""
        return self.token_manager.verify_token(token, room_id, player_id)

    def verify_room_token(self, token: str | None, room_id: str) -> bool:
        """Verify room-level session token for post-game endpoints."""
        return self.token_manager.verify_room_token(token, room_id)

    async def check_session(self, room_id: str, player_id: str, token: str | None = None) -> dict:
        """Verify whether a room exists, player belongs to it, and token (if enforced) is valid."""
        if not self.verify_token(token, room_id, player_id):
            return {"valid": False, "reason": "invalid_token"}
        return await self.mongodb_client.verify_room_and_player(room_id, player_id)

    async def _ensure_finished_room(self, room_id: str) -> dict:
        room_metadata = await self.mongodb_client.get_rooms_metadata(room_id)
        if not room_metadata:
            raise SessionAccessError(404, 4004, f"Game room '{room_id}' not found")
        phase = room_metadata.get("phase")
        if phase not in ("finished", "game_over"):
            raise SessionAccessError(
                403,
                4002,
                "Game is still in progress. Declassified intelligence and summaries are available after completion.",
            )
        return room_metadata

    async def get_game_history(self, room_id: str) -> dict:
        """Return full round history for a completed game."""
        await self._ensure_finished_room(room_id)
        return await self.mongodb_client.get_game_history_formatted(room_id)

    async def get_round_history(self, room_id: str, round_num: int) -> dict:
        """Return snapshot of a specific round for a completed game."""
        await self._ensure_finished_room(room_id)
        round_data = await self.mongodb_client.get_round_history(room_id, round_num)
        if not round_data:
            raise SessionAccessError(404, 4004, f"Round {round_num} history not found")
        return round_data

    async def authorize_and_prepare_game_ws(
        self, room_id: str, player_id: str, token: str | None = None
    ):
        """Validate game WebSocket connection and resume paused game loop if needed."""
        if not self.verify_token(token, room_id, player_id):
            raise SessionAccessError(401, 4003, "Invalid or missing session token")

        room_metadata = await self.mongodb_client.get_rooms_metadata(room_id)
        if not room_metadata:
            raise SessionAccessError(404, 4004, "Game room does not exist")

        if player_id not in room_metadata.get("players", []):
            raise SessionAccessError(403, 4003, "Player does not belong to this game")

        phase = room_metadata.get("phase")
        if phase in ("finished", "game_over"):
            raise SessionAccessError(409, 4009, "Game has ended")

        is_game_running = bool(
            (self.game_loop_manager and room_id in self.game_loop_manager.services)
            or (self.redis_client and await self.redis_client.get(f"game:{room_id}"))
        )
        if phase == "waiting" and not is_game_running:
            raise SessionAccessError(409, 4002, "Game has not started yet")

        expires_at = room_metadata.get("expires_at")
        now = datetime.now(UTC)
        if expires_at:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at <= now:
                raise SessionAccessError(410, 4010, "Game session expired")

        if self.game_loop_manager:
            self.game_loop_manager.cancel_empty_room_handling(room_id)

        round_service = self.game_loop_manager.services.get(room_id)
        if round_service is None or (
            room_id in self.game_loop_manager.tasks and self.game_loop_manager.tasks[room_id].done()
        ):
            await self.mongodb_client.resume_room(room_id, extension_minutes=30)
            start_round = max(1, int(room_metadata.get("round", 1) or 1))
            saved_capital_lost = room_metadata.get("player_capital_lost") or {}
            if phase == "region_selection":
                round_service = await self.game_loop_manager.resume_game(
                    room_id,
                    start_round=1,
                    player_capital_lost=saved_capital_lost,
                    phase="region_selection",
                )
            else:
                round_service = await self.game_loop_manager.resume_game(
                    room_id,
                    start_round=start_round,
                    player_capital_lost=saved_capital_lost,
                )

        return round_service

