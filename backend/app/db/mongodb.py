import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import UpdateOne

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class RoomNotFoundError(Exception):
    """Raised when a requested game room does not exist in MongoDB."""

    def __init__(self, room_id: str):
        self.room_id = room_id
        super().__init__(f"Room {room_id} not found")


class MongoDBClient:  # repository/client wrapper for MongoDB collections

    def __init__(self, db: AsyncIOMotorDatabase, round_history_ttl_days: int = 1):
        self.db = db
        self.round_history_ttl_days = max(1, int(round_history_ttl_days))

    async def find_waiting_room_candidates(self, limit: int = 20) -> list[dict]:
        """Fetch waiting rooms with open slots in a single indexed query."""
        cursor = self.db.rooms_metadata.find(
            {
                "phase": "waiting",
                "$expr": {"$lt": ["$players_number", "$max_players"]},
            },
            {"_id": 1, "players_number": 1, "max_players": 1},
        ).limit(limit)
        return [doc async for doc in cursor]

    async def get_rooms_metadata_players(self, room_id: str) -> list:
        """
        Get all player IDs from a rooms metadata
        """

        doc = await self.db.rooms_metadata.find_one({"_id": room_id}, {"players": 1, "_id": 0})
        return doc.get("players", []) if doc else []

    async def remove_player_from_rooms_metadata(self, room_id: str, player_id: str):
        doc = await self.db.rooms_metadata.find_one_and_update(
            {
                "_id": room_id,
                "players": player_id
            },
            {
                "$pull": {"players": player_id},
                "$inc": {"players_number": -1}
            },
            return_document=True,          # return document after update
            projection={"players": 0}      # do not return players list
        )

        return doc["players_number"] if doc else 0


    async def add_player_to_rooms_metadata(self, room_id: str, player_id: str, max_players: int = 5):
        """
        Atomically adds a player to the room only if players_number < max_players and phase is waiting.
        Returns the updated document or None if the room is full.
        """
        doc = await self.db.rooms_metadata.find_one_and_update(
            {
                "_id": room_id,
                "players_number": {"$lt": max_players},
                "phase": GameState.WAITING.value
            },
            {
                "$push": {"players": player_id},
                "$inc": {"players_number": 1}
            },
            return_document=True
        )
        return doc

    async def get_number_players_from_rooms_metadata(self, room_id: str) -> int:
        """
        Get number of players from rooms metadata
        """
        doc = await self.db.rooms_metadata.find_one({"_id": room_id}, {"players_number": 1, "_id": 0})
        if not doc:
            raise RoomNotFoundError(room_id)
        return doc.get("players_number", 0)

    async def get_rooms_metadata(self, room_id: str):
        """
        get all metadata from a given room
        """
        return await self.db.rooms_metadata.find_one({"_id": room_id})

    async def count_active_rooms(self) -> int:
        """Count currently active (non-finished) game and lobby rooms."""
        return await self.db.rooms_metadata.count_documents(
            {"phase": {"$nin": ["finished", "game_over"]}}
        )


    async def save_rooms_metadata(self, room_doc: dict):
        await self.db.rooms_metadata.insert_one(room_doc)


    async def delete_rooms_metadata(self, room_id: str) -> dict | None:
        """
        Delete a room document from rooms metadata collection and return it
        """

        return await self.db.rooms_metadata.find_one_and_delete({"_id": room_id})

    async def get_single_user_data(self, room_id: str, player_id: str) -> dict[str, Any] | None:
        """
        Fetch frontend_id, user_color, and name for a single player.
        """
        player_data = await self.db.rooms_in_game_players_data.find_one(
            {"_id": f"{room_id}:{player_id}"},
            {"frontend_id": 1, "user_color" : 1, "name" : 1, "_id": 0}
        )

        if not player_data:
            return None

        return {
            "frontend_id": player_data["frontend_id"],
            "user_color": player_data["user_color"],
            "name": player_data["name"],
        }

    async def create_rooms_in_game_players_data_default(self, players_data):
        await self.db.rooms_in_game_players_data.insert_many(players_data)

    async def create_rooms_in_game_regions_data_default(self, regions_data):
        await self.db.rooms_in_game_regions_data.insert_many(regions_data)

    async def update_rooms_metadata_default(self, room_id: str):
        await self.db.rooms_metadata.update_one(
            {"_id": room_id},
            {
                "$set": {
                    "expires_at": datetime.now(UTC) + timedelta(hours=1),
                    "phase": "region_selection"
                }
            }
        )

    _REGION_PROJECTION: ClassVar[dict[str, int]] = {
        "name": 1,
        "region_id": 1,
        "owner_id": 1,
        "owner_frontend_id": 1,
        "army_data": 1,
        "gdp": 1,
        "best_neighbor_id": 1,
        "population_data": 1,
        "economy_data": 1,
        "adjacent_territories": 1,
        "is_capital": 1,
        "active_effects": 1,
        "_id": 0,
    }

    _PLAYER_PROJECTION: ClassVar[dict[str, int]] = {
        "player_id": 1,
        "frontend_id": 1,
        "user_color": 1,
        "name": 1,
        "capital_id": 1,
        "population_data": 1,
        "development_tree": 1,
        "spy_data": 1,
        "unlocked_features": 1,
        "diplomacy_data": 1,
        "total_score": 1,
        "army_data": 1,
        "economy_data": 1,
        "products_data": 1,
        "player_regions": 1,
        "private_players_data_access": 1,
        "private_regions_data_access": 1,
        "active_effects": 1,
        "_id": 0,
    }

    async def _fetch_room_docs(self, collection, room_id: str, projection: dict) -> list[dict]:
        """Query room documents via the `room_id` index, falling back to `_id` prefix for legacy rows."""
        docs = [doc async for doc in collection.find({"room_id": room_id}, projection)]
        if docs:
            return docs
        return [
            doc
            async for doc in collection.find(
                {"_id": {"$regex": f"^{re.escape(room_id)}:"}},
                projection,
            )
        ]

    async def get_round_processor_regions_data(self, room_id: str):
        docs = await self._fetch_room_docs(self.db.rooms_in_game_regions_data, room_id, self._REGION_PROJECTION)
        return {
            doc["region_id"]: {
                **doc,
                "adjacent_territories": set(doc.get("adjacent_territories", [])),
            }
            for doc in docs
        }

    async def get_round_processor_players_data(self, room_id: str):
        docs = await self._fetch_room_docs(self.db.rooms_in_game_players_data, room_id, self._PLAYER_PROJECTION)
        players_by_id = {}
        player_id_to_frontend_id = {}
        for doc in docs:
            f_id = doc["frontend_id"]
            p_id = doc["player_id"]
            players_by_id[f_id] = doc
            player_id_to_frontend_id[p_id] = f_id
        return players_by_id, player_id_to_frontend_id



    async def cleanup_game_data(self, room_id: str, delete_history: bool = True, delete_metadata: bool = True):
        """
        Remove data associated with a game room from MongoDB.
        If delete_history is False, keeps rooms_round_history for post-game summary.
        If delete_metadata is False, marks rooms_metadata as phase="finished" instead of deleting.
        """
        tasks = [
            self.db.rooms_in_game_regions_data.delete_many({"room_id": room_id}),
            self.db.rooms_in_game_players_data.delete_many({"room_id": room_id}),
        ]
        if delete_metadata:
            tasks.append(self.db.rooms_metadata.delete_one({"_id": room_id}))
        else:
            tasks.append(self.db.rooms_metadata.update_one(
                {"_id": room_id},
                {
                    "$set": {
                        "phase": "finished",
                        "is_paused": False,
                        "expires_at": datetime.now(UTC) + timedelta(days=self.round_history_ttl_days),
                    }
                },
            ))
        if delete_history:
            tasks.append(self.db.rooms_round_history.delete_many({"room_id": room_id}))
        await asyncio.gather(*tasks)

    async def update_room_round(
        self,
        room_id: str,
        current_round: int,
        player_capital_lost: dict | None = None,
    ):
        """
        Update the current round and phase for a room in rooms_metadata.
        """
        room = await self.get_rooms_metadata(room_id)
        if room and room.get("phase") in ("finished", "game_over"):
            return
        update_fields: dict[str, Any] = {"round": current_round, "phase": "in_game"}
        if player_capital_lost is not None:
            update_fields["player_capital_lost"] = self._make_bson_safe(player_capital_lost)
        await self.db.rooms_metadata.update_one(
            {"_id": room_id},
            {"$set": update_fields}
        )

    async def update_room_phase(self, room_id: str, phase: str):
        """
        Update the phase for a room in rooms_metadata.
        """
        await self.db.rooms_metadata.update_one(
            {"_id": room_id},
            {"$set": {"phase": phase}}
        )

    async def pause_room(
        self,
        room_id: str,
        current_round: int,
        player_capital_lost: dict | None = None,
        phase: str = "in_game",
    ):
        """
        Mark room as paused and record the round and phase it was stopped on.
        """
        room = await self.get_rooms_metadata(room_id)
        if room and room.get("phase") in ("finished", "game_over"):
            return
        target_phase = phase if phase in ("region_selection", "in_game") else "in_game"
        resolved_round = max(0, current_round) if target_phase == "region_selection" else max(1, current_round)
        update_fields: dict[str, Any] = {
            "is_paused": True,
            "round": resolved_round,
            "phase": target_phase,
        }
        if player_capital_lost is not None:
            update_fields["player_capital_lost"] = self._make_bson_safe(player_capital_lost)
        await self.db.rooms_metadata.update_one(
            {"_id": room_id},
            {"$set": update_fields},
        )

    async def resume_room(
        self,
        room_id: str,
        extension_minutes: int = 30,
        max_lifetime_hours: int = 4,
    ) -> datetime | None:
        """
        Resume a paused room: extend expires_at by +extension_minutes (capped at now + max_lifetime_hours)
        and clear is_paused flag.
        """
        room = await self.get_rooms_metadata(room_id)
        if not room:
            return None

        if room and room.get("phase") in ("finished", "game_over"):
            return None

        current_expires_at = room.get("expires_at")
        now = datetime.now(UTC)
        if current_expires_at:
            if current_expires_at.tzinfo is None:
                current_expires_at = current_expires_at.replace(tzinfo=UTC)
            base_time = max(current_expires_at, now)
        else:
            base_time = now

        max_expires_at = now + timedelta(hours=max(1, max_lifetime_hours))
        new_expires_at = min(base_time + timedelta(minutes=extension_minutes), max_expires_at)

        await self.db.rooms_metadata.update_one(
            {"_id": room_id},
            {
                "$set": {
                    "is_paused": False,
                    "expires_at": new_expires_at
                }
            }
        )
        return new_expires_at

    async def cleanup_expired_rooms(self, batch_size: int = 100, max_concurrency: int = 5) -> list[str]:
        """
        Fetch up to `batch_size` expired rooms and clean them up concurrently with bounded concurrency.
        """
        now = datetime.now(UTC)
        expired_rooms = []
        cursor = (
            self.db.rooms_metadata.find({"expires_at": {"$lte": now}}, {"_id": 1, "expires_at": 1})
            .limit(max(1, int(batch_size)))
        )
        async for doc in cursor:
            room_id = doc["_id"]
            expires_at = doc.get("expires_at")
            if expires_at:
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=UTC)
                if expires_at <= now:
                    expired_rooms.append(room_id)

        if not expired_rooms:
            return []

        sem = asyncio.Semaphore(max(1, int(max_concurrency)))

        async def _clean_one(rid: str) -> str | None:
            async with sem:
                try:
                    await self.cleanup_game_data(rid)
                    return rid
                except Exception:
                    logger.exception("Failed to cleanup expired room %s", rid)
                    return None

        results = await asyncio.gather(*(_clean_one(rid) for rid in expired_rooms))
        return [rid for rid in results if rid is not None]

    async def verify_room_and_player(self, room_id: str, player_id: str) -> dict:
        """
        Verify if a room exists, player belongs to it, and session is not expired.
        """
        room = await self.get_rooms_metadata(room_id)
        if not room:
            return {"valid": False, "reason": "room_not_found"}

        players = room.get("players", [])
        if player_id not in players:
            return {"valid": False, "reason": "player_not_in_room"}

        phase = room.get("phase", "in_game")
        if phase in ("finished", "game_over"):
            return {"valid": False, "reason": "game_finished", "phase": phase}

        if phase == "waiting":
            return {"valid": False, "reason": "in_lobby", "phase": phase}

        expires_at = room.get("expires_at")
        now = datetime.now(UTC)
        if expires_at:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at <= now:
                return {"valid": False, "reason": "session_expired"}

        return {
            "valid": True,
            "room_id": room_id,
            "player_id": player_id,
            "phase": phase,
            "is_paused": room.get("is_paused", False),
            "round": room.get("round", 1)
        }

    async def bulk_update_round_data(self, room_id: str, region_updates: list[tuple[str, dict]], player_updates: list[tuple[str, dict]]):
        """
        Perform bulk updates for regions and players data using bulk_write.
        region_updates: list of (region_id, update_dict)
        player_updates: list of (player_id, update_dict)
        """
        region_ops = []
        for region_id, update_data in region_updates:
            region_ops.append(UpdateOne(
                {"_id": f"{room_id}:{region_id}"},
                {"$set": update_data}
            ))

        player_ops = []
        for player_id, update_data in player_updates:
            player_ops.append(UpdateOne(
                {"_id": f"{room_id}:{player_id}"},
                {"$set": update_data}
            ))

        if region_ops:
            await self.db.rooms_in_game_regions_data.bulk_write(region_ops)
        
        if player_ops:
            await self.db.rooms_in_game_players_data.bulk_write(player_ops)

    @staticmethod
    def _make_bson_safe(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {str(k): MongoDBClient._make_bson_safe(v) for k, v in obj.items()}
        elif isinstance(obj, (list, tuple, set)):
            return [MongoDBClient._make_bson_safe(item) for item in obj]
        return obj

    async def save_round_history(
        self,
        room_id: str,
        round_num: int,
        regions_data: dict,
        players_data: dict,
        ttl_days: int | None = None,
    ):
        """
        Save the round state to the rooms_round_history collection.
        Sanitizes data by stripping immutable map definitions (e.g., adjacent_territories sets)
        and creating a compact turn snapshot.
        """
        sanitized_regions = {}
        for reg_id, reg in regions_data.items():
            sanitized_regions[str(reg_id)] = {
                "region_id": str(reg.get("region_id", reg_id)),
                "name": reg.get("name"),
                "owner_frontend_id": reg.get("owner_frontend_id"),
                "is_capital": reg.get("is_capital", False),
                "population_data": self._make_bson_safe(reg.get("population_data", {})),
                "economy_data": self._make_bson_safe(reg.get("economy_data", {})),
                "army_data": self._make_bson_safe(reg.get("army_data", {})),
                "active_effects": self._make_bson_safe(reg.get("active_effects", []))
            }

        sanitized_players = {}
        for p_id, p in players_data.items():
            f_id = str(p.get("frontend_id", p_id))
            sanitized_players[f_id] = {
                "player_id": p.get("player_id"),
                "frontend_id": f_id,
                "name": p.get("name"),
                "user_color": p.get("user_color"),
                "capital_id": p.get("capital_id"),
                "total_score": p.get("total_score"),
                "player_regions": list(p.get("player_regions", [])),
                "population_data": self._make_bson_safe(p.get("population_data", {})),
                "economy_data": self._make_bson_safe(p.get("economy_data", {})),
                "army_data": self._make_bson_safe(p.get("army_data", {})),
                "development_tree": self._make_bson_safe(p.get("development_tree", {})),
                "products_data": self._make_bson_safe(p.get("products_data", {})),
                "diplomacy_data": self._make_bson_safe(p.get("diplomacy_data", {})),
                "spy_data": self._make_bson_safe(p.get("spy_data", {})),
                "private_players_data_access": self._make_bson_safe(p.get("private_players_data_access", {})),
                "private_regions_data_access": self._make_bson_safe(p.get("private_regions_data_access", {})),
                "active_effects": self._make_bson_safe(p.get("active_effects", []))
            }

        effective_ttl_days = max(1, int(ttl_days)) if ttl_days is not None else self.round_history_ttl_days
        now = datetime.now(UTC)
        doc = {
            "_id": f"{room_id}:{round_num}",
            "room_id": room_id,
            "round": round_num,
            "regions": sanitized_regions,
            "players": sanitized_players,
            "timestamp": now,
            "expires_at": now + timedelta(days=effective_ttl_days),
        }

        await self.db.rooms_round_history.replace_one(
            {"_id": doc["_id"]},
            doc,
            upsert=True
        )

    async def get_round_history(self, room_id: str, round_num: int) -> dict | None:
        """
        Fetch a single round's data from the rooms_round_history collection.
        """
        return await self.db.rooms_round_history.find_one(
            {"_id": f"{room_id}:{round_num}"},
            {"_id": 0}
        )

    async def get_all_rounds_history(self, room_id: str) -> list[dict]:
        """
        Fetches all rounds of a given game sorted in ascending order.
        """
        cursor = self.db.rooms_round_history.find(
            {"room_id": room_id},
            {"_id": 0}
        ).sort("round", 1)
        return [doc async for doc in cursor]

    async def get_game_history_formatted(self, room_id: str) -> dict:
        """
        Returns full history formatted with rounds array:
        {"gameId": room_id, "rounds": [...]}
        """
        rounds = await self.get_all_rounds_history(room_id)
        return {
            "gameId": room_id,
            "rounds": rounds
        }

collections_name = [
    "rooms_metadata",
    "rooms_in_game_regions_data",
    "rooms_in_game_players_data",
    "rooms_round_history",
]

async def create_mongodb_client(
    settings: Settings | None = None,
) -> tuple[AsyncIOMotorClient, AsyncIOMotorDatabase]:
    """Create Motor client with explicit pool/timeout bounds and return (client, db)."""
    cfg = settings or get_settings()
    client = AsyncIOMotorClient(
        cfg.mongodb_url,
        serverSelectionTimeoutMS=cfg.mongodb_server_selection_timeout_ms,
        connectTimeoutMS=cfg.mongodb_connect_timeout_ms,
        socketTimeoutMS=cfg.mongodb_socket_timeout_ms,
        maxPoolSize=cfg.mongodb_max_pool_size,
        minPoolSize=cfg.mongodb_min_pool_size,
        retryWrites=True,
    )
    db = client[cfg.mongodb_db]
    return client, db


_COLLECTION_SCHEMAS = {
    "rooms_metadata": {
        "bsonType": "object",
        "required": ["_id", "phase", "players", "players_number", "max_players"],
        "properties": {
            "_id": {"bsonType": "string"},
            "phase": {"bsonType": "string"},
            "players": {"bsonType": "array"},
            "players_number": {"bsonType": "int", "minimum": 0},
            "max_players": {"bsonType": "int", "minimum": 1},
        },
    },
    "rooms_in_game_players_data": {
        "bsonType": "object",
        "required": ["_id", "player_id", "frontend_id"],
        "properties": {
            "_id": {"bsonType": "string"},
            "player_id": {"bsonType": "string"},
            "frontend_id": {"bsonType": "string"},
        },
    },
    "rooms_in_game_regions_data": {
        "bsonType": "object",
        "required": ["_id", "region_id", "name"],
        "properties": {
            "_id": {"bsonType": "string"},
            "region_id": {"bsonType": "string"},
            "name": {"bsonType": "string"},
        },
    },
    "rooms_round_history": {
        "bsonType": "object",
        "required": ["_id", "room_id", "round", "regions", "players"],
        "properties": {
            "_id": {"bsonType": "string"},
            "room_id": {"bsonType": "string"},
            "round": {"bsonType": "int", "minimum": 1},
        },
    },
}


async def init_default_data(db: AsyncIOMotorDatabase):
    existing = await db.list_collection_names()
    for name in collections_name:
        if name not in existing:
            await db.create_collection(name)
    for col_name, schema in _COLLECTION_SCHEMAS.items():
        cmd_fn = getattr(db, "command", None)
        if callable(cmd_fn):
            try:
                res = cmd_fn(
                    {
                        "collMod": col_name,
                        "validator": {"$jsonSchema": schema},
                        "validationLevel": "moderate",
                        "validationAction": "warn",
                    }
                )
                if asyncio.iscoroutine(res):
                    await res
            except Exception as exc:
                logger.warning("Failed to apply schema validator for %s: %s", col_name, exc)
    index_info_fn = getattr(db.rooms_metadata, "index_information", None)
    if callable(index_info_fn):
        try:
            existing_indexes = await index_info_fn()
            if isinstance(existing_indexes, dict):
                exp_idx = existing_indexes.get("expires_at_1")
                if isinstance(exp_idx, dict) and "expireAfterSeconds" in exp_idx:
                    await db.rooms_metadata.drop_index("expires_at_1")
        except Exception as exc:
            logger.warning("Failed checking legacy expires_at index on rooms_metadata: %s", exc)
    await db.rooms_metadata.create_index("expires_at")
    await db.rooms_metadata.create_index([("phase", 1), ("players_number", 1)])
    await db.rooms_in_game_regions_data.create_index("room_id")
    await db.rooms_in_game_players_data.create_index("room_id")
    await db.rooms_round_history.create_index([("room_id", 1), ("round", 1)])
    await db.rooms_round_history.create_index("room_id")
    await db.rooms_round_history.create_index("expires_at", expireAfterSeconds=0)


