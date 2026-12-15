import asyncio
from contextlib import suppress

from fastapi import WebSocket


class ConnectionManager:
    """Conexiones WebSocket activas, agrupadas por sala y jugador."""

    def __init__(self) -> None:
        self._rooms: dict[str, dict[str, WebSocket]] = {}

    async def connect(self, code: str, player_id: str, websocket: WebSocket) -> None:
        """Registra la conexión. Si el jugador ya tenía otra, la cierra."""
        connections = self._rooms.setdefault(code, {})
        previous = connections.get(player_id)
        connections[player_id] = websocket
        if previous is not None and previous is not websocket:
            with suppress(Exception):
                await previous.close(code=4000)

    def disconnect(self, code: str, player_id: str, websocket: WebSocket) -> bool:
        """Quita la conexión solo si sigue siendo la vigente. Devuelve True si la quitó."""
        connections = self._rooms.get(code)
        if not connections or connections.get(player_id) is not websocket:
            return False
        del connections[player_id]
        if not connections:
            del self._rooms[code]
        return True

    async def send(self, websocket: WebSocket, payload: dict) -> bool:
        try:
            await websocket.send_json(payload)
            return True
        except Exception:
            return False

    async def broadcast(self, code: str, payload: dict) -> None:
        sockets = list(self._rooms.get(code, {}).values())
        if sockets:
            await asyncio.gather(*(self.send(ws, payload) for ws in sockets))

    async def close_room(self, code: str) -> None:
        connections = self._rooms.pop(code, {})
        for websocket in connections.values():
            with suppress(Exception):
                await websocket.close(code=1001)
