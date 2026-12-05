"""Read-only what-if for the Client View sliders: deterministic `wealth_math`, no LLM, no CRM.

Inputs are bounded by Pydantic (out-of-range values are a 422, never a silent clamp). The
answer is illustrative: a constant assumed CAGR, inflation applied to today's cost.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.wealth_math import (
    _step_up_factor,
    calc_inflation_adjusted_corpus,
    calc_post_tax_real_return,
    calc_required_monthly_sip,
    calc_step_up_sip,
    future_value,
)
from backend.wealth_models import EXPECTED_RETURN_PCT


class WhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    goal_amount_today_inr: float = Field(ge=50_000, le=500_000_000)
    years: int = Field(ge=3, le=15)
    inflation_pct: float = Field(default=8.0, ge=4, le=10)
    monthly_sip_inr: float = Field(ge=1_000, le=500_000)
    step_up_pct: float = Field(default=0.0, ge=0, le=20)
    expected_cagr_pct: float = Field(default=12.0, ge=6, le=14)
    existing_earmarked_inr: float = Field(default=0.0, ge=0, le=500_000_000)
    tax_slab_pct: Literal[0, 10, 20, 30] = 30  # illustrative marginal slab for FD maths
    fd_rate_pct: float = Field(default=7.0, ge=5, le=8.5)


def fd_comparison(req: WhatIfRequest) -> dict[str, Any]:
    """What the same money earns in an FD after tax and inflation (Fisher, deterministic)."""
    post = round(req.fd_rate_pct * (1 - req.tax_slab_pct / 100), 2)
    real = calc_post_tax_real_return(req.fd_rate_pct, req.tax_slab_pct, req.inflation_pct)
    return {
        "fd_rate_pct": req.fd_rate_pct,
        "tax_slab_pct": req.tax_slab_pct,
        "fd_post_tax_pct": post,
        "fd_real_return_pct": real,
        "formula": f"FD {req.fd_rate_pct:g}% × (1 − {req.tax_slab_pct}% tax) = {post:g}% → "
        f"{real:+g}% real after {req.inflation_pct:g}% inflation",
    }


def _projection(req: WhatIfRequest, step_up_pct: float) -> int:
    base = future_value(req.existing_earmarked_inr, req.years, req.expected_cagr_pct)
    factor = _step_up_factor(req.years, req.expected_cagr_pct, step_up_pct)
    return round(base + req.monthly_sip_inr * factor)


def what_if(req: WhatIfRequest) -> dict[str, Any]:
    """Projected corpus vs the inflated goal for one slider position."""
    target = calc_inflation_adjusted_corpus(req.goal_amount_today_inr, req.years, req.inflation_pct)
    projected = _projection(req, req.step_up_pct)
    flat = _projection(req, 0.0)
    args = (target, req.years, req.expected_cagr_pct, req.existing_earmarked_inr)
    bridged = req.step_up_pct > 0 and flat < target <= projected
    if bridged:
        note = f"A {req.step_up_pct:g}% yearly step-up closes the gap at this SIP."
    elif projected >= target:
        note = "This SIP reaches the goal."
    else:
        note = "Still short: raise the SIP, add a step-up or extend the horizon."
    funded = projected / target if target else 0.0
    return {
        "target_inr": target,
        "projected_corpus_inr": projected,
        "flat_projection_inr": flat,
        "funded_pct": round(min(funded * 100, 999.0), 1),
        "funded_ratio": round(min(funded, 9.99), 3),
        "fd": fd_comparison(req),
        "gap_inr": max(0, target - projected),
        "required_flat_sip_inr": calc_required_monthly_sip(*args),
        "required_step_up_sip_inr": calc_step_up_sip(*args, step_up_pct=req.step_up_pct or 10.0),
        "step_up_bridges_gap": bridged,
        "note": note,
        "assumptions": {
            "expected_cagr_pct": req.expected_cagr_pct,
            "inflation_pct": req.inflation_pct,
            "step_up_pct": req.step_up_pct,
            "tax_slab_pct": req.tax_slab_pct,
        },
        "engine": "wealth_math",
        "illustrative": True,
    }


def what_if_seed(goal: dict[str, Any], risk: str = "") -> dict[str, float]:
    """Slider start for a goal card. A benchmarked goal starts at the client's risk-aligned
    illustrative return, and its earmarked savings (and running SIPs) are valued so that, at
    that return, they grow to the benchmark's own projected corpus. So the slider, the cost of
    waiting and the closure maths all start from the benchmark's net gap SIP."""
    years = min(15, max(3, round(float(goal.get("years", 5)))))
    projected = float(goal.get("projected_corpus_inr", 0) or 0)
    sip = float(goal.get("additional_monthly_sip_inr", 5_000) or 5_000)
    rate = EXPECTED_RETURN_PCT.get(risk, 12.0) if projected else 12.0
    return {
        "goal_amount_today_inr": min(500_000_000, max(50_000, float(goal["today_cost_inr"]))),
        "years": years,
        "inflation_pct": 8.0,
        "monthly_sip_inr": min(25_000, max(1_000, round(sip / 500) * 500)),
        "step_up_pct": 0.0,
        "expected_cagr_pct": rate,
        "existing_earmarked_inr": round(projected / (1 + rate / 100) ** years),
    }
