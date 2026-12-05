"""Deterministic, illustrative wealth arithmetic. No function here predicts markets.

All rates are illustrative assumptions passed in by the caller; returns are not guaranteed.
SIPs are paid at the start of each month (annuity due), compounded monthly at the
monthly rate equivalent to the stated annual CAGR.
"""

from __future__ import annotations

import math
from typing import Any

from backend.wealth_models import HouseholdFinancialProfile, InstrumentType, PortfolioHolding

DEFAULT_EDUCATION_INFLATION_PCT = 8.0
DEFAULT_GENERAL_INFLATION_PCT = 6.0
EMERGENCY_MONTHS = 6
TERM_COVER_INCOME_MULTIPLE = 12
ILLUSTRATIVE_CAGR_PCT: dict[InstrumentType, float] = {
    "bank_fd": 6.5,
    "corporate_bond": 7.5,
    "mf_equity": 11.0,
    "mf_debt": 7.0,
    "mf_hybrid": 9.0,
    "gold": 7.0,
    "sif": 9.0,
    "pms": 11.0,
    "aif": 11.0,
    "insurance_endowment": 5.0,
    "cash": 3.5,
}


def fmt_inr(amount: float) -> str:
    """Indian digit grouping: 1400000 -> '14,00,000'."""
    n = round(amount)
    sign, digits = ("-" if n < 0 else ""), str(abs(n))
    if len(digits) <= 3:
        return sign + digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return sign + ",".join([head, *groups]) + "," + tail


def _monthly_rate(cagr_pct: float) -> float:
    return (1 + cagr_pct / 100) ** (1 / 12) - 1


def _annuity_due_factor(months: int, r: float) -> float:
    if r == 0:
        return float(months)
    return ((1 + r) ** months - 1) / r * (1 + r)


def calc_inflation_adjusted_corpus(
    today_cost_inr: float, years: float, inflation_pct: float = DEFAULT_GENERAL_INFLATION_PCT
) -> int:
    """Cost of a goal in future rupees (use 8% for education, 6% for general goals)."""
    return round(today_cost_inr * (1 + inflation_pct / 100) ** years)


def future_value(lump_sum_inr: float, years: float, cagr_pct: float) -> float:
    return lump_sum_inr * (1 + cagr_pct / 100) ** years


def sip_future_value(monthly_inr: float, years: float, cagr_pct: float) -> float:
    return monthly_inr * _annuity_due_factor(round(years * 12), _monthly_rate(cagr_pct))


def calc_required_monthly_sip(
    target_inr: float, years: float, expected_cagr_pct: float, existing_earmarked_inr: float = 0
) -> int:
    """Level monthly SIP that closes the gap after the earmarked corpus has grown."""
    gap = target_inr - future_value(existing_earmarked_inr, years, expected_cagr_pct)
    if gap <= 0:
        return 0
    months = max(1, round(years * 12))
    return math.ceil(gap / _annuity_due_factor(months, _monthly_rate(expected_cagr_pct)))


