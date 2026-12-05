"""ADK agent wiring, session runtime edge cases, shutdown and readiness failure."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend import ws_handler
from backend.branch_insights_adk import InsightsTools, build_agent
from backend.crm_store import LocalJsonStore
from backend.knowledge import KnowledgeService
from backend.post_meeting import parse_voice_correction, suitability
from tests.conftest import build_app


async def test_adk_agent_is_built_with_three_tools(settings) -> None:  # type: ignore[no-untyped-def]
    tools = InsightsTools(await LocalJsonStore().list_meetings(), KnowledgeService(settings))
    agent = build_agent(tools, settings)
    assert agent.name == "branch_insights"
    assert len(agent.tools) == 3
    assert tools.get_coaching_playbook("Something unusual about ELSS lock in")["doc_id"]


def test_voice_correction_and_suitability() -> None:
    assert parse_voice_correction("SIP 2,500 rakho", 3000) == {
        "field": "sip_amount_inr",
        "old": "3000",
        "new": "2500",
    }
    assert parse_voice_correction("theek hai", 3000) is None
    assert suitability("High", "Very High").startswith("OK")
    assert "MISMATCH" in suitability("Conservative", "Very High")


async def test_runtime_after_close_and_send_failures(runtime) -> None:  # type: ignore[no-untyped-def]
    rt, ws = runtime
    assert await rt.whisper("", "no_trigger") is False
    assert await rt.whisper("Guaranteed 18% return milega", "explicit_cue") is False
    rt.closed = True
    await rt.emit({"type": "x"})
    await rt.send_audio(b"\x00")
    assert not [e for e in ws.events if e["type"] == "x"] and not ws.audio

    rt.closed = False

    async def broken(_data):  # type: ignore[no-untyped-def]
        raise RuntimeError("socket gone")

    ws.send_json = broken
    await rt.emit({"type": "y"})
    assert rt.closed
    rt.closed = False
    ws.send_bytes = broken
    await rt.send_audio(b"\x00")
    await rt.drain_audio()
    assert rt.closed


async def test_close_all_notifies_sessions(runtime) -> None:  # type: ignore[no-untyped-def]
    rt, ws = runtime
    ws_handler.ACTIVE.add(rt)
    try:
        assert await ws_handler.close_all("server_shutdown") >= 1
    finally:
        ws_handler.ACTIVE.discard(rt)
    assert ws.of("session_end")[0]["reason"] == "server_shutdown"
    assert ws.closed_code == 1001 or ws.closed_code == 1000


def test_readyz_reports_store_failure(settings, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    app = build_app(settings)

    async def down() -> bool:
        raise ConnectionError("firestore down")

    monkeypatch.setattr(app.state.store, "ping", down)
    with TestClient(app) as c:
        resp = c.get("/readyz")
    assert resp.status_code == 503
    assert resp.json()["crm_store"] is False
