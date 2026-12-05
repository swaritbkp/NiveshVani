"""Deterministic risk profiling, asset allocation and portfolio-vs-goal benchmarking.

Risk: capacity (can the household afford a loss?) and tolerance (can the client stomach
one?) are scored separately; the effective profile is the lower of the two. Required risk
(the return the goals need) is compared against it and flagged, never silently raised.
Product eligibility lives in `wealth_products`, the IPS and review cadence in `wealth_ips`.
"""

from __future__ import annotations

from backend.wealth_math import (
    ILLUSTRATIVE_CAGR_PCT,
    calc_inflation_adjusted_corpus,
    calc_required_monthly_sip,
    calc_step_up_sip,
    future_value,
    protection_flags,
    required_cagr_pct,
    sip_future_value,
)
from backend.wealth_models import (
    ASSET_CLASS,
    BASE_MIX,
    CLASSES,
    DICGC_LIMIT_INR,
    DRIFT_BAND_PCT,
    EXPECTED_RETURN_PCT,
    RISK_SCALE,
    AllocationBand,
    AssetAllocationPlan,
    FinancialGoal,
    GoalFunding,
    HouseholdFinancialProfile,
    PortfolioBenchmarkReport,
    RiskLevel,
    RiskProfileResult,
)


def _level(score: int) -> int:
    return sum(score >= cut for cut in (30, 45, 60, 75))


def _pick(value: float, cuts: tuple[float, ...], points: tuple[int, ...]) -> int:
    """points[i] for the first cut that `value` reaches (cuts descending); else the last."""
    return next((p for c, p in zip(cuts, points, strict=False) if value >= c), points[-1])


def _capacity(p: HouseholdFinancialProfile, horizon: float) -> tuple[int, list[str]]:
    monthly_income = max(1.0, p.annual_income_inr / 12)
    months = p.liquid_emergency_inr / max(1.0, p.monthly_expenses_inr)
    dti = p.monthly_emi_inr / monthly_income
    score = _pick(-p.age, (-34, -44, -54, -64), (25, 20, 14, 8, 4))
    score += {"salaried_stable": 20, "business_variable": 12, "retired_pension": 8}.get(
        p.income_stability, 5
    )
    score += _pick(months, (6, 3, 1), (15, 9, 4, 0))
    score += _pick(-dti, (-0.2, -0.35, -0.5), (15, 9, 4, 0))
    score += _pick(-p.dependents, (0, -2), (10, 7, 3))
    score += _pick(horizon, (7, 5, 3, 1), (15, 11, 7, 3, 0))
    caps = [
        label
        for label, hit in (
            ("emergency fund under 3 months", months < 3),
            ("debt-to-income above 50%", dti > 0.5),
            ("shortest essential goal under 3 years", horizon < 3),
        )
        if hit
    ]
    return score, caps


def compute_risk_profile(p: HouseholdFinancialProfile) -> RiskProfileResult:
    """Capacity x tolerance -> effective profile; flag when the goals need more risk."""
    essential = [g for g in p.goals if g.essential] or p.goals
    horizon = min((g.years for g in essential), default=10.0)
    cap_score, caps = _capacity(p, horizon)
    cap_idx = _level(cap_score)
    if caps:  # any hard constraint caps capacity; two or more force Conservative
        cap_idx = min(cap_idx, 1 if len(caps) == 1 else 0)
    if horizon < 1:
        cap_idx = 0
    tol_score = round(
        p.risk_tolerance_score * 6
        + min(p.drawdown_comfort_pct, 50) / 2
        + min(p.equity_experience_years, 5) * 3
    )
    tol_idx = _level(tol_score)
    eff_idx = min(cap_idx, tol_idx)
    req = _required_return(p)
    req_idx = _pick(-req, (-6, -8, -10, -12), (0, 1, 2, 3, 4))
    exceeds = req_idx > eff_idx
    binding = "both" if cap_idx == tol_idx else ("capacity" if cap_idx < tol_idx else "tolerance")
    recs = (
        [
            f"Goals need {'30%+' if req >= 30 else f'about {req:g}%'} a year from today's "
            f"savings and SIPs, more than a {RISK_SCALE[eff_idx]} profile should target. "
            "Do not raise risk to close the gap:",
            "increase the monthly SIP (see additional SIP per goal),",
            "extend the goal horizon where the family can, or",
            "adjust the goal amount, essential goals first.",
        ]
        if exceeds
        else ["Goals are reachable within the effective risk profile at illustrative returns."]
    )
    return RiskProfileResult(
        capacity=RISK_SCALE[cap_idx],
        tolerance=RISK_SCALE[tol_idx],
        effective=RISK_SCALE[eff_idx],
        binding_constraint=binding,
        capacity_score=cap_score,
        tolerance_score=tol_score,
        capacity_caps=caps,
        required_return_pct=req,
        required_level=RISK_SCALE[req_idx],
        risk_required_exceeds_effective=exceeds,
        recommendations=recs,
    )


