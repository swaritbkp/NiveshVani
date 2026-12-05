"""Milestone 3: what-if, audit packet, Zero-PII counter snapshot, roman titles, fast-path IC."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.audit_packet import (
    SESSION_AUDIT,
    audit_close,
    audit_open,
    build_audit,
    counter_delta,
    render_audit_packet,
    session_audit,
)
from backend.canvas_ic_cards import ic_card
from backend.canvas_roman import ROMAN, roman_title
from backend.observability import METRICS
from backend.pii_vault import outbound_audit_snapshot
from backend.wealth_math import _step_up_factor, calc_inflation_adjusted_corpus, future_value
from backend.what_if import WhatIfRequest, what_if, what_if_seed
from tests.test_ws import of, run

BODY = {"goal_amount_today_inr": 800_000, "years": 5, "monthly_sip_inr": 8_000}


def test_what_if_math_and_bridge() -> None:
    r = what_if(WhatIfRequest(**BODY, step_up_pct=10, existing_earmarked_inr=300_000))
    expected = round(future_value(300_000, 5, 12) + 8_000 * _step_up_factor(5, 12, 10))
    assert r["projected_corpus_inr"] == expected
    assert r["target_inr"] == calc_inflation_adjusted_corpus(800_000, 5, 8)
    assert r["engine"] == "wealth_math" and r["illustrative"]
    bridge = what_if(WhatIfRequest(**{**BODY, "monthly_sip_inr": 13_000}, step_up_pct=20))
    assert bridge["step_up_bridges_gap"] and "step-up closes the gap" in bridge["note"]
    reach = what_if(WhatIfRequest(**{**BODY, "monthly_sip_inr": 25_000}))
    assert reach["gap_inr"] == 0 and reach["note"] == "This SIP reaches the goal."


def test_what_if_endpoint_bounds(client: TestClient) -> None:
    assert client.post("/api/wealth/what-if", json=BODY).status_code == 200
    for bad in (
        {"expected_cagr_pct": 15},
        {"monthly_sip_inr": -1},
        {"years": 2},
        {"years": 16},
        {"inflation_pct": 11},
        {"step_up_pct": 25},
        {"goal_amount_today_inr": 1_000},
        {"extra": 1},
    ):
        assert client.post("/api/wealth/what-if", json={**BODY, **bad}).status_code == 422


def test_what_if_seed_is_clamped() -> None:
    seed = what_if_seed(
        {"years": 18, "today_cost_inr": 3_000_000, "additional_monthly_sip_inr": 90_000}
    )
    assert seed["years"] == 15 and seed["monthly_sip_inr"] == 25_000
    WhatIfRequest(**seed)  # always inside the request bounds
    low = what_if_seed({"years": 1, "today_cost_inr": 10, "additional_monthly_sip_inr": 0})
    assert low["years"] == 3 and low["goal_amount_today_inr"] == 50_000
    WhatIfRequest(**low)


def test_goal_card_carries_seed(client: TestClient) -> None:
    ev = run(client, [{"type": "text_cue", "text": "Beti di padhai layi 5 saal baad 8 lakh"}])
    goal = next(c for c in of(ev, "canvas_card") if c["card_type"] == "goal_math")
    WhatIfRequest(**goal["what_if_seed"])
    assert all(c["client_safe_view"]["title_roman"].isascii() for c in of(ev, "canvas_card"))


def test_outbound_snapshot_is_read_only() -> None:
    before = outbound_audit_snapshot()
    assert outbound_audit_snapshot() == before
    METRICS.inc("pii_outbound_checks_total", boundary="test")
    assert counter_delta(before, outbound_audit_snapshot())["outbound_api_calls_checked"] == 1


def test_session_audit_lifecycle() -> None:
    SESSION_AUDIT.clear()
    assert session_audit("missing")["consent_granted"] is None
    audit_open("abc123abc123", True)
    first = SESSION_AUDIT["abc123abc123"]["consent_at"]
    audit_open("abc123abc123", False)  # reconnect keeps the original consent
    METRICS.inc("pii_outbound_checks_total", boundary="test")
    live = session_audit("abc123abc123")
    assert live["consent_granted"] is True and live["consent_at"] == first
    assert live["counters"]["outbound_api_calls_checked"] >= 1
    audit_close("abc123abc123")
    assert session_audit("abc123abc123")["session_ended_at"]
    audit_close("nope")  # unknown session: no error


def test_render_escapes_everything() -> None:
    evil = "<script>alert(1)</script>"
    record = {
        "meeting_id": "L1",
        "client_id": "C001",
        "goal": evil,
        "approved_by": '"><img src=x onerror=alert(1)>',
        "audit": build_audit(
            {"corrections": [{"field": "sip", "old": evil, "new": "2", "source": "voice"}]},
            "",
            {"outbound_api_calls_checked": 3},
        ),
    }
    page = render_audit_packet(record)
    assert "<script>" not in page and "<img" not in page
    assert "&lt;script&gt;" in page and "3 outbound calls checked · 0 leaks detected" in page
    bare = render_audit_packet({"meeting_id": "M001"})
    assert "Not recorded" in bare and "None recorded." in bare


def test_audit_packet_end_to_end(client: TestClient) -> None:
    ev = run(client, [{"type": "text_cue", "text": "Beti di padhai layi 8 lakh"}])
    sid = of(ev, "session")[0]["session_id"]
    draft = client.post(
        "/api/post-meeting",
        json={
            "client_id": "C001",
            "session_id": sid,
            "voice_correction_text": "3000 nahi 2500 karo",
        },
    ).json()
    assert draft["audit"]["consent_granted"] is True
    assert draft["audit"]["zero_pii"]["outbound_api_calls_checked"] > 0
    ack = client.post("/api/post-meeting/approve", json={"draft_id": draft["draft_id"]}).json()
    resp = client.get(f"/api/meetings/{ack['record_id']}/audit-packet")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "text/html; charset=utf-8"
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert (
        resp.headers["content-security-policy"] == "default-src 'none'; style-src 'unsafe-inline'"
    )
    assert "3000 → 2500" in resp.text and "Granted" in resp.text
    assert "Gurpreet" not in resp.text
    assert client.get("/api/meetings/NOPE/audit-packet").status_code == 404
    assert client.get("/api/meetings/bad%20id/audit-packet").status_code == 422


def test_roman_titles() -> None:
    assert roman_title("Your goal", "Your goal") == "Your goal"
    assert roman_title("ਅਣਜਾਣ", "Fallback") == "Fallback"
    assert all(v.isascii() for v in ROMAN.values())
    for lang in ("pa", "hi", "en"):
        card = ic_card({"topic": "hygiene"}, lang)
        assert card is not None and card.client_safe_view.title_roman.isascii()


@pytest.mark.parametrize("topic", ["swp", "thematic"])
def test_pending_fast_card_says_verifying(topic: str) -> None:
    card = ic_card({"topic": topic, "pending": True}, "pa")
    assert card is not None and "verifying" in card.distributor_view.headline
    assert card.distributor_view.metrics[0].label == "Verifying"
