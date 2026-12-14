"""Tests covering configuration validation, session security, Pub/Sub resilience, DB fixes, and routes."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings
from app.core.dependencies import get_session_service
from app.core.security import SessionTokenManager
from app.db.mongodb import MongoDBClient, RoomNotFoundError, init_default_data
from app.main import app, health, readiness
from app.routes.game import CheckSessionRequest, check_game_session, get_game_history
from app.services.game.session_service import GameSessionService
from app.services.pubsub import PubSubBroker


class TestArchitectureImprovements(unittest.IsolatedAsyncioTestCase):
    def test_settings_validation(self):
        cfg = Settings(
            cors_origins=" http://localhost:3000 , https://example.com ",
            log_level="debug",
        )
        self.assertEqual(cfg.cors_origins, ["http://localhost:3000", "https://example.com"])
        self.assertEqual(cfg.log_level, "DEBUG")

        with self.assertRaises(ValidationError):
            Settings(mongodb_url="http://invalid-scheme")

        with self.assertRaises(ValidationError):
            Settings(redis_url="http://invalid-scheme")

        with self.assertRaises(ValidationError):
            Settings(log_level="TRACE")

    def test_session_token_manager(self):
        mgr = SessionTokenManager(secret_key="super-secret-test-key", ttl_seconds=3600, require_token=True)
        token = mgr.issue_token("room_1", "player_1")

        self.assertTrue(mgr.verify_token(token, "room_1", "player_1"))
        self.assertFalse(mgr.verify_token(token, "room_2", "player_1"))
        self.assertFalse(mgr.verify_token(token, "room_1", "player_2"))
        self.assertFalse(mgr.verify_token(None, "room_1", "player_1"))
        self.assertFalse(mgr.verify_token("invalid.jwt.token", "room_1", "player_1"))

        dev_mgr = SessionTokenManager(secret_key="super-secret-test-key", require_token=False)
        self.assertTrue(dev_mgr.verify_token(None, "room_1", "player_1"))

    async def test_pubsub_broker_retry_and_dedup(self):
        delivered = []
        attempts = 0
        ready = asyncio.Event()

        class FakePubSub:
            def __init__(self, fail_once: bool):
                self.fail_once = fail_once

            async def subscribe(self, channel):
                return None

            async def unsubscribe(self, channel):
                return None

            async def close(self):
                return None

            async def listen(self):
                if self.fail_once:
                    raise ConnectionError("Simulated Redis disconnect")
                yield {"type": "message", "data": b"not-json"}
                yield {"type": "message", "data": json.dumps({"event_id": "evt-1", "type": "start_round", "round": 1}).encode()}
                yield {"type": "message", "data": json.dumps({"event_id": "evt-1", "type": "start_round", "round": 1}).encode()}
                yield {"type": "message", "data": json.dumps({"event_id": "evt-2", "type": "end_round"}).encode()}

        def fake_pubsub():
            nonlocal attempts
            attempts += 1
            return FakePubSub(fail_once=(attempts == 1))

        mock_redis = MagicMock()
        mock_redis.pubsub = fake_pubsub

        broker = PubSubBroker(mock_redis, base_retry_delay=0.01, max_retry_delay=0.05)

        async def on_message(msg):
            delivered.append(msg)
            return msg.get("event_id") != "evt-2"

        await broker.subscribe_loop("game:updates:r1", on_message, ready_event=ready)
        self.assertTrue(ready.is_set())
        self.assertEqual(attempts, 2)
        self.assertEqual([m["event_id"] for m in delivered], ["evt-1", "evt-2"])

    async def test_mongodb_client_fixes(self):
        mock_db = MagicMock()
        mock_db.rooms_metadata.find_one = AsyncMock(return_value=None)
        mock_db.rooms_metadata.update_one = AsyncMock()

        client = MongoDBClient(mock_db)

        with self.assertRaises(RoomNotFoundError):
            await client.get_number_players_from_rooms_metadata("missing")

        init_db = MagicMock()
        init_db.list_collection_names = AsyncMock(return_value=[
            "rooms_metadata",
            "rooms_in_game_regions_data",
            "rooms_in_game_players_data",
            "rooms_round_history",
        ])
        init_db.rooms_metadata.index_information = AsyncMock(return_value={})
        init_db.rooms_metadata.create_index = AsyncMock()
        init_db.rooms_in_game_regions_data.create_index = AsyncMock()
        init_db.rooms_in_game_players_data.create_index = AsyncMock()
        init_db.rooms_round_history.create_index = AsyncMock()
        await init_default_data(init_db)
        init_db.rooms_metadata.create_index.assert_any_await("expires_at")
        init_db.rooms_metadata.create_index.assert_any_await([("phase", 1), ("players_number", 1)])
        init_db.rooms_round_history.create_index.assert_any_await("expires_at", expireAfterSeconds=0)

    async def test_game_routes_di_history_and_health(self):
        mock_mongo = MagicMock()
        mock_mongo.get_rooms_metadata = AsyncMock(return_value=None)
        mock_mongo.verify_room_and_player = AsyncMock(return_value={"valid": True})
        mock_redis = MagicMock()
        token_mgr = SessionTokenManager("secret-key-1234", require_token=True)
        session_svc = GameSessionService(mock_mongo, mock_redis, None, token_mgr)

        fake_request = MagicMock()
        fake_request.app.state.session_service = session_svc
        resolved_svc = get_session_service(fake_request)
        self.assertIs(resolved_svc, session_svc)

        # Unauthenticated history request must fail with 401 before querying MongoDB
        with self.assertRaises(HTTPException) as ctx_401:
            await get_game_history("unknown-room", session_service=session_svc)
        self.assertEqual(ctx_401.exception.status_code, 401)
        mock_mongo.get_rooms_metadata.assert_not_awaited()

        # Authenticated missing room must raise 404 HTTPException
        unknown_token = token_mgr.issue_token("unknown-room", "p1")
        with self.assertRaises(HTTPException) as ctx_404:
            await get_game_history(
                "unknown-room",
                authorization=f"Bearer {unknown_token}",
                session_service=session_svc,
            )
        self.assertEqual(ctx_404.exception.status_code, 404)

        # Authenticated in-progress room must raise 403 HTTPException
        r1_token = token_mgr.issue_token("r1", "p1")
        mock_mongo.get_rooms_metadata = AsyncMock(return_value={"_id": "r1", "phase": "in_game"})
        with self.assertRaises(HTTPException) as ctx_403:
            await get_game_history(
                "r1",
                authorization=f"Bearer {r1_token}",
                session_service=session_svc,
            )
        self.assertEqual(ctx_403.exception.status_code, 403)

        # Missing token rejected when require_token=True
        res_bad = await check_game_session(
            CheckSessionRequest(room_id="r1", player_id="p1"),
            authorization=None,
            x_session_token=None,
            session_service=session_svc,
        )
        self.assertEqual(res_bad, {"valid": False, "reason": "invalid_token"})

        # Valid Bearer token passes
        valid_token = token_mgr.issue_token("r1", "p1")
        res_ok = await check_game_session(
            CheckSessionRequest(room_id="r1", player_id="p1"),
            authorization=f"Bearer {valid_token}",
            x_session_token=None,
            session_service=session_svc,
        )
        self.assertEqual(res_ok, {"valid": True})

        # Health & readiness endpoints
        self.assertEqual(await health(), {"status": "ok"})
        self.assertIsNotNone(app)

        ready_req = MagicMock()
        ready_req.app.state.mongodb_db = MagicMock()
        ready_req.app.state.mongodb_db.command = AsyncMock(return_value={"ok": 1})
        ready_req.app.state.redis_client = MagicMock()
        ready_req.app.state.redis_client.ping = AsyncMock(return_value=True)
        self.assertEqual(
            await readiness(ready_req),
            {"status": "ready", "mongodb": "ok", "redis": "ok"},
        )


if __name__ == "__main__":
    unittest.main()
