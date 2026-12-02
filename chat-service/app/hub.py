from fastapi import WebSocket
import json
import asyncio
import logging

logger = logging.getLogger(__name__)

class ConnectionHub:
    def __init__(self):
        self._connections: dict[int, set[WebSocket]] = {}
  
    def register(self, user_id: int, websocket: WebSocket) -> None:
        self._connections.setdefault(user_id, set()).add(websocket)
    
    def unregister(self, user_id: int, websocket: WebSocket) -> None:
        sockets = self._connections.get(user_id)
        if sockets is None:
            return
        sockets.discard(websocket)
        if not sockets:
            del self._connections[user_id]

    
    def is_online(self, user_id: int) -> bool:
        return user_id in self._connections

    async def send(self, user_ids: list[int], payload: dict) -> None:
        text = json.dumps(payload)
        for user_id in user_ids:
            for ws in list(self._connections.get(user_id, ())):
                try:
                    await asyncio.wait_for(ws.send_text(text), timeout=5.0)
                except Exception:
                    logger.warning("Не удалось отправить в сокет user_id=%s", user_id, exc_info=True)
                    self.unregister(user_id, ws)