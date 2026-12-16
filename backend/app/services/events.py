"""Lightweight in-memory Server-Sent Events (SSE) broadcaster for live dashboard updates."""

import asyncio
import json


class LeadEventBus:
    """Broadcasts lead creation and status change events to connected SSE clients."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[str]] = set()

    def subscribe(self) -> asyncio.Queue[str]:
        """Register a new SSE listener queue."""
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=50)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        """Remove a disconnected SSE listener queue."""
        self._subscribers.discard(queue)

    def publish(self, event_name: str, lead_id: int) -> None:
        """Push an SSE frame immediately to all active dashboard listeners."""
        payload = json.dumps({"event": event_name, "lead_id": lead_id})
        frame = f"event: {event_name}\ndata: {payload}\n\n"
        for queue in list(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(frame)
            except asyncio.QueueFull:
                pass
