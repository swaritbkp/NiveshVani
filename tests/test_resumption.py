"""Session resumption, the daily spend ledger, readiness and bilingual subtitles."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend import resumption
from backend.budget import GLOBAL_SPEND, ist_day
from backend.security import SessionBudget
from backend.session import SessionRuntime
from tests.conftest import ORIGIN, FakeWS, build_app, make_settings, next_event


async def test_resumption_roundtrip(ctx) -> None:  # type: ignore[no-untyped-def]
    rt = SessionRuntime(FakeWS(), ctx, SessionBudget(ctx.settings), consent=True)  # type: ignore[arg-type]
    ctx.session_id = "abcdef012345"
    ctx.ui_state.update(spin_stage="N", need_found="Education")
    rt.phase, rt.resumption_handle = "OBJECTION_COACHING", "h-1"
    rt.budget.add_usage(1000, 100)
    await resumption.save(ctx.store, rt)
    state = await resumption.load(ctx.store, "abcdef012345", "C001")
    assert state is not None
    assert await resumption.load(ctx.store, "abcdef012345", "C002") is None
    assert await resumption.load(ctx.store, "not-an-id", "C001") is None
    fresh = SessionRuntime(
        FakeWS(), dataclasses.replace(ctx, ui_state={}), SessionBudget(ctx.settings), True
    )  # type: ignore[arg-type]
    resumption.restore(fresh, state)
    assert fresh.ctx.ui_state["spin_stage"] == "N" and fresh.phase == "OBJECTION_COACHING"
    assert fresh.budget.cost_inr == pytest.approx(rt.budget.cost_inr)
    state["expires_at"] = 0
    await ctx.store.kv_put(resumption.SESSIONS, "abcdef012345", state)
    assert await resumption.load(ctx.store, "abcdef012345", "C001") is None


async def test_spend_ledger_persists_and_seeds(ctx) -> None:  # type: ignore[no-untyped-def]
    rt = SessionRuntime(FakeWS(), ctx, SessionBudget(ctx.settings), consent=True)  # type: ignore[arg-type]
    rt.budget.add_usage(10_000, 1_000)
    await resumption.record_spend(ctx.store, rt)
    await resumption.record_spend(ctx.store, rt)  # nothing new: no double count
    row = await ctx.store.kv_get(resumption.SPEND, ist_day())
    assert row["cost_inr"] == pytest.approx(rt.budget.cost_inr)
    GLOBAL_SPEND.reset()
    await resumption.seed_spend(ctx.store)
    assert GLOBAL_SPEND.today == pytest.approx(rt.budget.cost_inr)


def test_ws_reconnect_restores_stage_and_cost(client: TestClient) -> None:
    base = "/ws/live?client_id=C001&lang=pa&consent=granted"
    with client.websocket_connect(base, headers=ORIGIN) as ws:
        ws.send_json({"type": "sim_beat", "beat": 2})
        events: list[dict[str, Any]] = []
        while not any(e["type"] == "usage" for e in events):
            events.append(next_event(ws))
        session_id = next(e["session_id"] for e in events if e["type"] == "session")
        cost = [e for e in events if e["type"] == "usage"][-1]["cost_inr_session"]
    url = f"{base}&resume_session={session_id}"
    with client.websocket_connect(url, headers=ORIGIN) as ws:
        first = [next_event(ws) for _ in range(2)]
        session = next(e for e in first if e["type"] == "session")
    assert session["session_id"] == session_id and session["resumed"] is True
    assert session["spin_stage"] == "OBJECTION" and session["cost_inr_session"] == cost


def test_readyz_reports_daily_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = make_settings(monkeypatch, MAX_DAILY_COST_INR="0.5")
    with TestClient(build_app(settings)) as c:
        assert c.get("/readyz").json()["daily_budget_ok"] is True
        GLOBAL_SPEND.add(1.0)
        resp = c.get("/readyz")
    assert resp.status_code == 503 and resp.json()["daily_budget_ok"] is False


def test_scripted_beats_carry_english_gloss(client: TestClient) -> None:
    with client.websocket_connect(
        "/ws/live?client_id=C001&lang=pa&consent=granted", headers=ORIGIN
    ) as ws:
        ws.send_json({"type": "sim_beat", "beat": 2})
        events: list[dict[str, Any]] = []
        while not any(e["type"] == "whisper" for e in events):
            events.append(next_event(ws))
    client_line = next(e for e in events if e["type"] == "transcript" and e.get("final"))
    whisper = next(e for e in events if e["type"] == "whisper")
    assert client_line["gloss"].startswith("Look, FD is fine")
    assert whisper["gloss"].startswith("Respect the FD")
    assert any(e.get("prompt_card_id") == "PB-OBJ-FD-01" for e in events)
