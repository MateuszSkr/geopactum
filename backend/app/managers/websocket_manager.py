import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket


def select_ws_subprotocol(websocket: WebSocket) -> str | None:
    """Negotiate 'geopactum' subprotocol when offered by the browser client."""
    headers = getattr(websocket, "headers", None)
    if not headers or not hasattr(headers, "get"):
        return None
    raw = headers.get("sec-websocket-protocol", "")
    if not isinstance(raw, str) or not raw:
        return None
    offered = [p.strip() for p in raw.split(",") if p.strip()]
    return "geopactum" if "geopactum" in offered else None


class WebSocketManager:
    def __init__(self):
        # Separate connection dictionaries for lobby and game
        self.lobby_connections: dict[str, dict[str, WebSocket]] = {}
        self.game_connections: dict[str, dict[str, WebSocket]] = {}
        # Synchronization locks
        self.lobby_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.game_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def connect_lobby(self, websocket: WebSocket, room_id: str, player_id: str):
        subprotocol = select_ws_subprotocol(websocket)
        if subprotocol:
            await websocket.accept(subprotocol=subprotocol)
        else:
            await websocket.accept()
        old_ws = None
        async with self.lobby_locks[room_id]:
            old_ws = self.lobby_connections.setdefault(room_id, {}).get(player_id)
            self.lobby_connections[room_id][player_id] = websocket

        if old_ws and old_ws != websocket:
            try:
                await old_ws.close(code=1000, reason="Replaced by new connection")
            except Exception:
                pass
        return True

    async def connect_game(self, websocket: WebSocket, room_id: str, player_id: str):
        subprotocol = select_ws_subprotocol(websocket)
        if subprotocol:
            await websocket.accept(subprotocol=subprotocol)
        else:
            await websocket.accept()
        old_ws = None
        async with self.game_locks[room_id]:
            old_ws = self.game_connections.setdefault(room_id, {}).get(player_id)
            self.game_connections[room_id][player_id] = websocket

        if old_ws and old_ws != websocket:
            try:
                await old_ws.close(code=4000, reason="Replaced by new connection")
            except Exception:
                pass
        return True

    async def disconnect_lobby(self, room_id: str, player_id: str, websocket: WebSocket) -> bool:
        """
        Remove player socket. Returns True only if the socket was the current connection.
        If a newer connection exists (reconnect), returns False.
        """
        is_last = False
        lock = self.lobby_locks[room_id]
        async with lock:
            if room_id in self.lobby_connections and player_id in self.lobby_connections[room_id]:
                if self.lobby_connections[room_id][player_id] == websocket:
                    del self.lobby_connections[room_id][player_id]
                    is_last = True
                else:
                    is_last = False
            else:
                is_last = False
            if room_id in self.lobby_connections and len(self.lobby_connections[room_id]) == 0:
                self.lobby_connections.pop(room_id, None)
        self._cleanup_lobby_lock(room_id, lock)
        try:
            await websocket.close()
        except Exception:
            pass
        return is_last

    async def get_active_game_connections_count(self, room_id: str) -> int:
        if room_id not in self.game_connections:
            return 0
        lock = self.game_locks[room_id]
        async with lock:
            count = len(self.game_connections.get(room_id, {}))
        self._cleanup_game_lock(room_id, lock)
        return count

    async def disconnect_game(self, room_id: str, player_id: str, websocket: WebSocket) -> bool:
        """
        Remove player socket from game room.
        Returns True only if no active connections remain in the room.
        """
        is_empty = False
        lock = self.game_locks[room_id]
        async with lock:
            if (
                room_id in self.game_connections
                and player_id in self.game_connections[room_id]
                and self.game_connections[room_id][player_id] == websocket
            ):
                del self.game_connections[room_id][player_id]
            is_empty = len(self.game_connections.get(room_id, {})) == 0
            if is_empty:
                self.game_connections.pop(room_id, None)
        self._cleanup_game_lock(room_id, lock)
        try:
            await websocket.close()
        except Exception:
            pass
        return is_empty

    async def disconnect_room(self, room_id: str):
        """Disconnect all players in a game room."""
        if room_id not in self.game_connections:
            return
        lock = self.game_locks[room_id]
        connections = []
        async with lock:
            if room_id in self.game_connections:
                connections = list(self.game_connections.pop(room_id, {}).items())
        for _player_id, websocket in connections:
            try:
                await websocket.close(code=1000, reason="Game Over")
            except Exception:
                pass
        self._cleanup_game_lock(room_id, lock)

    async def send_message(self, websocket: WebSocket, message: dict):
        await websocket.send_text(json.dumps(message))

    async def send_to_player(self, room_id: str, player_id: str, message: dict):
        if room_id not in self.game_connections:
            return
        lock = self.game_locks[room_id]
        async with lock:
            ws = self.game_connections.get(room_id, {}).get(player_id)
        self._cleanup_game_lock(room_id, lock)
        if ws:
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                await self.disconnect_game(room_id, player_id, ws)

    async def close_all(self):
        """Close all active lobby and game WebSocket connections during shutdown."""
        for room_id in list(self.game_connections.keys()):
            await self.disconnect_room(room_id)
        for room_id in list(self.lobby_connections.keys()):
            lock = self.lobby_locks[room_id]
            async with lock:
                conns = list(self.lobby_connections.pop(room_id, {}).values())
            for ws in conns:
                try:
                    await ws.close(code=1001, reason="Server shutting down")
                except Exception:
                    pass
            self._cleanup_lobby_lock(room_id, lock)

    def _cleanup_lobby_lock(self, room_id: str, expected_lock: asyncio.Lock | None = None):
        """Cleanup idle lobby lock once no connections remain."""
        lock = self.lobby_locks.get(room_id)
        if lock is None or (expected_lock is not None and lock is not expected_lock):
            return
        if not lock.locked() and room_id not in self.lobby_connections:
            self.lobby_locks.pop(room_id, None)

    def _cleanup_game_lock(self, room_id: str, expected_lock: asyncio.Lock | None = None):
        """Cleanup idle game lock once no connections remain."""
        lock = self.game_locks.get(room_id)
        if lock is None or (expected_lock is not None and lock is not expected_lock):
            return
        if not lock.locked() and room_id not in self.game_connections:
            self.game_locks.pop(room_id, None)
