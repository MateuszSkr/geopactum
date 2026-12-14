"""Lobby matchmaking and room metadata service."""
import uuid
from datetime import UTC, datetime, timedelta

import redis.asyncio as redis

from app.db.mongodb import MongoDBClient


class MaxRoomsReachedError(Exception):
    """Raised when the server has reached the configured maximum number of active rooms."""


class LobbyService:
    def __init__(self, redis_client: redis.Redis, mongodb_client: MongoDBClient, max_active_rooms: int = 100):
        self.redis = redis_client
        self.mongodb_client = mongodb_client
        self.max_active_rooms = max_active_rooms

    async def find_or_create_room(self, player_id: str | None = None, preferred_room_id: str | None = None) -> tuple[str, str] | None:
        """Find available room or create new one, supporting reconnects."""
        if not player_id:
            player_id = str(uuid.uuid4())

        # 1. Handle player reconnect to the same room (only while room is still in waiting phase)
        if preferred_room_id:
            room = await self.get_room_metadata(preferred_room_id)
            is_waiting = bool(
                room and room.get("phase", "waiting") == "waiting"
            )
            if is_waiting:
                players_ids = await self.get_all_players_ids(preferred_room_id)
                if player_id in players_ids:
                    return preferred_room_id, player_id
                if room.get("players_number", 0) < room.get("max_players", 5):
                    updated = await self.add_user_to_room(
                        preferred_room_id, player_id, max_players=room.get("max_players", 5)
                    )
                    if updated is not None:
                        return preferred_room_id, player_id

        # 2. Scan available waiting rooms via single indexed metadata query
        candidates = await self.mongodb_client.find_waiting_room_candidates()
        if isinstance(candidates, list):
            for candidate in candidates:
                room_id = candidate.get("_id")
                max_p = candidate.get("max_players", 5)
                if not room_id:
                    continue
                updated = await self.add_user_to_room(room_id, player_id, max_players=max_p)
                if updated is None:
                    continue
                return room_id, player_id

        # 3. Create a new room (respecting the active room limit)
        count_fn = getattr(self.mongodb_client, "count_active_rooms", None)
        if callable(count_fn):
            active_rooms = await count_fn()
            if isinstance(active_rooms, int) and active_rooms >= self.max_active_rooms:
                raise MaxRoomsReachedError(
                    f"Active room limit ({self.max_active_rooms}) reached"
                )

        room_id = str(uuid.uuid4())
        room = {
            "_id": room_id,
            "players": [player_id],
            "players_number": 1,
            "max_players": 5,
            "phase": "waiting",
            "round": 0,
            "created_at": datetime.now(UTC),
            "expires_at": datetime.now(UTC) + timedelta(days=1),
        }
        await self._save_metadata_room(room)
        return room_id, player_id

    async def get_room_metadata(self, room_id: str) -> dict | None:
        room = await self.mongodb_client.get_rooms_metadata(room_id)
        if not room:
            return None
        return {
            "players_number": room.get("players_number", 0),
            "max_players": room.get("max_players", 5),
            "phase": room.get("phase", "waiting"),
        }

    async def delete_room(self, room_id: str) -> dict | None:
        return await self.mongodb_client.delete_rooms_metadata(room_id)

    async def _save_metadata_room(self, room: dict):
        """Save room to MongoDB."""
        await self.mongodb_client.save_rooms_metadata(room)

    async def remove_user_from_room(self, room_id: str, user_id: str):
        """Remove specific user from room."""
        await self.mongodb_client.remove_player_from_rooms_metadata(room_id, user_id)

    async def add_user_to_room(self, room_id: str, user_id: str, max_players: int = 5):
        """Add specific user to room."""
        return await self.mongodb_client.add_player_to_rooms_metadata(room_id, user_id, max_players=max_players)

    async def get_all_players_ids(self, room_id: str):
        return await self.mongodb_client.get_rooms_metadata_players(room_id)
