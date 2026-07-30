from collections import defaultdict
from typing import Dict, List

from fastapi import WebSocket


class WSManager:
    def __init__(self):
        self._connections: Dict[str, List[WebSocket]] = defaultdict(list)

    async def connect(self, run_id: str, ws: WebSocket):
        await ws.accept()
        self._connections[run_id].append(ws)

    def disconnect(self, run_id: str, ws: WebSocket):
        if ws in self._connections.get(run_id, []):
            self._connections[run_id].remove(ws)

    async def send(self, run_id: str, payload: dict):
        for ws in list(self._connections.get(run_id, [])):
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(run_id, ws)


manager = WSManager()
