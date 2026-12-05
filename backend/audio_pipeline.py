"""Bounded audio queues with drop-oldest backpressure and turn-generation fencing.

Inbound (browser mic → Live) and outbound (Live → browser speaker) audio each pass
through a `DropOldestQueue`: when a slow hop falls behind, the oldest frame is dropped
(stale audio is worse than a gap) and `audio_frames_dropped_total{direction,reason}` counts it.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable

from backend.observability import METRICS, get_logger

log = get_logger("audio")


class DropOldestQueue[T]:
    """asyncio.Queue(maxsize) that never blocks the producer: a full queue sheds its oldest item."""

    def __init__(self, maxsize: int, direction: str) -> None:
        self.direction = direction
        self._q: asyncio.Queue[T] = asyncio.Queue(maxsize=max(1, maxsize))

    def put(self, item: T) -> bool:
        """Enqueue `item`; returns False when an older item had to be dropped."""
        dropped = False
        if self._q.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._q.get_nowait()
                self._q.task_done()
                dropped = True
                METRICS.inc(
                    "audio_frames_dropped_total", direction=self.direction, reason="backpressure"
                )
        self._q.put_nowait(item)
        return not dropped

    async def get(self) -> T:
        return await self._q.get()

    def task_done(self) -> None:
        self._q.task_done()

    def clear(self) -> int:
        """Drop everything queued (barge-in flush); returns the number of frames removed."""
        removed = 0
        while True:
            try:
                self._q.get_nowait()
            except asyncio.QueueEmpty:
                return removed
            self._q.task_done()
            removed += 1

    async def join(self) -> None:
        await self._q.join()

    def qsize(self) -> int:
        return self._q.qsize()


async def forward_inbound(
    queue: DropOldestQueue[bytes], sink: Callable[[bytes], Awaitable[None]]
) -> None:
    """Drain mic frames into the engine; one failing frame never kills the session."""
    while True:
        chunk = await queue.get()
        try:
            await sink(chunk)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            METRICS.inc("audio_frames_dropped_total", direction="in", reason="engine_error")
            log.warning("inbound audio frame failed: %s", type(exc).__name__)
        finally:
            queue.task_done()
