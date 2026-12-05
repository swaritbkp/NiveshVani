"""Deterministic wealth engine: math, risk, allocation, benchmark, products, IPS and tools."""

from __future__ import annotations

from typing import Any

import pytest

from backend import wealth_math as wm
from backend.tool_context import SessionContext
from backend.tools import run_tool
from backend.wealth_advisory import (
    benchmark_portfolio_vs_goals,
    compute_asset_allocation,
    compute_risk_profile,
)
from backend.wealth_ips import build_ips_and_review_schedule
from backend.wealth_models import (
    FinancialGoal,
    HouseholdFinancialProfile,
    PortfolioHolding,
)
from backend.wealth_products import evaluate_product_eligibility
from backend.wealth_tools import profile_from_client


def _profile(**over: Any) -> HouseholdFinancialProfile:
    base: dict[str, Any] = {
        "age": 30,
        "annual_income_inr": 2_400_000,
        "monthly_expenses_inr": 60_000,
        "liquid_emergency_inr": 480_000,
        "term_cover_inr": 40_000_000,
        "health_cover_inr": 1_000_000,
        "dependents": 1,
        "risk_tolerance_score": 8,
        "drawdown_comfort_pct": 30,
        "equity_experience_years": 6,
        "goals": [
            FinancialGoal(
                name="Home", today_cost_inr=2_000_000, years=10, current_monthly_sip_inr=15_000
            )
        ],
    }
    return HouseholdFinancialProfile(**{**base, **over})


def test_math_core() -> None:
    assert wm.fmt_inr(1_175_462) == "11,75,462" and wm.fmt_inr(-999) == "-999"
    assert wm.calc_inflation_adjusted_corpus(800_000, 5, 8) == 1_175_462
    assert wm.calc_required_monthly_sip(1_400_000, 15, 12) == 2942
    assert wm.calc_required_monthly_sip(100_000, 5, 8, existing_earmarked_inr=200_000) == 0
    level = wm.calc_required_monthly_sip(1_000_000, 10, 10)
    assert 0 < wm.calc_step_up_sip(1_000_000, 10, 10) < level
    assert wm.calc_step_up_sip(10, 5, 8, existing_earmarked_inr=100) == 0
    assert wm.calc_post_tax_real_return(7, 30, 6) == pytest.approx(-1.04)
    assert wm.required_cagr_pct(100, 5, 200, 0) == 0.0
    assert wm.required_cagr_pct(10**9, 5, 1, 1) == 30.0
    assert 11 < wm.required_cagr_pct(wm.future_value(100_000, 10, 12), 10, 100_000, 0) <= 12.01


def test_gaps_and_projection() -> None:
    gaps = wm.calc_protection_and_liquidity_gaps(50_000, 1_200_000, 100_000, 0, 500_000, 0, 2)
    assert gaps["emergency_gap_inr"] == 200_000 and gaps["term_gap_inr"] == 14_900_000
    assert gaps["has_gap"] and gaps["health_gap_inr"] == 1_000_000
    alone = wm.calc_protection_and_liquidity_gaps(50_000, 1_200_000, 300_000, 0, 0, 500_000, 0)
    assert alone["term_gap_inr"] == 0 and not alone["has_gap"]
    proj = wm.project_portfolio_value(
        [PortfolioHolding(instrument_type="bank_fd", label="FD", current_value_inr=100_000)],
        2,
        {"bank_fd": 10.0},
    )
    assert proj["projected_total_inr"] == 121_000


def test_binding_constraint_scenario() -> None:
    risky = _profile(
        age=38,
        income_stability="business_variable",
        risk_tolerance_score=9,
        drawdown_comfort_pct=40,
        liquid_emergency_inr=60_000,
        monthly_emi_inr=120_000,
        goals=[FinancialGoal(name="Shop", today_cost_inr=500_000, years=2)],
    )
    r = compute_risk_profile(risky)
    assert r.tolerance in ("Growth", "Aggressive")
    assert r.effective == "Conservative" and r.binding_constraint == "capacity"
    assert len(r.capacity_caps) == 3 and r.risk_required_exceeds_effective
    assert "30%+" in r.recommendations[0]


def test_comfortable_profile_not_flagged() -> None:
    r = compute_risk_profile(_profile())
    assert r.effective in ("Growth", "Aggressive") and not r.risk_required_exceeds_effective
    short = compute_risk_profile(
        _profile(goals=[FinancialGoal(name="x", today_cost_inr=1, years=0.5)])
    )
    assert short.capacity == "Conservative"


@pytest.mark.parametrize(
    ("years", "bucket", "equity"),
    [(0.5, "<1y", 0), (2, "1-3y", 15), (4, "3-5y", 40), (10, "5-7y+", 70)],
)
def test_allocation_by_horizon(years: float, bucket: str, equity: float) -> None:
    plan = compute_asset_allocation("Aggressive", years)
    bands = {b.asset_class: b for b in plan.bands}
    assert plan.horizon_bucket == bucket and bands["equity"].target_pct == equity
    assert sum(b.target_pct for b in plan.bands) == 100
    assert bands["debt"].max_pct - bands["debt"].target_pct == 5
    assert len(plan.glide_path) == (2 if years > 7 else 3)


