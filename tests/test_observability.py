"""Structured JSON logging, PII scrubbing in logs and the metrics registry."""

from __future__ import annotations

import json
import logging

from backend.observability import (
    JsonFormatter,
    Metrics,
    configure_logging,
    get_logger,
    request_id_var,
    session_id_var,
)


def test_json_formatter_scrubs_and_tags() -> None:
    request_id_var.set("req-1")
    session_id_var.set("sess-1")
    record = logging.LogRecord(
        "nivesh.tools", logging.WARNING, __file__, 1, "call 98765 43210", None, None
    )
    record.component = "tools"
    record.latency_ms = 12.5
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record.exc_info = sys.exc_info()
    line = json.loads(JsonFormatter().format(record))
    assert line["severity"] == "WARNING"
    assert "98765" not in line["message"]
    assert line["request_id"] == "req-1" and line["session_id"] == "sess-1"
    assert line["latency_ms"] == 12.5


def test_configure_logging_and_adapter() -> None:
    configure_logging("DEBUG")
    log = get_logger("unit")
    log.info("hello")
    assert logging.getLogger("httpx").level == logging.WARNING
    configure_logging("WARNING")


def test_metrics_registry() -> None:
    m = Metrics(sample_size=4)
    m.inc("guardrail_triggers_total", rule="prompt_injection")
    m.inc("guardrail_triggers_total", rule="prompt_injection")
    m.gauge_add("active_ws_sessions", 2)
    for v in (10, 20, 30, 40, 50, 60):
        m.observe("whisper_ttft_ms", v)
    assert m.counter_value("guardrail_triggers_total", rule="prompt_injection") == 2
    summary = m.summary("whisper_ttft_ms")["all"]
    assert summary["count"] == 6 and summary["p95"] >= summary["p50"]
    data = m.as_json()
    assert data["gauges"]["active_ws_sessions"] == 2
    prom = m.as_prometheus()
    assert 'nivesh_guardrail_triggers_total{rule="prompt_injection"} 2.0' in prom
    assert "nivesh_whisper_ttft_ms_count 6" in prom
    assert 'nivesh_whisper_ttft_ms{quantile="0.95"}' in prom
    m.reset()
    assert m.counter_value("guardrail_triggers_total", rule="prompt_injection") == 0
