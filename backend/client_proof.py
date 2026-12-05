"""Client-proof maths for the Client View: cost of waiting and a market-dip stress test.

Pure and deterministic (stdlib + `wealth_math`), no LLM, no CRM and no client identity. Inputs
are bounded by Pydantic, so out-of-range values are a 422 and never a silent clamp. Every answer
is illustrative: a constant assumed CAGR and one scripted dip, never a forecast or a promise.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.wealth_math import (
    _annuity_due_factor,
    _monthly_rate,
    calc_inflation_adjusted_corpus,
    fmt_inr,
    future_value,
)

DEBT_CAGR_PCT = 7.0  # illustrative short-duration debt / liquid return used by the glide path
GLIDE_MONTHS = 18
STP_TRANCHES = 6  # equity moves to debt in 6 monthly tranches once the glide window opens
DIP_FALL_MONTHS = 6
DIP_RECOVERY_MONTHS = 24
DISCLAIMER = (
    "Illustrative only, at an assumed return; mutual fund investments are subject to market "
    "risks and returns are not guaranteed."
)
STRESS_NOTE = (
    "Illustrative stress test only — equity can fall 20%+ in weak years; steady SIPs accumulate "
    "more units in dips and the 18-month glide path protects your deadline."
)
SHORT_NOTE = (
    "With two years or less to go, keep this money in liquid or short-duration debt funds; "
    "starting now matters more than chasing returns."
)


class ClientProofRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_amount_today_inr: float = Field(ge=10_000, le=500_000_000)
    years: int = Field(ge=1, le=30)
    inflation_pct: float = Field(default=8.0, ge=0, le=12)
    expected_cagr_pct: float = Field(default=12.0, ge=4, le=14)
    existing_earmarked_inr: float = Field(default=0.0, ge=0, le=500_000_000)
    delay_months: int = Field(default=12, ge=1, le=36)
    monthly_sip_inr: float | None = Field(default=None, ge=500, le=500_000)
    step_up_pct: float = Field(default=0.0, ge=0, le=20)
    dip_year: int = Field(default=2, ge=1, le=10)
    dip_pct: float = Field(default=20.0, ge=5, le=45)


def _sip(gap: float, months: int, cagr_pct: float) -> int:
    if gap <= 0 or months <= 0:
        return 0
    return math.ceil(gap / _annuity_due_factor(months, _monthly_rate(cagr_pct)))


def calc_cost_of_waiting(
    goal_amount_today_inr: float,
    years: float,
    inflation_pct: float,
    expected_cagr_pct: float,
    existing_earmarked_inr: float = 0,
    delay_months: int = 12,
) -> dict[str, Any]:
    """Monthly SIP needed if started today vs after `delay_months`, same goal date."""
    months = max(1, round(years * 12))
    delay = min(delay_months, months // 2)  # short horizons: never more than half the runway
    target = calc_inflation_adjusted_corpus(goal_amount_today_inr, years, inflation_pct)
    gap = target - future_value(existing_earmarked_inr, years, expected_cagr_pct)
    now, later = _sip(gap, months, expected_cagr_pct), _sip(gap, months - delay, expected_cagr_pct)
    extra = later - now
    line = (
        f"Starting {delay} months later for the same deadline raises the required monthly SIP "
        f"by ₹{fmt_inr(extra)}/month — even a small starter SIP today keeps compounding working."
    )
    return {
        "inflation_adjusted_target_inr": target,
        "delay_months_applied": delay,
        "sip_start_now_inr": now,
        "sip_after_delay_inr": later,
        "extra_monthly_sip_inr": extra,
        "extra_total_outlay_inr": later * (months - delay) - now * months,
        "line": line if gap > 0 else "Your earmarked savings already cover this goal.",
        "note": SHORT_NOTE if years <= 2 else "",
    }


def dip_nav_path(months: int, cagr_pct: float, dip_start: int, dip_pct: float) -> list[float]:
    """Index NAV (100 at month 0): steady growth, a fall to −dip_pct over 6 months, a
    24-month climb back to the pre-dip level, then steady growth again from there."""
    g = _monthly_rate(cagr_pct)
    trough_month, back_month = dip_start + DIP_FALL_MONTHS, dip_start + DIP_FALL_MONTHS + 24
    fall = (1 - dip_pct / 100) ** (1 / DIP_FALL_MONTHS)
    rise = (1 / (1 - dip_pct / 100)) ** (1 / DIP_RECOVERY_MONTHS)
    nav, path = 100.0, []
    for m in range(months + 1):
        path.append(nav)
        if dip_start <= m < trough_month:
            nav *= fall
        elif trough_month <= m < back_month:
            nav *= rise
        else:
            nav *= 1 + g
    return path


def _steady_path(months: int, cagr_pct: float) -> list[float]:
    g = _monthly_rate(cagr_pct)
    return [100.0 * (1 + g) ** m for m in range(months + 1)]


def _contribution(base: float, step_up_pct: float, month: int) -> float:
    return base * (1 + step_up_pct / 100) ** (month // 12)


def _simulate(
    nav: list[float], sip: float, step_up: float, lump: float, glide: bool
) -> dict[str, Any]:
    """Month-by-month units; with `glide`, the last 18 months route money into debt."""
    months, d = len(nav) - 1, _monthly_rate(DEBT_CAGR_PCT)
    glide_start = months - min(GLIDE_MONTHS, months) if glide else months + 1
    units, debt, values = lump / nav[0], 0.0, []
    bought: list[float] = []
    for m in range(months):
        debt *= 1 + d
        cash = _contribution(sip, step_up, m)
        if m >= glide_start:
            tranche = units / max(1, STP_TRANCHES - (m - glide_start))
            if m - glide_start < STP_TRANCHES:
                units -= tranche
                debt += tranche * nav[m]
            debt += cash
            bought.append(0.0)
        else:
            units += cash / nav[m]
            bought.append(cash / nav[m])
        values.append(units * nav[m] + debt)
    return {"corpus": units * nav[months] + debt * (1 + d), "values": values, "bought": bought}


def _gap_pct(stress: list[float], steady: list[float]) -> float:
    """Worst month for the stressed pot against the steady pot (SIPs keep both rising)."""
    gaps = [a / b - 1 for a, b in zip(stress, steady, strict=True) if b]
    return round(min(gaps, default=0.0) * 100, 1)


def calc_market_dip_stress_test(
    monthly_sip_inr: float,
    years: float,
    step_up_pct: float,
    expected_cagr_pct: float,
    existing_earmarked_inr: float = 0,
    dip_year: int = 2,
    dip_pct: float = 20.0,
) -> dict[str, Any]:
    """Steady path vs a −dip_pct equity fall in `dip_year`, recovery and an 18-month glide."""
    months = max(12, round(years * 12))
    year_applied = max(1, min(dip_year, months // 12 - 1)) if months >= 24 else 1
    start = (year_applied - 1) * 12
    window = range(start, min(months, start + DIP_FALL_MONTHS + DIP_RECOVERY_MONTHS))
    steady = _simulate(
        _steady_path(months, expected_cagr_pct),
        monthly_sip_inr,
        step_up_pct,
        existing_earmarked_inr,
        glide=False,
    )
    stress_nav = dip_nav_path(months, expected_cagr_pct, start, dip_pct)
    stress = _simulate(stress_nav, monthly_sip_inr, step_up_pct, existing_earmarked_inr, True)
    in_dip = sum(stress["bought"][m] for m in window)
    same_cash = sum(
        _contribution(monthly_sip_inr, step_up_pct, m) / _steady_path(months, expected_cagr_pct)[m]
        for m in window
        if m < months - min(GLIDE_MONTHS, months)
    )
    return {
        "steady_corpus_inr": round(steady["corpus"]),
        "stress_corpus_inr": round(stress["corpus"]),
        "dip_year_applied": year_applied,
        "dip_pct": dip_pct,
        "dip_trough_drawdown_pct": _gap_pct(stress["values"], steady["values"]),
        "extra_units_bought_in_dip_pct": round((in_dip / same_cash - 1) * 100, 1)
        if same_cash
        else 0.0,
        "glide_path_protected_months": min(GLIDE_MONTHS, months),
        "note": STRESS_NOTE,
    }


def client_proof(req: ClientProofRequest) -> dict[str, Any]:
    """Both calculators for one Client View position; the SIP defaults to the start-now SIP."""
    wait = calc_cost_of_waiting(
        req.goal_amount_today_inr,
        req.years,
        req.inflation_pct,
        req.expected_cagr_pct,
        req.existing_earmarked_inr,
        req.delay_months,
    )
    sip = req.monthly_sip_inr or max(500, wait["sip_start_now_inr"])
    stress = calc_market_dip_stress_test(
        sip,
        req.years,
        req.step_up_pct,
        req.expected_cagr_pct,
        req.existing_earmarked_inr,
        req.dip_year,
        req.dip_pct,
    )
    return {
        "cost_of_waiting": wait,
        "market_dip_stress_test": {**stress, "monthly_sip_inr": round(sip)},
        "disclaimer": DISCLAIMER,
    }


def waiting_summary(seed: dict[str, Any]) -> dict[str, Any] | None:
    """Compact cost-of-waiting block for goal_math and closure_plan cards (None if unseeded)."""
    try:
        wait = calc_cost_of_waiting(
            float(seed["goal_amount_today_inr"]),
            float(seed["years"]),
            float(seed.get("inflation_pct", 8)),
            float(seed.get("expected_cagr_pct", 12)),
            float(seed.get("existing_earmarked_inr", 0)),
        )
    except (KeyError, TypeError, ValueError):
        return None
    keys = ("sip_start_now_inr", "sip_after_delay_inr", "extra_monthly_sip_inr", "line")
    return {k: wait[k] for k in ("delay_months_applied", *keys)}