def _required_return(p: HouseholdFinancialProfile) -> float:
    rates = [
        required_cagr_pct(
            calc_inflation_adjusted_corpus(g.today_cost_inr, g.years, g.inflation_pct),
            g.years,
            _earmarked(p, g),
            g.current_monthly_sip_inr,
        )
        for g in p.goals
    ]
    return max(rates, default=0.0)


def _earmarked(p: HouseholdFinancialProfile, goal: FinancialGoal) -> float:
    tagged = sum(h.current_value_inr for h in p.holdings if h.earmarked_goal == goal.name)
    return goal.earmarked_inr or tagged


def _bucket(years: float) -> str:
    return "<1y" if years < 1 else "1-3y" if years < 3 else "3-5y" if years < 5 else "5-7y+"


def _mix(profile: RiskLevel, bucket: str) -> tuple[float, float, float, float]:
    equity, debt, hybrid, gold = BASE_MIX[profile]
    if bucket == "<1y":
        return (0, 60, 0, 40)
    cap = {"1-3y": 15.0, "3-5y": 40.0}.get(bucket, 100.0)
    if equity > cap:
        debt, equity = debt + equity - cap, cap
    if bucket == "1-3y" and hybrid > 20:
        debt, hybrid = debt + hybrid - 20, 20
    return (equity, debt, hybrid, gold)


def compute_asset_allocation(profile: RiskLevel, horizon_years: float) -> AssetAllocationPlan:
    """Target bands (±5%) by profile and horizon, with an 18-24 month pre-goal glide path."""
    bucket = _bucket(horizon_years)
    mix = _mix(profile, bucket)
    bands = [
        AllocationBand(
            asset_class=cls,
            min_pct=max(0.0, pct - DRIFT_BAND_PCT),
            target_pct=pct,
            max_pct=min(100.0, pct + DRIFT_BAND_PCT) if pct else 0.0,
        )
        for cls, pct in zip(CLASSES, mix, strict=True)
    ]
    rates = (ILLUSTRATIVE_CAGR_PCT["mf_equity"], 7.0, 9.0, 5.0)
    expected = round(sum(w * r for w, r in zip(mix, rates, strict=True)) / 100, 2)
    glide = [
        "24 months before the goal: stop fresh equity; route new SIPs to debt or liquid funds.",
        "18 months before: move equity to short-duration debt in 4-6 monthly tranches (STP).",
        "6 months before: hold the goal amount in liquid funds or FDs; no market risk left.",
    ]
    return AssetAllocationPlan(
        risk_profile=profile,
        horizon_years=horizon_years,
        horizon_bucket=bucket,  # type: ignore[arg-type]
        bands=bands,
        expected_return_pct=expected,
        glide_path=glide if horizon_years <= 7 else [*glide[:1], "Review the glide path yearly."],
    )


