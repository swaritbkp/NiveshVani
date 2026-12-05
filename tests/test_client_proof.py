"""Client-proof maths, the allocation drift trace and the Beat [1] goal alignment."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.canvas_cards import Bar, CanvasCardEvent, ClientSafeView, DistributorView
from backend.client_proof import (
    ClientProofRequest,
    calc_cost_of_waiting,
    calc_market_dip_stress_test,
    client_proof,
    dip_nav_path,
    waiting_summary,
)
from backend.fairness_views import build_trace, with_trace
from backend.main import create_app

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from eval_data_audit import beat1_alignment

GOAL = {"goal_amount_today_inr": 800_000, "years": 5, "inflation_pct": 8, "expected_cagr_pct": 12}


def test_cost_of_waiting_for_the_8_lakh_goal() -> None:
    wait = calc_cost_of_waiting(800_000, 5, 8, 12)
    assert wait["inflation_adjusted_target_inr"] == 1_175_462
    assert (wait["sip_start_now_inr"], wait["sip_after_delay_inr"]) == (14_494, 19_266)
    assert wait["extra_monthly_sip_inr"] == 4_772 and wait["extra_total_outlay_inr"] == 55_128
    assert "₹4,772/month" in wait["line"] and "guarant" not in wait["line"]
    assert wait["note"] == ""


def test_cost_of_waiting_edges() -> None:
    short = calc_cost_of_waiting(300_000, 1, 6, 12, delay_months=12)
    assert short["delay_months_applied"] == 6 and "liquid" in short["note"]
    covered = calc_cost_of_waiting(100_000, 5, 6, 12, existing_earmarked_inr=500_000)
    assert covered["sip_start_now_inr"] == covered["sip_after_delay_inr"] == 0
    assert covered["line"].startswith("Your earmarked savings")


def test_dip_path_falls_and_recovers() -> None:
    nav = dip_nav_path(60, 12, 12, 20)
    assert nav[0] == 100 and round(nav[18] / nav[12], 4) == 0.8
    assert round(nav[42], 6) == round(nav[12], 6)  # back to the pre-dip level 24 months later
    assert nav[60] > nav[42]


def test_market_dip_stress_test() -> None:
    out = calc_market_dip_stress_test(5_000, 5, 10, 12)
    assert out["steady_corpus_inr"] == 484_590 and out["stress_corpus_inr"] == 428_909
    assert out["dip_trough_drawdown_pct"] == -20.1
    assert out["extra_units_bought_in_dip_pct"] == 28.4
    assert out["glide_path_protected_months"] == 18 and out["dip_year_applied"] == 2
    assert "Illustrative" in out["note"]
    assert calc_market_dip_stress_test(5_000, 1, 0, 12, dip_year=4)["dip_year_applied"] == 1


def test_client_proof_defaults_sip_and_endpoint_bounds() -> None:
    out = client_proof(ClientProofRequest(**GOAL))
    assert out["market_dip_stress_test"]["monthly_sip_inr"] == 14_494
    client = TestClient(create_app())
    ok = client.post("/api/wealth/client-proof", json={**GOAL, "monthly_sip_inr": 5000})
    assert ok.status_code == 200 and ok.json()["cost_of_waiting"]["extra_monthly_sip_inr"] == 4772
    for bad in ({"expected_cagr_pct": 14.5}, {"dip_pct": 50}, {"dip_pct": 4}, {"pan": "X"}):
        assert client.post("/api/wealth/client-proof", json={**GOAL, **bad}).status_code == 422


def _bench_card() -> CanvasCardEvent:
    metrics = [
        Bar(label="Equity actual vs target", value_text="", pct=10.0, target_pct=40.0),
        Bar(label="Debt actual vs target", value_text="", pct=80.0, target_pct=45.0),
        Bar(label="Gold actual vs target", value_text="", pct=8.0, target_pct=5.0),
    ]
    return CanvasCardEvent(
        card_id="portfolio_benchmark",
        card_type="portfolio_benchmark",
        client_view_eligible=True,
        citations=["CFP-ALLOC-01"],
        distributor_view=DistributorView(headline="h", metrics=metrics),
        client_safe_view=ClientSafeView(
            title_en="A balanced family mix", title_local="x", visual_type="allocation_bars"
        ),
    )


def test_portfolio_benchmark_trace_is_allocation_drift() -> None:
    state = SimpleNamespace(tax_slab=30, goal=None, capacity="", tolerance="", risk="Moderate")
    trace = build_trace(_bench_card(), state)
    assert trace.doc_id == "CFP-ALLOC-01" and "FD" not in trace.formula + trace.result
    assert trace.inputs[0] == "Equity 10% now vs 40% target"
    assert (
        "±5%" in trace.result and "Equity -30.0%" in trace.result and "Debt +35.0%" in trace.result
    )
    assert "Gold" not in trace.result and "too concentrated" in trace.ruled_out


def test_goal_cards_carry_cost_of_waiting() -> None:
    assert waiting_summary({"years": 5}) is None
    summary = waiting_summary(GOAL)
    assert summary and summary["extra_monthly_sip_inr"] == 4772
    card = _bench_card().model_copy(update={"card_type": "goal_math", "what_if_seed": GOAL})
    state = SimpleNamespace(tax_slab=30, goal=None, capacity="", tolerance="", risk="Moderate")
    out = with_trace(card, state).client_safe_view
    assert out.cost_of_waiting == summary and out.evaluation_trace


@pytest.mark.parametrize("source", ["crm", "mock_beat", "tts_script", "cue_label"])
def test_beat1_matches_crm_goal(source: str) -> None:
    assert beat1_alignment()[source] == (8.0, 5.0)


def test_ic_finding_rows_never_reach_the_client_trace() -> None:
    card = _bench_card()
    finding = Bar(label="Lumpy inflow: STP over 12 months", value_text="", pct=None)
    card.distributor_view.metrics.append(finding)
    state = SimpleNamespace(tax_slab=30, goal=None, capacity="", tolerance="", risk="Moderate")
    trace = build_trace(card, state)
    assert "STP" not in " ".join(trace.inputs) + trace.result
    only_findings = card.model_copy(deep=True)
    only_findings.distributor_view.metrics[:] = [finding]
    assert "STP" not in str(build_trace(only_findings, state).model_dump())


def test_beat4_confirms_the_starter_sip_everywhere() -> None:
    from backend import closure_engine as ce
    from backend.mock_script import BEATS, GLOSS, SIP_CHANGE

    root = Path(__file__).resolve().parents[1]
    tts = (root / "scripts" / "generate_sim_audio.py").read_text()
    html = (root / "frontend" / "index.html").read_text()
    match = SIP_CHANGE.search(BEATS[4])
    assert match and match.groups() == ("8,610", "5,000")
    assert ce.stated_amount(BEATS[4]) == 5000 and "10%" in BEATS[4]
    assert "₹5,000 instead of ₹8,610" in GLOSS[BEATS[4]]
    assert "ਅੱਠ ਹਜ਼ਾਰ ਛੇ ਸੌ ਦਸ ਦੀ ਥਾਂ ਪੰਜ ਹਜ਼ਾਰ ਦੀ SIP" in tts and "ਪੱਚੀ ਸੌ" not in tts
    assert (
        "[4] Confirm (8,610 → 5,000 +10%)" in html
        and "sipAmount: 8610" in (root / "frontend" / "js" / "app.js").read_text()
    )
