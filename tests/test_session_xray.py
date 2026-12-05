"""Session X-Ray: counts only, live and after the session ends, never content."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from backend.session_xray import XRAY_FIELDS, knowledge_engine
from tests.conftest import ORIGIN
from tests.test_ws import next_event

GOAL = {"type": "text_cue", "text": "Beti di padhai layi 5 saal baad 8 lakh chahide ne."}


def _until(ws: Any, kind: str) -> dict[str, Any]:
    while True:
        ev = next_event(ws)
        if ev["type"] == kind:
            return ev


def test_xray_live_then_ended(client: TestClient) -> None:
    client.post("/api/session/prewarm", json={"client_id": "C001"})
    url = "/ws/live?client_id=C001&lang=pa&consent=granted"
    with client.websocket_connect(url, headers=ORIGIN) as ws:
        sid = str(_until(ws, "session")["session_id"])
        ws.send_json(GOAL)
        _until(ws, "canvas_card")
        live = client.get(f"/api/session/{sid}/xray").json()
        assert live["live"] is True and set(XRAY_FIELDS) <= set(live)
        assert live["prewarm_hit"] is True and live["knowledge_engine"] == "local_bm25"
        assert isinstance(live["turn_generation_id"], int)
        assert live["outbound_pii_leaks_detected"] == 0
        assert live["copilot_mode"] in {"silent", "balanced", "active"}
        assert isinstance(live["estimated_cost_inr"], float)
        assert "Gurpreet" not in json.dumps(live)
        ws.send_json({"type": "end"})
        _until(ws, "session_end")
    ended = client.get(f"/api/session/{sid}/xray").json()
    assert ended["live"] is False and ended["outbound_pii_leaks_detected"] == 0
    assert client.get("/api/session/nope-0/xray").status_code == 404
    assert client.get("/api/session/bad%20id/xray").status_code == 422


def test_knowledge_engine_labels() -> None:
    assert knowledge_engine(SimpleNamespace(remote=None)) == "local_bm25"
    open_breaker = SimpleNamespace(remote=object(), breaker=SimpleNamespace(opened_at=1.0))
    assert knowledge_engine(open_breaker) == "local_bm25_fallback"
    closed = SimpleNamespace(remote=object(), breaker=SimpleNamespace(opened_at=None))
    assert knowledge_engine(closed) == "vertex_ai_search"