def _concentration_flags(p: HouseholdFinancialProfile, total: float) -> list[str]:
    flags: list[str] = []
    safe = sum(
        h.current_value_inr
        for h in p.holdings
        if h.instrument_type in ("bank_fd", "insurance_endowment")
    )
    if total and safe / total > 0.5:
        flags.append(f"FD + endowment are {safe / total:.0%} of the portfolio (concentration).")
    banks: dict[str, float] = {}
    for h in p.holdings:
        if h.instrument_type == "bank_fd":
            banks[h.issuer] = banks.get(h.issuer, 0.0) + h.current_value_inr
    flags += [
        f"FD above DICGC ₹5L cover at {bank or 'one bank'}."
        for bank, v in banks.items()
        if v > DICGC_LIMIT_INR
    ]
    flags += [
        f"{h.label}: {h.credit_rating or 'unrated'}{'' if h.listed else ', unlisted'} bond."
        for h in p.holdings
        if h.instrument_type == "corporate_bond" and (h.credit_rating != "AAA" or not h.listed)
    ]
    goal_years = {g.name: g.years for g in p.goals}
    flags += [
        f"{h.label}: lock-in outlasts the '{h.earmarked_goal}' goal."
        for h in p.holdings
        if h.earmarked_goal in goal_years and h.lock_in_years_left > goal_years[h.earmarked_goal]
    ]
    if not p.nominee_present or any(not h.nominee_present for h in p.holdings):
        flags.append("Nominee missing on at least one holding.")
    return flags


def _goal_funding(p: HouseholdFinancialProfile, goal: FinancialGoal, rate: float) -> GoalFunding:
    target = calc_inflation_adjusted_corpus(goal.today_cost_inr, goal.years, goal.inflation_pct)
    earmarked = _earmarked(p, goal)
    projected = future_value(earmarked, goal.years, rate)
    projected += sip_future_value(goal.current_monthly_sip_inr, goal.years, rate)
    shortfall = max(0, round(target - projected))
    return GoalFunding(
        goal=goal.name,
        years=goal.years,
        today_cost_inr=round(goal.today_cost_inr),
        inflation_adjusted_target_inr=target,
        projected_corpus_inr=round(projected),
        funded_ratio_pct=round(min(999.0, projected / target * 100), 1),
        shortfall_inr=shortfall,
        additional_monthly_sip_inr=calc_required_monthly_sip(shortfall, goal.years, rate),
        step_up_10pct_sip_inr=calc_step_up_sip(shortfall, goal.years, rate),
    )


def benchmark_portfolio_vs_goals(p: HouseholdFinancialProfile) -> PortfolioBenchmarkReport:
    """Actual vs target allocation, drift, concentration/protection flags and goal funding."""
    risk = compute_risk_profile(p)
    primary = min(p.goals, key=lambda g: (g.priority, g.years), default=None)
    plan = compute_asset_allocation(risk.effective, primary.years if primary else 10.0)
    total = sum(h.current_value_inr for h in p.holdings)
    actual = {c: 0.0 for c in CLASSES}
    for h in p.holdings:
        actual[ASSET_CLASS[h.instrument_type]] += h.current_value_inr
    actual = {c: round(v / total * 100, 1) if total else 0.0 for c, v in actual.items()}
    target = {b.asset_class: b.target_pct for b in plan.bands}
    drift = {c: round(actual[c] - target[c], 1) for c in CLASSES}
    rate = EXPECTED_RETURN_PCT[risk.effective]
    return PortfolioBenchmarkReport(
        total_value_inr=round(total),
        actual_allocation_pct=actual,
        target_allocation_pct=target,
        drift_pct=drift,
        drift_breaches=[f"{c} {d:+g}%" for c, d in drift.items() if abs(d) > DRIFT_BAND_PCT],
        concentration_flags=_concentration_flags(p, total),
        protection_flags=protection_flags(p),
        goals=[_goal_funding(p, g, rate) for g in sorted(p.goals, key=lambda g: g.priority)],
        assumptions_note=(
            f"Illustrative: goal money grows at {rate}% a year (a {risk.effective} mix); "
            "inflation as set per goal. Not a forecast; returns are not guaranteed."
        ),
    )
