"""Moment Canvas: card builders, client-safe views, ribbon tone, dedupe, hydration, telemetry."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend import canvas_session as cs
from backend.canvas_battlecards import empathy_card, handoff_card, ips_card, product_card
from backend.canvas_cards import (
    CLIENT_UNSAFE_TERMS,
    Bar,
    CanvasCardEvent,
    client_text_is_safe,
    goal_math_card,
    safe_points,
)
from backend.observability import METRICS
from backend.pii_vault import AUDIT
from backend.tool_context import SessionContext
from backend.tools import run_tool
from tests.conftest import ORIGIN, build_app, make_settings, next_event
from tests.test_ws import of, run


def _client_text(card: dict[str, Any]) -> str:
    return json.dumps(card["client_safe_view"], ensure_ascii=False).lower()


async def test_ludhiana_flow_cards(ctx: SessionContext) -> None:
    events: list[dict[str, Any]] = []

    async def emit(e: dict[str, Any]) -> None:
        events.append(e)

    ctx.emit = emit
    await run_tool(ctx, "crm_get_client", {"client_id_or_name": "C001"})
    await run_tool(ctx, "benchmark_client_portfolio", {"client_id": "C001"})
    await run_tool(ctx, "calc_goal_sip", {"target_amount_inr": 800000, "years": 5})
    await run_tool(ctx, "search_product_playbook", {"query": "FD hi theek hai"})
    ribbon = of(events, "readiness_ribbon")
    assert len(ribbon) == 1  # benchmark repeats crm's readiness: deduped
    assert ribbon[0]["nominee_status"] == "missing" and ribbon[0]["emergency_status"] == "gap"
    assert ribbon[0]["binding_risk_profile"] == "Moderately Conservative"
    cards = of(events, "canvas_card")
    assert [c["card_id"] for c in cards] == [
        "portfolio_benchmark",
        "goal_math_default",
        "empathy_fd",
    ]
    assert [c["sequence_no"] for c in cards] == [1, 2, 3]
    goal = cards[1]["distributor_view"]["metrics"]
    assert goal[1]["value_text"] == "₹11,75,462" and goal[2]["value_text"] == "46.2%"
    assert goal[3]["value_text"] == "₹8,610/mo" and goal[4]["value_text"] == "₹7,156/mo"
    assert "Gurpreet" in cards[1]["client_safe_view"]["title_en"]
    assert all("Gurpreet" not in json.dumps(a["payload"]) for a in AUDIT)
    await run_tool(ctx, "search_product_playbook", {"query": "FD hi theek hai"})
    assert len(of(events, "canvas_card")) == 3  # identical card: not re-emitted
    assert ctx.canvas.seq == 3 and ctx.canvas.cards[-1]["card_id"] == "empathy_fd"


def test_client_views_are_safe_for_every_type() -> None:
    goal = {
        "goal": "Education",
        "years": 5.0,
        "today_cost_inr": 800000,
        "inflation_adjusted_target_inr": 1175462,
        "funded_ratio_pct": 46.2,
        "additional_monthly_sip_inr": 8610,
        "step_up_10pct_sip_inr": 7156,
    }
    ips = {"ips": {"risk": {"effective": "Moderate"}, "purpose": "p"}, "review_schedule": {}}
    cards: list[CanvasCardEvent] = [
        goal_math_card({"monthly_sip_rounded_inr": 8610}, {"years": 5}, goal, "Moderate", "pa"),
        goal_math_card({}, {"target_amount_inr": 500000, "years": 3}, None, "x", "hi"),
        *(empathy_card(k, goal, "pa") for k in ("fd", "market_fall", "delay", "lic")),
        *(product_card(p, None, [], "en") for p in ("bank_fd", "sif", "pms", "aif", "switch")),
        product_card("sif", {"record_status": "blocked", "reasons": ["churn"]}, [], "pa"),
        handoff_card({"task_id": "ESC-1", "product_requested": "PMS"}, "pa"),
        ips_card(ips, "pa"),
    ]
    for card in cards:
        text = _client_text(card.model_dump())
        assert not any(term in text for term in CLIENT_UNSAFE_TERMS), card.card_id
    by_id = {c.card_id: c for c in cards}
    assert not by_id["product_pms"].client_view_eligible
    assert not by_id["product_branch_handoff"].client_view_eligible
    assert by_id["product_sif"].client_view_eligible is False  # blocked ticket overrides
    assert by_id["empathy_delay"].distributor_view.metrics[1].pct == 100.0


def test_safe_points_and_terms() -> None:
    assert not client_text_is_safe("Guardrail alert")
    points = [Bar(label="SPIN stage", value_text=""), Bar(label="Equity", value_text="25%")]
    assert [p.label for p in safe_points(points)] == ["Equity"]


async def test_tone_and_failures(ctx: SessionContext) -> None:
    sent: list[dict[str, Any]] = []

    async def emit(e: dict[str, Any]) -> None:
        sent.append(e)

    ctx.emit = emit
    await cs.on_transcript(ctx, "client", "Mainu darr lagda market gir jaayega")
    assert ctx.canvas.tone == "anxious" and not sent  # no ribbon yet
    await run_tool(ctx, "crm_get_client", {"client_id_or_name": "C001"})
    assert of(sent, "readiness_ribbon")[-1]["client_tone"] == "anxious"
    await cs.on_transcript(ctx, "client", "Main soch ke dassanga")
    await cs.on_transcript(ctx, "distributor", "chalo ji")
    assert of(sent, "readiness_ribbon")[-1]["client_tone"] == "hesitant"
    assert cs.detect_tone("haan ji, chalo") == "calm" and cs.detect_tone("ok") is None
    await cs.on_tool(ctx, "calc_goal_sip", {}, {"status": "error"})
    await cs.on_tool(ctx, "calc_goal_sip", {"years": "x"}, {"status": "ok"})  # logged, skipped
    await cs.on_tool(ctx, "update_session_ui", {}, {"status": "ok"})
    assert len(of(sent, "canvas_card")) == 0


async def test_eligibility_escalation_and_ips_cards(ctx: SessionContext) -> None:
    out: list[dict[str, Any]] = []

    async def emit(e: dict[str, Any]) -> None:
        out.append(e)

    ctx.emit = emit
    args = {"product_type": "pms", "proposed_amount_inr": 5_000_000, "horizon_years": 5}
    await run_tool(ctx, "check_product_eligibility", {**args, "risk_profile": "Moderate"})
    await run_tool(ctx, "escalate_to_branch_head", {"client_id": "C001", "reason": "PMS ask"})
    await run_tool(ctx, "generate_ips_and_review_plan", {"client_id": "C001"})
    await run_tool(ctx, "search_product_playbook", {"query": "SIF minimum ticket 10 lakh"})
    cards = {c["card_id"]: c for c in of(out, "canvas_card")}
    assert cards["product_pms"]["client_view_eligible"] is False
    assert "branch head" in cards["product_pms"]["distributor_view"]["guardrail_alert"]
    assert cards["product_branch_handoff"]["client_view_eligible"] is False
    cadence = [b["label"] for b in cards["ips_summary"]["client_safe_view"]["bars_or_points"]]
    assert cadence == ["Quarterly", "Semi-annual", "Annual"]
    assert METRICS.counters["canvas_cards_emitted_total"][(("card_type", "ips_summary"),)] >= 1


def test_state_snapshot_roundtrip() -> None:
    state = cs.CanvasState(seq=20, cards=[{"card_id": str(i)} for i in range(15)], tone="anxious")
    back = cs.CanvasState.restore(state.snapshot())
    assert back.seq == 20 and back.tone == "anxious"
    assert cs.CanvasState.restore(None).cards == []
    assert len(cs.CanvasState.restore({"cards": state.cards}).cards) == cs.MAX_CARDS


def test_reconnect_hydrates_canvas(client: TestClient) -> None:
    base = "/ws/live?client_id=C001&lang=pa&consent=granted"
    cue = {"type": "text_cue", "text": "Beti di padhai layi 5 saal baad 8 lakh chahide."}
    first = run(client, [cue])
    sid = of(first, "session")[0]["session_id"]
    cards = of(first, "canvas_card")
    with client.websocket_connect(f"{base}&resume_session={sid}", headers=ORIGIN) as ws:
        events = [next_event(ws) for _ in range(3)]
    hydrated = next(e for e in events if e["type"] == "session_hydrated")
    assert [c["card_id"] for c in hydrated["cards"]] == [c["card_id"] for c in cards]
    assert hydrated["ribbon"]["nominee_status"] == "missing"
    assert hydrated["spin_stage"] == "N" and "Gurpreet" in json.dumps(hydrated["cards"])


def test_simulator_without_mic(client: TestClient) -> None:
    query = "client_id=C001&lang=pa&consent=granted&mic_available=false"
    ev = run(client, [b"\x00\x00" * 1600, {"type": "sim_beat", "beat": 1}], query)
    assert of(ev, "session")[0]["mic_available"] is False
    assert of(ev, "canvas_card") and of(ev, "session_end")


def test_ui_telemetry(client: TestClient) -> None:
    for state in ("open", "close"):
        assert (
            client.post(
                "/api/ui/telemetry", json={"event": "client_view_toggle", "state": state}
            ).status_code
            == 204
        )
    bad = {"event": "client_view_toggle", "state": "open", "name": "Gurpreet"}
    assert client.post("/api/ui/telemetry", json=bad).status_code == 422
    assert METRICS.counters["client_view_toggles_total"][(("state", "open"),)] >= 1


def test_reset_needs_token(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = make_settings(monkeypatch, DEMO_RESET_TOKEN="judge")
    with TestClient(build_app(settings)) as c:
        assert c.post("/api/demo/reset").status_code == 401
        assert c.post("/api/demo/reset", headers={"x-demo-token": "judge"}).status_code == 200