def test_benchmark_gurpreet(store_client: dict[str, Any]) -> None:
    report = benchmark_portfolio_vs_goals(profile_from_client(store_client))
    edu = report.goals[0]
    assert edu.inflation_adjusted_target_inr == 1_175_462
    assert 0 < edu.funded_ratio_pct < 100 and edu.shortfall_inr > 0
    assert 0 < edu.step_up_10pct_sip_inr < edu.additional_monthly_sip_inr
    assert any("DICGC" in f for f in report.concentration_flags)
    assert any("Nominee" in f for f in report.concentration_flags)
    assert any("unlisted" in f for f in report.concentration_flags)
    assert report.drift_pct["debt"] > 5 and report.protection_flags


@pytest.fixture
def store_client() -> dict[str, Any]:
    import json

    from backend.config import DATA_DIR

    return json.loads((DATA_DIR / "clients.json").read_text())[0]


@pytest.mark.parametrize(
    ("args", "status", "eligible"),
    [
        (("sif", 600_000, 5, "Moderate", False), "blocked", False),
        (("sif", 1_000_000, 5, "Moderate", False), "eligible", True),
        (("sif", 300_000, 5, "Moderate", True), "eligible", True),
        (("sif", 1_000_000, 2, "Moderate", False), "caution", True),
        (("pms", 4_000_000, 7, "Growth", False), "blocked", False),
        (("pms", 5_000_000, 7, "Growth", False), "escalate", True),
        (("aif", 5_000_000, 7, "Growth", False), "blocked", False),
        (("aif", 5_000_000, 7, "Growth", True), "escalate", True),
        (("corporate_bond", 200_000, 3, "Conservative", False), "caution", True),
        (("corporate_bond", 200_000, 3, "Growth", False), "eligible", True),
        (("bank_fd", 900_000, 1, "Conservative", False), "eligible", True),
        (("mutual_fund", 50_000, 2, "Moderate", False), "caution", True),
        (("mutual_fund", 50_000, 8, "Growth", False), "eligible", True),
    ],
)
def test_product_eligibility(args: tuple[Any, ...], status: str, eligible: bool) -> None:
    result = evaluate_product_eligibility(*args)
    assert (result.status, result.eligible) == (status, eligible)
    assert result.doc_ids


def test_product_details() -> None:
    sif = evaluate_product_eligibility("sif", 1_200_000, 5, "Moderate")
    assert any("15 working days" in n for n in sif.risk_notes)
    assert any("Risk-band" in n for n in sif.risk_notes)
    aif = evaluate_product_eligibility("aif", 2_00_00_000, 7, "Growth")
    assert any("₹5Cr" in r for r in aif.reasons) and aif.escalation_required
    fd = evaluate_product_eligibility("bank_fd", 900_000, 1, "Conservative")
    assert any("DICGC" in r for r in fd.reasons)
    mf = evaluate_product_eligibility("mutual_fund", 50_000, 8, "Growth")
    assert any("STCG 20%" in t for t in mf.tax_notes)
    with pytest.raises(ValueError):
        evaluate_product_eligibility("crypto", 1, 1, "Moderate")  # type: ignore[arg-type]


def test_ips_and_schedule(store_client: dict[str, Any]) -> None:
    ips, schedule = build_ips_and_review_schedule(profile_from_client(store_client), "ARN-1", "E1")
    assert ips.drift_band_pct == 5 and ips.ranked_goals[0]["rank"] == 1
    assert "not a SEBI-registered Investment Adviser" in ips.distributor_disclosure
    assert "CFP-IPS-01" in ips.doc_ids and "SEBI-BOUND-01" in ips.doc_ids
    assert any("MISSING" in p for p in ips.prerequisites)
    assert [i.cadence for i in schedule.items] == ["Quarterly", "Semi-annual", "Annual"]
    assert len(schedule.life_event_triggers) == 5 and schedule.pre_goal_reviews


async def test_wealth_tools(ctx: SessionContext) -> None:
    bench = await run_tool(ctx, "benchmark_client_portfolio", {"client_id": "C001"})
    assert bench["status"] == "ok" and bench["benchmark"]["goals"]
    override = [{"name": "Wedding", "today_cost_inr": 1_000_000, "years": 6}]
    custom = await run_tool(
        ctx, "benchmark_client_portfolio", {"client_id": "C001", "goals_override": override}
    )
    assert custom["benchmark"]["goals"][0]["goal"] == "Wedding"
    elig = await run_tool(
        ctx,
        "check_product_eligibility",
        {
            "product_type": "sif",
            "proposed_amount_inr": 600_000,
            "horizon_years": 5,
            "risk_profile": "Moderate",
        },
    )
    assert elig["record_status"] == "blocked" and elig["status"] == "ok"
    bad = await run_tool(
        ctx,
        "check_product_eligibility",
        {
            "product_type": "crypto",
            "proposed_amount_inr": 1,
            "horizon_years": 1,
            "risk_profile": "x",
        },
    )
    assert bad["status"] == "error"
    ips = await run_tool(ctx, "generate_ips_and_review_plan", {"client_id": "C001"})
    assert ips["ips"]["client_ref"] == "CLIENT_REF" and "Gurpreet" not in str(ips)
    other = await run_tool(ctx, "generate_ips_and_review_plan", {"client_id": "C002"})
    assert other["status"] == "error"


async def test_wealth_tool_errors(ctx: SessionContext) -> None:
    ctx.client_id = "C001"
    bad = await run_tool(
        ctx, "benchmark_client_portfolio", {"client_id": "C001", "goals_override": [{"x": 1}]}
    )
    assert bad["status"] == "error" and "incomplete" in bad["message"]
    missing = await run_tool(ctx, "generate_ips_and_review_plan", {"client_id": "C999"})
    assert missing["status"] == "error"
