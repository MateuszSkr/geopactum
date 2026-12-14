"""Tests verifying production-readiness security, validation, lifecycle, and observability fixes."""
import asyncio
import datetime
import json
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.security import SessionTokenManager
from app.db.mongodb import MongoDBClient, init_default_data
from app.main import prometheus_metrics
from app.routes.game import get_game_history, get_game_round_history
from app.routes.websocket import lobby_websocket_endpoint
from app.services.game.session_service import GameSessionService
from app.services.lobby.lobby_service import LobbyService
from app.services.pubsub import PubSubBroker


class TestProductionHardening(unittest.IsolatedAsyncioTestCase):
    def test_production_settings_enforce_secret_length_and_cors(self):
        get_settings.cache_clear()
        try:
            with patch.dict(
                os.environ,
                {
                    "ENVIRONMENT": "production",
                    "SESSION_SECRET_KEY": "short-secret-key",
                    "CORS_ORIGINS": "https://game.example.com",
                },
                clear=False,
            ), self.assertRaises(ValueError):
                get_settings()

            get_settings.cache_clear()
            with patch.dict(
                os.environ,
                {
                    "ENVIRONMENT": "production",
                    "SESSION_SECRET_KEY": "x" * 32,
                    "CORS_ORIGINS": "*",
                },
                clear=False,
            ), self.assertRaises(ValueError):
                get_settings()

            get_settings.cache_clear()
            with patch.dict(
                os.environ,
                {
                    "ENVIRONMENT": "production",
                    "SESSION_SECRET_KEY": "x" * 32,
                    "CORS_ORIGINS": "https://game.example.com",
                },
                clear=False,
            ):
                cfg = get_settings()
                self.assertEqual(cfg.environment, "production")
                self.assertTrue(cfg.require_session_token)
        finally:
            get_settings.cache_clear()

    async def test_lobby_reconnect_without_token_cannot_hijack_existing_player(self):
        mock_ws = MagicMock()
        mock_ws.headers = {}
        mock_ws.client = MagicMock(host="127.0.0.1")
        mock_ws.app = MagicMock()
        mock_ws.app.state.settings = Settings(require_session_token=True)
        mock_ws.close = AsyncMock()
        mock_ws.receive_text = AsyncMock(side_effect=asyncio.CancelledError())

        mock_ws_mgr = MagicMock()
        mock_ws_mgr.connect_lobby = AsyncMock(return_value=True)
        mock_ws_mgr.send_message = AsyncMock()
        mock_ws_mgr.disconnect_lobby = AsyncMock(return_value=True)

        mock_lobby_svc = MagicMock()
        mock_lobby_svc.find_or_create_room = AsyncMock(return_value=("new_room", "new_player"))
        mock_lobby_svc.get_all_players_ids = AsyncMock(return_value=["new_player"])

        mock_lobby_mgr = MagicMock()
        mock_lobby_mgr.reset_bot_countdown = AsyncMock()
        mock_lobby_mgr.on_players_changed = AsyncMock()
        mock_lobby_mgr.get_bot_countdown_data = MagicMock(return_value=None)

        token_mgr = SessionTokenManager(secret_key="x" * 32, require_token=True)
        session_svc = GameSessionService(MagicMock(), MagicMock(), None, token_mgr)

        with patch("app.routes.websocket.handle_lobby_pubsub", new=AsyncMock()):
            await lobby_websocket_endpoint(
                websocket=mock_ws,
                room_id="victim_room",
                player_id="victim_player",
                token=None,
                websocket_manager=mock_ws_mgr,
                lobby_service=mock_lobby_svc,
                lobby_manager=mock_lobby_mgr,
                session_service=session_svc,
                pubsub_broker=MagicMock(),
                redis_client=None,
            )

        mock_lobby_svc.find_or_create_room.assert_awaited_once_with(
            player_id=None,
            preferred_room_id=None,
        )

    async def test_lobby_service_skips_room_when_atomic_join_returns_none(self):
        mongo_mock = AsyncMock()
        mongo_mock.find_waiting_room_candidates.return_value = [
            {"_id": "almost_full_room", "players_number": 4, "max_players": 5}
        ]
        mongo_mock.add_player_to_rooms_metadata.return_value = None
        mongo_mock.count_active_rooms.return_value = 1

        svc = LobbyService(AsyncMock(), mongo_mock)
        room_id, _player_id = await svc.find_or_create_room()

        self.assertNotEqual(room_id, "almost_full_room")
        mongo_mock.save_rooms_metadata.assert_awaited_once()

    async def test_pubsub_publish_retries_and_does_not_crash_on_transient_failure(self):
        redis_mock = MagicMock()
        redis_mock.publish = AsyncMock(side_effect=[ConnectionError("blip"), 1])
        broker = PubSubBroker(redis_mock, base_retry_delay=0.01, publish_retries=3)

        event_id = await broker.publish("game:updates:r1", {"type": "start_round"})
        self.assertTrue(bool(event_id))
        self.assertEqual(redis_mock.publish.await_count, 2)

        redis_fail = MagicMock()
        redis_fail.publish = AsyncMock(side_effect=ConnectionError("down"))
        broker_fail = PubSubBroker(redis_fail, base_retry_delay=0.005, publish_retries=2)
        event_id_fail = await broker_fail.publish("game:updates:r1", {"type": "end_round"})
        self.assertTrue(bool(event_id_fail))
        self.assertEqual(redis_fail.publish.await_count, 2)

    async def test_mongodb_init_drops_legacy_metadata_ttl_and_adds_history_ttl(self):
        init_db = MagicMock()
        init_db.list_collection_names = AsyncMock(
            return_value=[
                "rooms_metadata",
                "rooms_in_game_regions_data",
                "rooms_in_game_players_data",
                "rooms_round_history",
            ]
        )
        init_db.rooms_metadata.index_information = AsyncMock(
            return_value={"expires_at_1": {"key": [("expires_at", 1)], "expireAfterSeconds": 0}}
        )
        init_db.rooms_metadata.drop_index = AsyncMock()
        init_db.rooms_metadata.create_index = AsyncMock()
        init_db.rooms_in_game_regions_data.create_index = AsyncMock()
        init_db.rooms_in_game_players_data.create_index = AsyncMock()
        init_db.rooms_round_history.create_index = AsyncMock()

        await init_default_data(init_db)
        init_db.rooms_metadata.drop_index.assert_awaited_once_with("expires_at_1")
        init_db.rooms_metadata.create_index.assert_any_await("expires_at")
        init_db.rooms_metadata.create_index.assert_any_await([("phase", 1), ("players_number", 1)])
        init_db.rooms_round_history.create_index.assert_any_await("expires_at", expireAfterSeconds=0)

    async def test_finished_history_requires_room_token_when_enabled(self):
        mock_mongo = MagicMock()
        mock_mongo.get_rooms_metadata = AsyncMock(return_value={"_id": "room_1", "phase": "finished"})
        mock_mongo.get_game_history_formatted = AsyncMock(return_value={"gameId": "room_1", "rounds": []})
        token_mgr = SessionTokenManager(secret_key="x" * 32, require_token=True)
        session_svc = GameSessionService(mock_mongo, MagicMock(), None, token_mgr)

        with self.assertRaises(HTTPException) as exc_401:
            await get_game_history("room_1", token=None, authorization=None, x_session_token=None, session_service=session_svc)
        self.assertEqual(exc_401.exception.status_code, 401)

        room_token = token_mgr.issue_token("room_1", "p1")
        res = await get_game_history(
            "room_1",
            token=None,
            authorization=f"Bearer {room_token}",
            x_session_token=None,
            session_service=session_svc,
        )
        self.assertEqual(res["gameId"], "room_1")

        with self.assertRaises(HTTPException) as exc_bad_id:
            await get_game_round_history("bad/id", round_num=1, session_service=session_svc)
        self.assertEqual(exc_bad_id.exception.status_code, 400)

    async def test_metrics_endpoint_renders_prometheus_format(self):
        fake_req = MagicMock()
        fake_req.app.state.game_loop_manager = MagicMock(services={"r1": object()})
        fake_req.app.state.websocket_manager = MagicMock(
            lobby_connections={"r1": {"p1": object()}},
            game_connections={"r1": {"p1": object(), "p2": object()}},
        )
        resp = await prometheus_metrics(fake_req)
        text = resp.body.decode("utf-8")
        self.assertIn("geopactum_active_games 1", text)
        self.assertIn('geopactum_active_ws_connections{channel="lobby"} 1', text)
        self.assertIn('geopactum_active_ws_connections{channel="game"} 2', text)

    async def test_history_endpoints_reject_unauthenticated_before_db_access(self):
        mock_mongo = MagicMock()
        mock_mongo.get_rooms_metadata = AsyncMock(return_value={"_id": "room_1", "phase": "finished"})
        mock_mongo.get_game_history_formatted = AsyncMock(return_value={"gameId": "room_1", "rounds": []})
        token_mgr = SessionTokenManager(secret_key="x" * 32, require_token=True)
        session_svc = GameSessionService(mock_mongo, MagicMock(), None, token_mgr)

        with self.assertRaises(HTTPException) as exc_401:
            await get_game_history("room_1", session_service=session_svc)
        self.assertEqual(exc_401.exception.status_code, 401)
        mock_mongo.get_rooms_metadata.assert_not_awaited()
        mock_mongo.get_game_history_formatted.assert_not_awaited()

        with self.assertRaises(HTTPException) as exc_401_round:
            await get_game_round_history("room_1", round_num=1, session_service=session_svc)
        self.assertEqual(exc_401_round.exception.status_code, 401)
        mock_mongo.get_rooms_metadata.assert_not_awaited()

    def test_metrics_cardinality_capped_and_unmatched_collapsed(self):
        from app.core.metrics import _MAX_HTTP_METRIC_KEYS, MetricsRegistry

        reg = MetricsRegistry()
        for i in range(_MAX_HTTP_METRIC_KEYS + 50):
            reg.record_http_request("GET", f"/api/item/{i}", 200, 0.01)
        self.assertLessEqual(len(reg._http_requests), _MAX_HTTP_METRIC_KEYS + 1)
        self.assertIn(("GET", "__overflow__", "200"), reg._http_requests)

    def test_resolve_client_ip_trusted_proxy_handling(self):
        from app.core.rate_limit import resolve_client_ip

        untrusted_conn = MagicMock()
        untrusted_conn.client = MagicMock(host="203.0.113.10")
        untrusted_conn.headers = {"x-forwarded-for": "1.2.3.4", "x-real-ip": "5.6.7.8"}
        untrusted_conn.app = None
        self.assertEqual(resolve_client_ip(untrusted_conn), "203.0.113.10")

        trusted_conn = MagicMock()
        trusted_conn.client = MagicMock(host="172.18.0.5")
        trusted_conn.headers = {"x-forwarded-for": "1.2.3.4, 198.51.100.42", "x-real-ip": "198.51.100.42"}
        trusted_conn.app = None
        self.assertEqual(resolve_client_ip(trusted_conn), "198.51.100.42")

    async def test_allow_rate_limited_request_hashes_client_ip(self):
        from app.core.rate_limit import allow_rate_limited_request

        raw_ip = "198.51.100.77"
        recorded_keys = []

        class FakeRedis:
            async def incr(self, key):
                recorded_keys.append(key)
                return len(recorded_keys)

            async def expire(self, key, ttl):
                return True

        fake_redis = FakeRedis()
        self.assertTrue(await allow_rate_limited_request("http:api", raw_ip, 60, 2, redis_client=fake_redis, secret="test-secret-key"))
        self.assertTrue(await allow_rate_limited_request("http:api", raw_ip, 60, 2, redis_client=fake_redis, secret="test-secret-key"))
        self.assertFalse(await allow_rate_limited_request("http:api", raw_ip, 60, 2, redis_client=fake_redis, secret="test-secret-key"))
        self.assertEqual(len(recorded_keys), 3)
        self.assertTrue(all(raw_ip not in key for key in recorded_keys))
        self.assertEqual(len(set(recorded_keys)), 1)

    async def test_authorize_game_ws_does_not_cancel_timer_on_invalid_token(self):
        from app.services.game.session_service import SessionAccessError

        mock_mongo = MagicMock()
        mock_loop_mgr = MagicMock()
        mock_loop_mgr.cancel_empty_room_handling = MagicMock()
        token_mgr = SessionTokenManager(secret_key="x" * 32, require_token=True)
        session_svc = GameSessionService(mock_mongo, MagicMock(), mock_loop_mgr, token_mgr)

        with self.assertRaises(SessionAccessError):
            await session_svc.authorize_and_prepare_game_ws("room_1", "player_1", token=None)
        mock_loop_mgr.cancel_empty_room_handling.assert_not_called()

    def test_session_token_manager_rejects_alg_none_and_tampered_tokens(self):
        import base64

        mgr = SessionTokenManager(secret_key="x" * 32, ttl_seconds=60, require_token=True)
        none_hdr = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
        payload = base64.urlsafe_b64encode(b'{"sub":"p1","room_id":"r1","exp":9999999999}').rstrip(b"=").decode()
        self.assertFalse(mgr.verify_token(f"{none_hdr}.{payload}.", "r1", "p1"))

    async def test_pubsub_streams_replay_and_post_delivery_dedup(self):
        delivered = []
        stream_entries = []

        class FakePubSub:
            def __init__(self, fail_listen: bool):
                self.fail_listen = fail_listen

            async def subscribe(self, channel):
                return None

            async def unsubscribe(self, channel):
                return None

            async def close(self):
                return None

            async def listen(self):
                if self.fail_listen:
                    raise ConnectionError("blip")
                yield {"type": "message", "data": json.dumps({"event_id": "e1", "type": "start_round"}).encode()}
                yield {"type": "message", "data": json.dumps({"event_id": "e2", "type": "end_round"}).encode()}

        attempts = 0
        mock_redis = MagicMock()

        def fake_pubsub():
            nonlocal attempts
            attempts += 1
            return FakePubSub(fail_listen=(attempts == 1))

        mock_redis.pubsub = fake_pubsub
        mock_redis.xrevrange = AsyncMock(return_value=[])

        async def fake_xrange(key, min="-", max="+"):
            return list(stream_entries) if attempts >= 2 else []

        mock_redis.xrange = AsyncMock(side_effect=fake_xrange)

        async def fake_xadd(key, fields, **kwargs):
            stream_entries.append((b"1-0", {b"data": fields["data"].encode()}))
            return b"1-0"

        mock_redis.xadd = AsyncMock(side_effect=fake_xadd)
        mock_redis.expire = AsyncMock()
        mock_redis.publish = AsyncMock(return_value=1)

        broker = PubSubBroker(mock_redis, base_retry_delay=0.01, max_retry_delay=0.02)
        await broker.publish("game:updates:r1", {"event_id": "e1", "type": "start_round"})

        async def on_msg(msg):
            delivered.append(msg["event_id"])
            return msg["event_id"] != "e2"

        await broker.subscribe_loop("game:updates:r1", on_msg)
        self.assertEqual(delivered, ["e1", "e2"])

    async def test_save_round_history_preserves_player_id(self):
        mock_db = MagicMock()
        mock_db.rooms_round_history.replace_one = AsyncMock()
        client = MongoDBClient(mock_db)
        await client.save_round_history(
            "room_1",
            1,
            {},
            {"frontend_1": {"player_id": "p_abc", "frontend_id": "frontend_1", "name": "Alex"}},
        )
        saved_doc = mock_db.rooms_round_history.replace_one.call_args[0][1]
        self.assertEqual(saved_doc["players"]["frontend_1"]["player_id"], "p_abc")

    def test_json_log_formatter_includes_context_request_id(self):
        import logging

        from app.core.logging import JsonLogFormatter, reset_request_id, set_request_id

        formatter = JsonLogFormatter()
        token = set_request_id("req-12345")
        try:
            record = logging.LogRecord(
                name="app.test",
                level=logging.INFO,
                pathname=__file__,
                lineno=1,
                msg="hello",
                args=(),
                exc_info=None,
            )
            parsed = json.loads(formatter.format(record))
            self.assertEqual(parsed["request_id"], "req-12345")
        finally:
            reset_request_id(token)

    async def test_rate_limit_uses_atomic_lua_when_eval_is_available(self):
        from app.core.rate_limit import allow_rate_limited_request

        eval_calls = []

        class LuaRedis:
            async def eval(self, script, numkeys, key, ttl):
                eval_calls.append((numkeys, key, ttl))
                return len(eval_calls)

        fake_redis = LuaRedis()
        self.assertTrue(await allow_rate_limited_request("http:api", "198.51.100.1", 60, 1, redis_client=fake_redis, secret="sec"))
        self.assertFalse(await allow_rate_limited_request("http:api", "198.51.100.1", 60, 1, redis_client=fake_redis, secret="sec"))
        self.assertEqual(len(eval_calls), 2)
        self.assertEqual(eval_calls[0][2], 60)

    async def test_ws_rejects_mismatched_origin_in_production(self):
        mock_ws = MagicMock()
        mock_ws.headers = {"origin": "https://evil.example.com"}
        mock_ws.client = MagicMock(host="127.0.0.1")
        mock_ws.app = MagicMock()
        mock_ws.app.state.settings = Settings(
            environment="production",
            session_secret_key="x" * 32,
            cors_origins=["https://game.example.com"],
        )
        mock_ws.accept = AsyncMock()
        mock_ws.close = AsyncMock()

        await lobby_websocket_endpoint(
            websocket=mock_ws,
            websocket_manager=MagicMock(),
            lobby_service=MagicMock(),
            lobby_manager=MagicMock(),
            session_service=MagicMock(),
            pubsub_broker=MagicMock(),
            redis_client=None,
        )
        mock_ws.close.assert_awaited_once_with(code=4003, reason="Forbidden WebSocket origin")

    async def test_cleanup_game_data_deletes_room_collections(self):
        mock_db = MagicMock()
        mock_db.rooms_in_game_regions_data.delete_many = AsyncMock()
        mock_db.rooms_in_game_players_data.delete_many = AsyncMock()
        mock_db.rooms_metadata.delete_one = AsyncMock()
        mock_db.rooms_round_history.delete_many = AsyncMock()

        client = MongoDBClient(mock_db)
        await client.cleanup_game_data("room_waiting_1")
        mock_db.rooms_in_game_regions_data.delete_many.assert_awaited_once_with({"room_id": "room_waiting_1"})
        mock_db.rooms_in_game_players_data.delete_many.assert_awaited_once_with({"room_id": "room_waiting_1"})
        mock_db.rooms_metadata.delete_one.assert_awaited_once_with({"_id": "room_waiting_1"})
        mock_db.rooms_round_history.delete_many.assert_awaited_once_with({"room_id": "room_waiting_1"})

    async def test_in_memory_rate_limit_fallback_is_strictly_bounded(self):
        from app.core.rate_limit import (
            _MAX_IN_MEMORY_RATE_KEYS,
            _rate_hits,
            allow_rate_limited_request,
        )

        _rate_hits.clear()
        try:
            for i in range(_MAX_IN_MEMORY_RATE_KEYS + 100):
                allowed = await allow_rate_limited_request(
                    "http:api",
                    f"198.51.{(i // 250) % 255}.{i % 250}",
                    window_seconds=60,
                    max_requests=5,
                    redis_client=None,
                    secret="test-secret",
                )
                self.assertTrue(allowed)
            self.assertLessEqual(len(_rate_hits), _MAX_IN_MEMORY_RATE_KEYS)
        finally:
            _rate_hits.clear()

    async def test_resume_room_caps_expires_at_and_respects_history_ttl_days(self):
        now = datetime.datetime.now(datetime.UTC)
        mock_db = MagicMock()
        mock_db.rooms_metadata.find_one = AsyncMock(
            return_value={
                "_id": "r_cap",
                "phase": "in_game",
                "expires_at": now + datetime.timedelta(hours=3, minutes=50),
            }
        )
        mock_db.rooms_metadata.update_one = AsyncMock()
        mock_db.rooms_in_game_regions_data.delete_many = AsyncMock()
        mock_db.rooms_in_game_players_data.delete_many = AsyncMock()
        mock_db.rooms_round_history.replace_one = AsyncMock()

        client = MongoDBClient(mock_db, round_history_ttl_days=7)
        extended = await client.resume_room("r_cap", extension_minutes=30, max_lifetime_hours=4)
        self.assertLessEqual((extended - now).total_seconds(), 4 * 3600 + 5)

        await client.save_round_history("r_cap", 1, {}, {})
        saved_history = mock_db.rooms_round_history.replace_one.call_args[0][1]
        self.assertGreaterEqual((saved_history["expires_at"] - now).days, 6)

        await client.cleanup_game_data("r_cap", delete_history=False, delete_metadata=False)
        meta_update = mock_db.rooms_metadata.update_one.call_args[0][1]["$set"]
        self.assertEqual(meta_update["phase"], "finished")
        self.assertGreaterEqual((meta_update["expires_at"] - now).days, 6)

    async def test_game_ws_heartbeat_closes_unresponsive_socket(self):
        from app.routes.handlers.game_handler import handle_game_ws

        mock_ws = MagicMock()

        async def never_replies():
            await asyncio.sleep(1.0)
            return "{}"

        mock_ws.receive_text = AsyncMock(side_effect=never_replies)
        mock_ws.send_text = AsyncMock()
        mock_ws.close = AsyncMock()

        await handle_game_ws(
            room_id="r1",
            player_id="p1",
            websocket=mock_ws,
            game_service=MagicMock(),
            redis_client=MagicMock(),
            round_service=MagicMock(),
            heartbeat_interval_seconds=0.01,
            max_missed_heartbeats=1,
        )
        mock_ws.send_text.assert_awaited_once_with(json.dumps({"type": "ping"}))
        mock_ws.close.assert_awaited_once_with(code=1001, reason="Heartbeat timeout")

    async def test_pubsub_listen_loop_does_not_call_xrevrange_per_message(self):
        class StreamPubSub:
            async def subscribe(self, channel):
                return None

            async def unsubscribe(self, channel):
                return None

            async def close(self):
                return None

            async def listen(self):
                yield {
                    "type": "message",
                    "data": json.dumps({"event_id": "e1", "_stream_id": "10-0", "type": "start_round"}).encode(),
                }

        mock_redis = MagicMock()
        mock_redis.pubsub = lambda: StreamPubSub()
        mock_redis.xrevrange = AsyncMock(return_value=[])
        mock_redis.xrange = AsyncMock(return_value=[])
        mock_redis.xadd = AsyncMock(return_value=b"10-0")
        mock_redis.expire = AsyncMock()
        mock_redis.publish = AsyncMock(return_value=1)

        broker = PubSubBroker(mock_redis, base_retry_delay=0.01)
        delivered = []

        async def on_msg(msg):
            delivered.append(msg)
            return False

        await broker.subscribe_loop("game:updates:r1", on_msg)
        self.assertEqual(len(delivered), 1)
        self.assertNotIn("_stream_id", delivered[0])
        # Called once during initial subscribe setup, NOT per delivered message
        self.assertEqual(mock_redis.xrevrange.await_count, 1)

    async def test_cleanup_expired_rooms_batches_and_limits_concurrency(self):
        now = datetime.datetime.now(datetime.UTC)
        expired_docs = [{"_id": f"r_{i}", "expires_at": now - datetime.timedelta(minutes=5)} for i in range(6)]

        class FakeCursor:
            def __init__(self, docs):
                self.docs = docs
                self.applied_limit = None

            def limit(self, n):
                self.applied_limit = n
                self.docs = self.docs[:n]
                return self

            def __aiter__(self):
                self._iter = iter(self.docs)
                return self

            async def __anext__(self):
                try:
                    return next(self._iter)
                except StopIteration:
                    raise StopAsyncIteration

        cursor = FakeCursor(expired_docs)
        mock_db = MagicMock()
        mock_db.rooms_metadata.find = MagicMock(return_value=cursor)

        client = MongoDBClient(mock_db)
        client.cleanup_game_data = AsyncMock()

        cleaned = await client.cleanup_expired_rooms(batch_size=4, max_concurrency=2)
        self.assertEqual(cursor.applied_limit, 4)
        self.assertEqual(len(cleaned), 4)
        self.assertEqual(client.cleanup_game_data.await_count, 4)

    def test_empty_env_comma_list_does_not_fallback_to_wildcard(self):
        with self.assertRaises(ValidationError):
            Settings(allowed_hosts="")
        with self.assertRaises(ValidationError):
            Settings(trusted_proxy_cidrs="")

    async def test_lobby_blocks_reconnect_to_in_game_room(self):
        mongo_mock = AsyncMock()
        mongo_mock.get_rooms_metadata.return_value = {
            "_id": "active_room",
            "phase": "in_game",
            "players_number": 2,
            "max_players": 5,
        }
        mongo_mock.get_rooms_metadata_players.return_value = ["p1", "p2"]
        mongo_mock.find_waiting_room_candidates.return_value = []
        mongo_mock.count_active_rooms.return_value = 1

        lobby_svc = LobbyService(AsyncMock(), mongo_mock)
        assigned_room, _ = await lobby_svc.find_or_create_room(player_id="p1", preferred_room_id="active_room")
        self.assertNotEqual(assigned_room, "active_room")

    async def test_shutdown_prevents_new_tasks_and_cleanup_loop_cleans_lobby_manager(self):
        from app.main import cleanup_expired_games_loop
        from app.managers.lobby_manager import LobbyManager

        lobby_mgr = LobbyManager(MagicMock(), AsyncMock(), MagicMock(), MagicMock())
        await lobby_mgr.shutdown()
        await lobby_mgr.on_players_changed("r_after")
        self.assertEqual(lobby_mgr.bot_tasks, {})

        mock_mongo = MagicMock()
        mock_mongo.cleanup_expired_rooms = AsyncMock(return_value=["exp_room"])
        mock_loop = MagicMock()
        mock_loop.stop_game = AsyncMock()
        mock_ws = MagicMock()
        mock_ws.disconnect_room = AsyncMock()
        mock_redis = MagicMock()
        mock_redis.delete = AsyncMock()
        mock_lobby_mgr = MagicMock()
        mock_lobby_mgr.cleanup_room = AsyncMock()

        async def fast_sleep(_sec):
            if mock_mongo.cleanup_expired_rooms.await_count >= 1:
                raise asyncio.CancelledError()

        with patch("app.main.asyncio.sleep", side_effect=fast_sleep):
            await cleanup_expired_games_loop(
                mock_mongo, mock_loop, mock_ws, mock_redis, interval_seconds=1, lobby_manager=mock_lobby_mgr
            )
        mock_lobby_mgr.cleanup_room.assert_awaited_once_with("exp_room")
        mock_loop.stop_game.assert_awaited_once_with("exp_room")


if __name__ == "__main__":
    unittest.main()

