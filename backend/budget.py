"""Credit protection: per-session caps plus an IST-day and lifetime spend guard."""

from __future__ import annotations

import datetime as dt
import threading
import time
from dataclasses import dataclass, field

from backend.config import Settings
from backend.observability import METRICS


@dataclass
class SessionBudget:
    """Hard cap on one Live session's wall time and estimated INR spend."""

    settings: Settings
    started: float = field(default_factory=time.monotonic)
    tokens_in: int = 0
    tokens_out: int = 0
    cost_inr: float = 0.0

    def add_usage(self, tokens_in: int, tokens_out: int) -> float:
        """Record usage and return the incremental cost in INR."""
        delta = (
            tokens_in * self.settings.price_in_per_mtok_inr
            + tokens_out * self.settings.price_out_per_mtok_inr
        ) / 1_000_000
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.cost_inr += delta
        GLOBAL_SPEND.add(delta)
        METRICS.inc("tokens_total", tokens_in, direction="in")
        METRICS.inc("tokens_total", tokens_out, direction="out")
        METRICS.inc("estimated_cost_inr_total", delta)
        return delta

    @property
    def elapsed_s(self) -> float:
        return time.monotonic() - self.started

    def exceeded(self) -> str | None:
        """Name of the limit that was hit, or None."""
        if self.elapsed_s >= self.settings.max_session_seconds:
            return "max_session_seconds"
        if self.cost_inr >= self.settings.max_session_cost_inr:
            return "max_session_cost_inr"
        if GLOBAL_SPEND.today >= self.settings.max_daily_cost_inr:
            return "max_daily_cost_inr"
        if GLOBAL_SPEND.total >= self.settings.max_global_cost_inr:
            return "max_global_cost_inr"
        return None

    def snapshot(self) -> dict[str, float]:
        """Counters carried across a session resumption."""
        return {
            "elapsed_s": round(self.elapsed_s, 2),
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "cost_inr": round(self.cost_inr, 6),
        }

    def restore(self, snap: dict[str, float]) -> None:
        """Resume counters so a reconnect can never reset the session caps."""
        self.started = time.monotonic() - float(snap.get("elapsed_s", 0.0))
        self.tokens_in = int(snap.get("tokens_in", 0))
        self.tokens_out = int(snap.get("tokens_out", 0))
        self.cost_inr = float(snap.get("cost_inr", 0.0))


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def ist_day(now: float | None = None) -> str:
    return dt.datetime.fromtimestamp(time.time() if now is None else now, IST).strftime("%Y-%m-%d")


class _GlobalSpend:
    """Process-wide estimated spend: lifetime total and the current IST calendar day.

    `seed_today` folds in what other instances already persisted, so the daily cap holds
    across Cloud Run instances (eventually consistent: persisted at session end).
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def add(self, amount: float) -> None:
        with self._lock:
            self._roll()
            self.total += amount
            self._today += amount

    def _roll(self) -> None:
        day = ist_day()
        if day != self.day:
            self.day, self._today = day, 0.0

    @property
    def today(self) -> float:
        with self._lock:
            self._roll()
            return self._today

    def seed_today(self, persisted: float) -> None:
        with self._lock:
            self._roll()
            self._today = max(self._today, persisted)

    def reset(self) -> None:
        with self._lock:
            self.total, self._today, self.day = 0.0, 0.0, ist_day()


GLOBAL_SPEND = _GlobalSpend()