def _step_up_factor(years: float, cagr_pct: float, step_up_pct: float) -> float:
    """FV of ₹1/month in year one, rising by `step_up_pct` every 12 months."""
    r, months = _monthly_rate(cagr_pct), max(1, round(years * 12))
    return sum(
        (1 + step_up_pct / 100) ** (m // 12) * (1 + r) ** (months - m) for m in range(months)
    )


def calc_step_up_sip(
    target_inr: float,
    years: float,
    expected_cagr_pct: float,
    existing_earmarked_inr: float = 0,
    step_up_pct: float = 10.0,
) -> int:
    """First-year monthly SIP that reaches the target when raised 10% every year."""
    gap = target_inr - future_value(existing_earmarked_inr, years, expected_cagr_pct)
    if gap <= 0:
        return 0
    return math.ceil(gap / _step_up_factor(years, expected_cagr_pct, step_up_pct))


def calc_post_tax_real_return(
    nominal_pct: float, tax_rate_pct: float, inflation_pct: float
) -> float:
    """Fisher: ((1 + post-tax) / (1 + inflation)) - 1, in percent."""
    post_tax = nominal_pct / 100 * (1 - tax_rate_pct / 100)
    return round(((1 + post_tax) / (1 + inflation_pct / 100) - 1) * 100, 2)


def calc_protection_and_liquidity_gaps(
    monthly_expenses_inr: float,
    annual_income_inr: float,
    liquid_emergency_inr: float,
    term_cover_inr: float,
    liabilities_inr: float,
    health_cover_inr: float,
    dependents: int,
) -> dict[str, Any]:
    """6-month emergency fund; term cover of 12x income plus liabilities; health floor."""
    emergency_target = EMERGENCY_MONTHS * monthly_expenses_inr
    term_target = TERM_COVER_INCOME_MULTIPLE * annual_income_inr + liabilities_inr
    health_target = 1_000_000 if dependents else 500_000
    gaps = {
        "emergency_target_inr": round(emergency_target),
        "emergency_gap_inr": round(max(0.0, emergency_target - liquid_emergency_inr)),
        "emergency_months_covered": round(liquid_emergency_inr / max(1.0, monthly_expenses_inr), 1),
        "term_target_inr": round(term_target),
        "term_gap_inr": round(max(0.0, term_target - term_cover_inr)) if dependents else 0,
        "health_target_inr": health_target,
        "health_gap_inr": round(max(0.0, health_target - health_cover_inr)),
    }
    gaps["has_gap"] = any(
        gaps[k] > 0 for k in ("emergency_gap_inr", "term_gap_inr", "health_gap_inr")
    )
    gaps["note"] = "Illustrative thresholds (6 months' expenses; 12x income plus loans)."
    return gaps


def protection_flags(p: HouseholdFinancialProfile) -> list[str]:
    """Human-readable emergency, term and health gaps for one household."""
    g = calc_protection_and_liquidity_gaps(
        p.monthly_expenses_inr,
        p.annual_income_inr,
        p.liquid_emergency_inr,
        p.term_cover_inr,
        p.liabilities_inr,
        p.health_cover_inr,
        p.dependents,
    )
    labels = (("emergency_gap_inr", "Emergency fund"), ("term_gap_inr", "Term cover"))
    flags = [f"{name} short by ₹{fmt_inr(g[key])}." for key, name in labels if g[key] > 0]
    if g["health_gap_inr"] > 0:
        flags.append(
            f"Health cover below the illustrative ₹{fmt_inr(g['health_target_inr'])} floor."
        )
    return flags


def project_portfolio_value(
    holdings: list[PortfolioHolding],
    years: float,
    illustrative_assumptions: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Grow each holding at an illustrative CAGR for its instrument type."""
    rates: dict[str, float] = {**ILLUSTRATIVE_CAGR_PCT, **(illustrative_assumptions or {})}
    rows = [
        {
            "label": h.label,
            "instrument_type": h.instrument_type,
            "today_inr": round(h.current_value_inr),
            "assumed_cagr_pct": rates[h.instrument_type],
            "projected_inr": round(
                future_value(h.current_value_inr, years, rates[h.instrument_type])
            ),
        }
        for h in holdings
    ]
    return {
        "years": years,
        "today_total_inr": sum(r["today_inr"] for r in rows),
        "projected_total_inr": sum(r["projected_inr"] for r in rows),
        "holdings": rows,
        "note": "Illustrative projection at assumed rates; not a forecast or a guarantee.",
    }


def required_cagr_pct(
    target_inr: float, years: float, lump_sum_inr: float, monthly_sip_inr: float
) -> float:
    """Return (bisection, 0-30%) that grows today's money and SIP into the target."""

    def fv(rate: float) -> float:
        return future_value(lump_sum_inr, years, rate) + sip_future_value(
            monthly_sip_inr, years, rate
        )

    if fv(0) >= target_inr:
        return 0.0
    if fv(30) < target_inr:
        return 30.0
    low, high = 0.0, 30.0
    for _ in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if fv(mid) < target_inr else (low, mid)
    return round(high, 2)
