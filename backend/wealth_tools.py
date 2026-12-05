"""Three wealth tools for the Live coach: portfolio benchmark, product eligibility, IPS.

Each is timed and guarded by `run_tool`, returns a structured, non-empty payload, and
carries no client identity (the Zero-PII firewall runs on the result as well).
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from backend.tool_context import SessionContext, ToolError, ToolResult, fmt_inr
from backend.wealth_advisory import benchmark_portfolio_vs_goals, compute_risk_profile
from backend.wealth_ips import build_ips_and_review_schedule
from backend.wealth_models import FinancialGoal, HouseholdFinancialProfile, PortfolioHolding
from backend.wealth_products import CHECKS, evaluate_product_eligibility

PROFILE_FIELDS = (
    "income_stability",
    "annual_income_inr",
    "monthly_expenses_inr",
    "monthly_emi_inr",
    "liquid_emergency_inr",
    "liabilities_inr",
    "term_cover_inr",
    "health_cover_inr",
    "dependents",
    "risk_tolerance_score",
    "drawdown_comfort_pct",
    "equity_experience_years",
    "nominee_present",
)
HOLDING_FIELDS = set(PortfolioHolding.model_fields)


def profile_from_client(
    client: dict[str, Any], goals_override: list[dict[str, Any]] | None = None
) -> HouseholdFinancialProfile:
    """Build the typed household profile from a CRM record (identity left behind)."""
    try:
        holdings = [
            PortfolioHolding(**{k: v for k, v in h.items() if k in HOLDING_FIELDS})
            for h in client.get("existing_holdings", [])
        ]
        goals = [FinancialGoal(**g) for g in (goals_override or client.get("goals", []))]
        return HouseholdFinancialProfile(
            age=int(client.get("age", 40)),
            holdings=holdings,
            goals=goals,
            **{k: client[k] for k in PROFILE_FIELDS if k in client},
        )
    except (ValidationError, TypeError) as exc:
        raise ToolError(f"incomplete financial profile: {str(exc)[:120]}") from exc


async def _client(ctx: SessionContext, client_id: str) -> dict[str, Any]:
    client = await ctx.store.get_client(client_id or ctx.client_id)
    if client is None or client["client_id"] != ctx.client_id:
        raise ToolError("session isolation: only the current client's portfolio is available")
    ctx.vault.register_client(client)
    return client


async def benchmark_client_portfolio(
    ctx: SessionContext, client_id: str, goals_override: list[dict[str, Any]] | None = None
) -> ToolResult:
    profile = profile_from_client(await _client(ctx, client_id), goals_override)
    risk = compute_risk_profile(profile)
    report = benchmark_portfolio_vs_goals(profile)
    goal = report.goals[0] if report.goals else None
    summary = (
        f"{risk.effective} · {goal.goal} {goal.funded_ratio_pct:g}% funded, "
        f"+₹{fmt_inr(goal.additional_monthly_sip_inr)}/mo"
        if goal
        else f"{risk.effective} · no goals on file"
    )
    payload: dict[str, Any] = {"risk_profile": risk.model_dump(), "benchmark": report.model_dump()}
    payload["cite"] = ["CFP-ALLOC-01", "CFP-HIER-01", "WM-TRUTH-01"]
    return payload, "python_deterministic", summary


async def check_product_eligibility(
    ctx: SessionContext,
    product_type: str,
    proposed_amount_inr: float,
    horizon_years: float,
    risk_profile: str,
    is_accredited_investor: bool = False,
) -> ToolResult:
    if product_type not in CHECKS:
        raise ToolError(f"product_type must be one of {', '.join(CHECKS)}")
    result = evaluate_product_eligibility(
        product_type,  # type: ignore[arg-type]
        float(proposed_amount_inr),
        float(horizon_years),
        risk_profile,
        bool(is_accredited_investor),
    )
    summary = f"{product_type} ₹{fmt_inr(float(proposed_amount_inr))}: {result.status}"
    return result.model_dump(), "python_deterministic", summary


async def generate_ips_and_review_plan(ctx: SessionContext, client_id: str) -> ToolResult:
    profile = profile_from_client(await _client(ctx, client_id))
    ips, schedule = build_ips_and_review_schedule(
        profile, ctx.settings.distributor_arn, ctx.settings.distributor_euin
    )
    payload = {"ips": ips.model_dump(), "review_schedule": schedule.model_dump()}
    return payload, "python_deterministic", f"IPS · {ips.risk['effective']} · ±5% bands"


WEALTH_TOOLS: dict[str, Any] = {
    "benchmark_client_portfolio": benchmark_client_portfolio,
    "check_product_eligibility": check_product_eligibility,
    "generate_ips_and_review_plan": generate_ips_and_review_plan,
}
