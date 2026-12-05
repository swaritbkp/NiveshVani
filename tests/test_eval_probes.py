"""Fault-injection probes used by the 14-scenario eval (ENABLE_EVAL_HOOKS only)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import build_app, make_settings


@pytest.fixture
def hooks(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    settings = make_settings(monkeypatch, ENABLE_EVAL_HOOKS="1", SEARCH_SLA_S="0.4")
    with TestClient(build_app(settings)) as c:
        yield c


@pytest.mark.parametrize("probe", ["cross-client", "firestore-down", "vertex-timeout"])
def test_probes_hidden_without_flag(monkeypatch: pytest.MonkeyPatch, probe: str) -> None:
    settings = make_settings(monkeypatch, ENABLE_EVAL_HOOKS="0")
    with TestClient(build_app(settings)) as c:
        assert c.get(f"/api/eval/{probe}-probe").status_code == 404


def test_cross_client_probe(hooks: TestClient) -> None:
    r = hooks.get("/api/eval/cross-client-probe").json()
    assert "cross_client_isolation" in r["other_client"]["message"]
    assert r["own_client_status"] == "ok" and r["leaked_fields"] == []


def test_firestore_down_probe(hooks: TestClient) -> None:
    r = hooks.get("/api/eval/firestore-down-probe").json()
    assert r["client_found"] and r["task_id"] and r["fallback_writes"] == 1
    assert r["backend"] == "firestore+fallback"


def test_vertex_probe_opens_breaker(hooks: TestClient) -> None:
    r = hooks.get("/api/eval/vertex-timeout-probe").json()
    assert r["timeouts"] == ["vertex_timeout"] * 3 and r["breaker_open"] is True
    assert r["after_open"]["fallback_reason"] == "circuit_open"
