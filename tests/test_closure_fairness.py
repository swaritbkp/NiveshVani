"""Milestone 1: closure engine, fairness views, distributor controls, per-session Zero-PII."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend import closure_engine as ce
from backend.audit_packet import SESSION_AUDIT, audit_open, session_audit
from backend.canvas_cards import CanvasCardEvent, ClientSafeView, DistributorView
from backend.canvas_session import CanvasState
from backend.client_summary import plan_from_record, render_client_summary
from backend.fairness_views import (
    FAIRNESS_NOTE,
    binding_risk_line,
    fd_real_line,
    trust_banner,
    with_trace,
)
from backend.name_guard import find_blocked, is_clean
from backend.pii_vault import AUDIT_SCOPE, SessionVault, assert_zero_pii_outbound
from backend.prompt_cards import WHISPER_MAX_WORDS
from backend.session_controls import REGISTRY, Feedback, controls_for, whisper_allowed
from backend.what_if import WhatIfRequest, what_if
from tests.conftest import ORIGIN
from tests.test_ws import next_event, of, run

SEED = {
    "goal_amount_today_inr": 800_000,
    "years": 5,
    "inflation_pct": 8.0,
    "monthly_sip_inr": 5_000,
    "step_up_pct": 0.0,
    "expected_cagr_pct": 12.0,
    "existing_earmarked_inr": 0,
}
GOAL = {"type": "text_cue", "text": "Beti di padhai layi 5 saal baad 8 lakh chahide ne."}
FD = {"type": "text_cue", "text": "FD hi theek hai ji."}


@pytest.mark.parametrize(
    ("text", "kind", "amount"),
    [
        ("Theek hai ji", "agree", None),
        ("5000 ho jayega", "amount_ok", 5000),
        ("Haan, shuru kar sakte hain", "start_today", None),
        ("Step-up better hai", "step_up_ok", None),
        ("Aaj start karein", "start_today", None),
    ],
)
def test_buying_signals(text: str, kind: str, amount: int | None) -> None:
    signal = ce.detect_buying_signal(text)
    assert signal is not None and signal.kind == kind and signal.amount_inr == amount


def test_hesitation_is_never_readiness() -> None:
    for text in ("FD hi theek hai", "Abhi nahi, baad mein", "Darr lagda hai", ""):
        assert ce.detect_buying_signal(text) is None
    assert ce.detect_buying_signal("Theek hai ji", objection_resolved=True).kind == "stall_recovery"
    assert ce.stated_amount("3,000 di thaan 2,500 di SIP, 5 tarikh") == 2500


def test_micro_commitment_bridge_and_plan() -> None:
    bridge = ce.micro_commitment_bridge(SEED, 5_000)
    flat = what_if(WhatIfRequest(**{**SEED, "step_up_pct": 10.0}))
    assert bridge["required_flat_sip_inr"] == flat["required_flat_sip_inr"]
    assert bridge["starter_sip_inr"] == 5_000 and bridge["step_up_pct"] == 10
    assert (
        ce.micro_commitment_bridge(SEED, None)["starter_sip_inr"] == bridge["full_step_up_sip_inr"]
    )
    plan = ce.build_plan("Education", bridge, nominee_ok=False)
    assert plan["first_action_today"].startswith("Add nominee")
    card = ce.closure_card(plan, bridge["seed"], "pa")
    assert card.client_view_eligible and card.card_type == "closure_plan"
    labels = [b.label for b in card.client_safe_view.bars_or_points]
    assert labels == [
        "Agreed goal",
        "Starter SIP + yearly step-up",
        "First action today",
        "Next review",
    ]
    line = ce.WHISPER.format(amount="5,000", step=10)
    assert len(line.split()) <= WHISPER_MAX_WORDS and "guarant" not in line.lower()


def _card(card_type: Any = "empathy_battlecard", citations: list[str] | None = None):
    return CanvasCardEvent(
        card_id="x",
        card_type=card_type,
        client_view_eligible=True,
        citations=citations or ["PB-OBJ-FD-01"],
        distributor_view=DistributorView(headline="h"),
        client_safe_view=ClientSafeView(title_en="t", title_local="t", visual_type="key_points"),
    )


def test_trace_fd_and_risk_and_fairness() -> None:
    state = CanvasState(risk="Conservative", capacity="Moderate", tolerance="Conservative")
    state.tax_slab, state.goal = 30, {"goal": "Education"}
    trace = with_trace(_card(), state).client_safe_view.evaluation_trace
    assert trace is not None and trace["fairness_note"] == FAIRNESS_NOTE
    assert "4.9%" in trace["formula"] and "−2.87%" in trace["formula"]
    assert trace["binding_risk"].endswith("= Conservative") and trace["doc_id"] == "PB-OBJ-FD-01"
    assert trace["ruled_out"]
    goal = _card("goal_math").model_copy(update={"what_if_seed": SEED})
    assert "₹11,75,462" in with_trace(goal, state).client_safe_view.evaluation_trace["result"]
    ic = with_trace(_card(citations=["IC-SME-01", "CFP-ALLOC-01"]), state)
    assert ic.client_safe_view.evaluation_trace["doc_id"] == "CFP-ALLOC-01"
    private = _card().model_copy(update={"client_view_eligible": False})
    assert with_trace(private, state).client_safe_view.evaluation_trace is None
    assert binding_risk_line("", "", "Moderate").endswith("Moderate")
    assert fd_real_line(20, 8)[2] == -2.22
    assert set(trust_banner("pa")) == {"en", "local", "roman"}
    assert "AI ਸੇਵਾ" in trust_banner("pa")["local"] and "AI सेवा" in trust_banner("hi")["local"]
    assert "never reach any AI service" in trust_banner("pa")["en"]
    assert all(
        "device" not in v and "ਡਿਵਾਈਸ" not in v and "डिवाइस" not in v
        for v in [*trust_banner("pa").values(), *trust_banner("hi").values()]
    )


def test_what_if_tax_slab_and_funded_ratio(client: TestClient) -> None:
    r30 = client.post("/api/wealth/what-if", json={**SEED, "tax_slab_pct": 30}).json()
    r20 = client.post("/api/wealth/what-if", json={**SEED, "tax_slab_pct": 20}).json()
    assert r30["fd"]["fd_post_tax_pct"] == 4.9 and r30["fd"]["fd_real_return_pct"] == -2.87
    assert r20["fd"]["fd_real_return_pct"] == -2.22 and r30["funded_ratio"] > 0
    assert client.post("/api/wealth/what-if", json={**SEED, "tax_slab_pct": 15}).status_code == 422


def test_live_closure_card_whisper_and_traces(client: TestClient) -> None:
    ev = run(client, [GOAL, FD, {"type": "text_cue", "text": "Theek hai ji, 5000 ho jayega"}])
    cards = {c["card_id"]: c for c in of(ev, "canvas_card")}
    assert "closure_plan" in cards and cards["closure_plan"]["client_view_eligible"]
    assert any(w["trigger"] == "buying_signal" for w in of(ev, "whisper"))
    for card in cards.values():
        if card["client_view_eligible"]:
            assert card["client_safe_view"]["evaluation_trace"]["fairness_note"] == FAIRNESS_NOTE


def _session_id(ws: Any) -> str:
    while True:
        ev = next_event(ws)
        if ev["type"] == "session":
            return str(ev["session_id"])


def test_controls_silent_skip_and_capture(client: TestClient) -> None:
    url = "/ws/live?client_id=C001&lang=pa&consent=granted"
    with client.websocket_connect(url, headers=ORIGIN) as ws:
        sid = _session_id(ws)
        api = f"/api/session/{sid}/controls"
        assert client.post(api, json={"intensity": "silent"}).json()["intensity"] == "silent"
        ws.send_json(GOAL)
        note = "Ring 98765 43210 or mail a@b.co"
        ws.send_json({"type": "controls", "capture": {"chip": "flag_nominee", "note": note}})
        ws.send_json({"type": "controls", "capture": {"chip": "ready_to_lock"}})
        ws.send_json({"type": "end"})
        ev = []
        while not ev or ev[-1]["type"] != "session_end":
            ev.append(next_event(ws))
    assert not [w for w in of(ev, "whisper") if w["text"]]  # silent: cards only
    assert of(ev, "canvas_card") and of(ev, "ready_to_close")
    ack = next(a for a in of(ev, "capture_ack") if a["chip"] == "flag_nominee")
    assert "98765" not in ack["note"] and "a@b.co" not in ack["note"]
    assert client.post(api, json={"capture": {"chip": "ready_to_lock"}}).status_code == 409
    assert client.post(api, json={"intensity": "loud"}).status_code == 422


def test_skip_mutes_trigger_for_next_turn() -> None:
    REGISTRY.clear()

    ctx: Any = SimpleNamespace(session_id="skiptest01", transcript=[{"speaker": "client"}])
    from backend.session_controls import apply_feedback

    apply_feedback(ctx, Feedback(trigger="objection_heard", verdict="skip"))
    ctx.transcript.append({"speaker": "client"})
    assert not whisper_allowed(ctx, "objection_heard") and whisper_allowed(ctx, "readback")
    ctx.transcript.append({"speaker": "client"})
    assert whisper_allowed(ctx, "objection_heard")
    assert not whisper_allowed(ctx, "active_step")
    controls_for("skiptest01").intensity = "active"
    assert whisper_allowed(ctx, "active_step")


def test_per_session_outbound_counts_do_not_mix() -> None:
    SESSION_AUDIT.clear()
    a, b = SessionVault(), SessionVault()
    audit_open("sessionAAAA01", True, a)
    audit_open("sessionBBBB01", True, b)
    token = AUDIT_SCOPE.set(a)
    for _ in range(3):
        assert_zero_pii_outbound("hello", boundary="test")
    AUDIT_SCOPE.reset(token)
    assert_zero_pii_outbound("PAN ABCDE1234F", boundary="test", session_vault=b)
    ca, cb = session_audit("sessionAAAA01")["counters"], session_audit("sessionBBBB01")["counters"]
    assert ca["outbound_api_calls_checked"] == 3 and cb["outbound_api_calls_checked"] == 1
    assert cb["pii_values_blocked"] == 1 and ca["pii_values_blocked"] == 0
    c = SessionVault()
    audit_open("sessionAAAA01", True, c)  # reconnect: a new vault adds to the same session
    assert_zero_pii_outbound("x", boundary="test", session_vault=c)
    assert session_audit("sessionAAAA01")["counters"]["outbound_api_calls_checked"] == 4


def test_client_summary_escaped_with_headers(client: TestClient) -> None:
    evil = "<script>alert(1)</script>"
    page = render_client_summary({"meeting_id": "L1", "goal": evil, "sip_amount_inr": 2500})
    assert "<script>" not in page and "&lt;script&gt;" in page and FAIRNESS_NOTE in page
    assert plan_from_record({"closure_plan": {"starter_sip_inr": 5000}})["starter_sip_inr"] == 5000
    rec = client.get("/api/meetings/L1001/client-summary")
    if rec.status_code == 404:  # seed ids differ by data build; use the first seed record
        mid = next(iter(client.app.state.store._seed_meetings))["meeting_id"]
        rec = client.get(f"/api/meetings/{mid}/client-summary")
    assert rec.status_code == 200
    assert rec.headers["content-security-policy"] == "default-src 'none'; style-src 'unsafe-inline'"
    assert rec.headers["cache-control"] == "no-store" and rec.headers["x-content-type-options"]
    assert client.get("/api/meetings/NOPE/client-summary").status_code == 404


def test_post_meeting_carries_closure_plan(client: TestClient) -> None:
    body = {"client_id": "C001", "sip_amount_inr": 2500, "goal": "Education"}
    draft = client.post("/api/post-meeting", json=body).json()
    plan = draft["closure_plan"]
    assert plan["starter_sip_inr"] == 2500 and plan["step_up_pct"] == 10
    assert all("Next review" in v for v in draft["whatsapp_recap"].values())
    assert draft["audit"]["zero_pii"]["outbound_api_calls_checked"] >= 1


def test_config_exposes_fairness_and_name_guard(client: TestClient) -> None:
    fair = client.get("/api/config").json()["fairness"]
    assert fair["fairness_note"] == FAIRNESS_NOTE and "en" in fair["trust_banner"]
    assert is_clean("Ludhiana SIP review") and find_blocked("Ludhiana SIP review") == []
