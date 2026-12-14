import asyncio
import logging
import time
from typing import Any

from app.services.pubsub import PubSubBroker

logger = logging.getLogger(__name__)


class LobbyManager:
    def __init__(
        self,
        redis_client,
        lobby_service,
        game_service,
        game_loop_manager,
        bot_interval: int = 15,
        cleanup_delay: float | None = None,
        pubsub_broker: PubSubBroker | None = None,
        game_redis_ttl_seconds: int = 3600,
    ):
        self.redis = redis_client
        self.lobby_service = lobby_service
        self.game_service = game_service
        self.game_loop_manager = game_loop_manager
        self.bot_interval = bot_interval
        self.cleanup_delay: float = cleanup_delay if cleanup_delay is not None else (4.0 if bot_interval >= 1 else 0.0)
        self.pubsub_broker = pubsub_broker or (PubSubBroker(redis_client) if redis_client else None)
        self.game_redis_ttl_seconds = game_redis_ttl_seconds

        self.active_countdowns: dict[str, asyncio.Task] = {}
        self.bot_tasks: dict[str, asyncio.Task] = {}
        self.bot_services: dict[str, Any] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.cleanup_tasks: dict[str, asyncio.Task] = {}
        self._shutting_down: bool = False

        self.minimum_players_to_start = 5

    def _get_lock(self, room_id: str) -> asyncio.Lock:
        if room_id not in self.locks:
            self.locks[room_id] = asyncio.Lock()
        return self.locks[room_id]

    def _cleanup_idle_lock(self, room_id: str, expected_lock: asyncio.Lock | None = None) -> None:
        lock = self.locks.get(room_id)
        if lock is None:
            return
        if expected_lock is not None and lock is not expected_lock:
            return
        if (
            not lock.locked()
            and room_id not in self.bot_tasks
            and room_id not in self.active_countdowns
            and room_id not in self.cleanup_tasks
        ):
            self.locks.pop(room_id, None)

    async def start_bot_spawner(self, room_id: str):
        # BotLobbyService is omitted in this public showcase repository.
        return None

    async def stop_bot_spawner(self, room_id: str):
        task = self.bot_tasks.pop(room_id, None)
        service = self.bot_services.pop(room_id, None)
        if task and not task.done():
            task.cancel()
            if task is not asyncio.current_task():
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        return service

    async def reset_bot_countdown(self, room_id: str):
        service = self.bot_services.get(room_id)
        if service:
            service.reset_timer()

    def get_bot_countdown_data(self, room_id: str) -> dict | None:
        service = self.bot_services.get(room_id)
        if service and service.start_time is not None:
            return service.get_countdown_data()
        return None

    async def _publish_room_event(self, room_id: str, payload: dict):
        if self.pubsub_broker:
            await self.pubsub_broker.publish(f"room:updates:{room_id}", payload)

    async def cleanup_room(self, room_id: str):
        """Stop all lobby background tasks associated with an expired or closed room."""
        await self.stop_bot_spawner(room_id)
        await self._cancel_countdown(room_id)
        cleanup_task = self.cleanup_tasks.pop(room_id, None)
        if cleanup_task and not cleanup_task.done() and cleanup_task is not asyncio.current_task():
            cleanup_task.cancel()
            try:
                await cleanup_task
            except (asyncio.CancelledError, Exception):
                pass
        self._cleanup_idle_lock(room_id)

    async def shutdown(self):
        """Cancel all lobby background tasks cleanly during application shutdown."""
        self._shutting_down = True
        all_tasks = (
            list(self.bot_tasks.values())
            + list(self.active_countdowns.values())
            + list(self.cleanup_tasks.values())
        )
        self.bot_tasks.clear()
        self.bot_services.clear()
        self.active_countdowns.clear()
        self.cleanup_tasks.clear()
        for task in all_tasks:
            if not task.done():
                task.cancel()
        for task in all_tasks:
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        self.locks.clear()

    async def _delayed_cleanup(self, room_id: str, delay: float = 4.0):
        if self._shutting_down:
            return
        lock = None
        try:
            await asyncio.sleep(delay)
            if self._shutting_down:
                return
            lock = self._get_lock(room_id)
            async with lock:
                players_ids = await self.lobby_service.get_all_players_ids(room_id)
                human_players = [pid for pid in players_ids if not pid.startswith("bot_")]
                if len(human_players) == 0:
                    logger.info(f"No human players returned to room {room_id} after {delay}s. Cleaning up...")
                    await self.stop_bot_spawner(room_id)
                    await self._cancel_countdown(room_id)
                    await self.lobby_service.delete_room(room_id)
        except asyncio.CancelledError:
            pass
        finally:
            self.cleanup_tasks.pop(room_id, None)
            self._cleanup_idle_lock(room_id, lock)

    async def on_players_changed(self, room_id: str):
        if self._shutting_down:
            return
        lock = self._get_lock(room_id)
        try:
            async with lock:
                players_ids = await self.lobby_service.get_all_players_ids(room_id)
                players = len(players_ids)

                # Check if any human player remains in the room
                human_players = [pid for pid in players_ids if not pid.startswith("bot_")]
                if len(human_players) == 0:
                    if self.cleanup_delay > 0:
                        if room_id not in self.cleanup_tasks:
                            logger.info(f"No human players in room {room_id}. Scheduling cleanup in {self.cleanup_delay}s...")
                            self.cleanup_tasks[room_id] = asyncio.create_task(self._delayed_cleanup(room_id, delay=self.cleanup_delay))
                        return
                    else:
                        logger.info(f"No human players remaining in room {room_id}. Cleaning up...")
                        await self.stop_bot_spawner(room_id)
                        await self._cancel_countdown(room_id)
                        await self.lobby_service.delete_room(room_id)
                else:
                    cleanup_task = self.cleanup_tasks.pop(room_id, None)
                    if cleanup_task:
                        cleanup_task.cancel()

                    # Start bot spawner if not already running
                    task = self.bot_tasks.get(room_id)
                    if task is None or task.done():
                        await self.start_bot_spawner(room_id)

                    bot_countdown = self.get_bot_countdown_data(room_id)
                    update_payload = {'type': 'update_players', 'players': players}
                    if bot_countdown:
                        update_payload['start_time'] = bot_countdown['start_time']
                        update_payload['interval'] = bot_countdown['interval']

                    await self._publish_room_event(room_id, update_payload)

                    if players < self.minimum_players_to_start:
                        await self._cancel_countdown(room_id)
                    else:
                        if room_id not in self.active_countdowns:
                            self.active_countdowns[room_id] = asyncio.create_task(
                                self._start_countdown(room_id)
                            )
        finally:
            self._cleanup_idle_lock(room_id, lock)

    async def _start_countdown(self, room_id: str):
        try:
            await self._publish_room_event(
                room_id,
                {
                    "type": "status",
                    "status": "game_starting",
                    "start_time": int(time.time()),
                    "countdown": 10,
                },
            )

            await asyncio.sleep(10)

            # Stop bot spawner before game start
            await self.stop_bot_spawner(room_id)

            players_ids = await self.lobby_service.get_all_players_ids(room_id)
            await self.game_service.initialize_game(room_id, players_ids)

            await self.game_loop_manager.start_game(room_id)
            await self.redis.set(f"game:{room_id}", 1, ex=self.game_redis_ttl_seconds)

            await self._publish_room_event(room_id, {"type": "game_start", "status": "started"})

        except asyncio.CancelledError:
            await self._publish_room_event(room_id, {"type": "status", "status": "waiting"})
            raise
        finally:
            self.active_countdowns.pop(room_id, None)
            self._cleanup_idle_lock(room_id)

    async def _cancel_countdown(self, room_id: str):
        task = self.active_countdowns.pop(room_id, None)
        if task:
            task.cancel()


