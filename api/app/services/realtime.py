import asyncio
from collections import defaultdict
from threading import Lock
from typing import Any, Optional


class NotificationBroadcaster:
    """Per-workspace Server-Sent Events (SSE) broadcaster for real-time alert pop-ups."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = defaultdict(list)

    def _ws_key(self, workspace_id: Optional[str]) -> str:
        return workspace_id or "__global__"

    def subscribe(self, workspace_id: Optional[str]) -> asyncio.Queue:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        key = self._ws_key(workspace_id)
        with self._lock:
            self._subscribers[key].append((loop, q))
        return q

    def unsubscribe(self, workspace_id: Optional[str], q: asyncio.Queue) -> None:
        key = self._ws_key(workspace_id)
        with self._lock:
            self._subscribers[key] = [(lp, item) for lp, item in self._subscribers[key] if item is not q]

    def publish(self, workspace_id: Optional[str], payload: dict[str, Any]) -> None:
        key = self._ws_key(workspace_id)
        with self._lock:
            targets = list(self._subscribers.get(key, []))
        for loop, q in targets:
            try:
                loop.call_soon_threadsafe(self._safe_put, q, payload)
            except RuntimeError:
                pass

    @staticmethod
    def _safe_put(q: asyncio.Queue, payload: dict[str, Any]) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass


broadcaster = NotificationBroadcaster()
