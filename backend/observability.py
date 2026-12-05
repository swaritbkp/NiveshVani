"""Structured JSON logging for Cloud Logging and an in-process metrics registry."""

from __future__ import annotations

import json
import logging
import sys
import threading
import time
from collections import defaultdict, deque
from contextvars import ContextVar
from typing import Any

from backend.guardrails import scrub_pii

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
session_id_var: ContextVar[str] = ContextVar("session_id", default="")
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")
turn_id_var: ContextVar[str] = ContextVar("turn_id", default="")
LATENCY_SERIES = (
    "whisper_ttft_ms",
    "tool_latency_ms",
    "barge_in_flush_ms",
    "visual_fastpath_ms",
    "net_rtt_ms",
    "prewarm_ms",
)
WATERFALL = (  # Tab 1 HUD order: stage label, latency series (p50 over every label set)
    ("Net RTT", "net_rtt_ms"),
    ("Model TTFA", "whisper_ttft_ms"),
    ("Tool", "tool_latency_ms"),
    ("FastPath", "visual_fastpath_ms"),
    ("Barge-in Flush", "barge_in_flush_ms"),
)

_SEVERITY = {
    logging.DEBUG: "DEBUG",
    logging.INFO: "INFO",
    logging.WARNING: "WARNING",
    logging.ERROR: "ERROR",
    logging.CRITICAL: "CRITICAL",
}
_EXTRA_KEYS = (
    "component",
    "latency_ms",
    "event_type",
    "tool",
    "status",
    "rule",
    "engine",
    "phase",
    "error",
    "stripped",
    "direction",
    "reason",
)


class JsonFormatter(logging.Formatter):
    """Emit one JSON object per line with Cloud Logging's `severity` field."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "severity": _SEVERITY.get(record.levelno, "DEFAULT"),
            "message": scrub_pii(record.getMessage()),
            "time": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + "Z",
            "logger": record.name,
            "trace_id": trace_id_var.get(),
            "request_id": request_id_var.get(),
            "session_id": session_id_var.get(),
            "turn_id": turn_id_var.get(),
        }
        for key in _EXTRA_KEYS:
            if hasattr(record, key):
                value = getattr(record, key)
                payload[key] = scrub_pii(value) if isinstance(value, str) else value
        if record.exc_info:
            payload["exception"] = scrub_pii(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Route root logging through the JSON formatter on stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for noisy in ("httpx", "httpx2", "httpcore", "google_genai", "google_adk"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(component: str) -> logging.LoggerAdapter[logging.Logger]:
    """Logger that stamps every record with its component name."""
    return logging.LoggerAdapter(logging.getLogger(f"nivesh.{component}"), {"component": component})


def flush_logs() -> None:
    for handler in logging.getLogger().handlers:
        handler.flush()


def _label_str(labels: tuple[tuple[str, str], ...]) -> str:
    if not labels:
        return ""
    return "{" + ",".join(f'{k}="{v}"' for k, v in labels) + "}"


class Metrics:
    """Thread-safe counters, gauges and bounded latency samples."""

    def __init__(self, sample_size: int = 2048) -> None:
        self._lock = threading.Lock()
        self._sample_size = sample_size
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.counters: dict[str, dict[tuple[tuple[str, str], ...], float]] = defaultdict(dict)
            self.gauges: dict[str, float] = defaultdict(float)
            self.samples: dict[str, dict[tuple[tuple[str, str], ...], deque[float]]] = defaultdict(
                dict
            )
            self.counts: dict[str, dict[tuple[tuple[str, str], ...], int]] = defaultdict(dict)

    def inc(self, name: str, value: float = 1.0, **labels: str) -> None:
        key = tuple(sorted(labels.items()))
        with self._lock:
            self.counters[name][key] = self.counters[name].get(key, 0.0) + value

    def gauge_add(self, name: str, delta: float) -> None:
        with self._lock:
            self.gauges[name] += delta

    def observe(self, name: str, value: float, **labels: str) -> None:
        key = tuple(sorted(labels.items()))
        with self._lock:
            bucket = self.samples[name].setdefault(key, deque(maxlen=self._sample_size))
            bucket.append(value)
            self.counts[name][key] = self.counts[name].get(key, 0) + 1

    def counter_value(self, name: str, **labels: str) -> float:
        return self.counters.get(name, {}).get(tuple(sorted(labels.items())), 0.0)

    @staticmethod
    def _pct(values: list[float], pct: float) -> float:
        if not values:
            return 0.0
        ordered = sorted(values)
        idx = min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1)))
        return round(ordered[idx], 2)

    def summary(self, name: str) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        for key, values in self.samples.get(name, {}).items():
            vals = list(values)
            out[_label_str(key) or "all"] = {
                "p50": self._pct(vals, 50),
                "p95": self._pct(vals, 95),
                "count": float(self.counts[name].get(key, len(vals))),
            }
        return out

    def waterfall(self) -> dict[str, float | None]:
        """p50 per stage across all label sets; None until a stage has a sample."""
        out: dict[str, float | None] = {}
        for label, name in WATERFALL:
            vals = [v for series in self.samples.get(name, {}).values() for v in series]
            out[label] = self._pct(vals, 50) if vals else None
        return out

    def as_json(self) -> dict[str, Any]:
        with self._lock:
            counters = {
                name: {(_label_str(k) or "all"): v for k, v in series.items()}
                for name, series in self.counters.items()
            }
            gauges = dict(self.gauges)
        return {
            "counters": counters,
            "gauges": gauges,
            **{name: self.summary(name) for name in LATENCY_SERIES},
            "latency_waterfall": self.waterfall(),
        }

    def as_prometheus(self) -> str:
        lines: list[str] = []
        with self._lock:
            for name, value in sorted(self.gauges.items()):
                lines += [f"# TYPE nivesh_{name} gauge", f"nivesh_{name} {value}"]
            for name, series in sorted(self.counters.items()):
                lines.append(f"# TYPE nivesh_{name} counter")
                lines += [f"nivesh_{name}{_label_str(k)} {v}" for k, v in series.items()]
        for name in LATENCY_SERIES:
            lines.append(f"# TYPE nivesh_{name} summary")
            for key, values in list(self.samples.get(name, {}).items()):
                vals = list(values)
                for q, pct in (("0.5", 50), ("0.95", 95)):
                    labels = tuple(sorted((*key, ("quantile", q))))
                    lines.append(f"nivesh_{name}{_label_str(labels)} {self._pct(vals, pct)}")
                total = self.counts[name].get(key, len(vals))
                lines.append(f"nivesh_{name}_count{_label_str(key)} {total}")
        lines.append("# TYPE nivesh_latency_waterfall_ms gauge")
        for stage, p50 in self.waterfall().items():
            if p50 is not None:
                lines.append(f'nivesh_latency_waterfall_ms{{stage="{stage}"}} {p50}')
        return "\n".join(lines) + "\n"


METRICS = Metrics()
