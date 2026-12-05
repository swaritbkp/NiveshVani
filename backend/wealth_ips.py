"""Investment Purpose Statement (IPS) and review cadence, built deterministically.

The IPS records what the money is for, how much risk the household can take, the target
mix with ±5% drift bands, prerequisites before any new investment, the product scope an
MFD may execute, and behavioural guardrails agreed in calm times.
"""

from __future__ import annotations

from backend.wealth_advisory import compute_asset_allocation, compute_risk_profile
from backend.wealth_math import (
    calc_inflation_adjusted_corpus,
    calc_protection_and_liquidity_gaps,
    fmt_inr,
)
from backend.wealth_models import (
    DRIFT_BAND_PCT,
    HouseholdFinancialProfile,
    InvestmentPurposeStatement,
    ReviewItem,
    ReviewSchedule,
)

PERMITTED_PRODUCTS = [
    "Mutual fund schemes (equity, debt, hybrid, index) via ARN execution",
    "Specialised Investment Funds (SIF) only when the ₹10L minimum or accreditation is met",
    "Bank FDs and listed AAA bonds discussed for liquidity and safety, not as advice",
    "PMS, AIF and fee-based advice: referred to the branch head / a SEBI RIA, never executed",
]
BEHAVIOURAL_GUARDRAILS = [
    "Anti-panic pledge: no redemption in a market fall without a 48-hour pause and a call.",
    "Anti-churning: no switch within 12 months of purchase unless suitability changed; "
    "every switch shows exit load and STCG first.",
    "Never surrender an insurance policy before comparing surrender value, paid-up value "
    "and the cover it provides; replacement cover comes first.",
    "Respect existing FDs and policies: build on them, never shame past choices.",
]
LIFE_EVENTS = [
    "Birth or adoption of a child",
    "Marriage in the family",
    "Job loss or business shock",
    "Taking a major loan",
    "Windfall (bonus, inheritance, property sale)",
]


def _prerequisites(p: HouseholdFinancialProfile) -> list[str]:
    gaps = calc_protection_and_liquidity_gaps(
        p.monthly_expenses_inr,
        p.annual_income_inr,
        p.liquid_emergency_inr,
        p.term_cover_inr,
        p.liabilities_inr,
        p.health_cover_inr,
        p.dependents,
    )
    items = [
        f"Emergency fund of 6 months (₹{fmt_inr(gaps['emergency_target_inr'])}); "
        f"gap ₹{fmt_inr(gaps['emergency_gap_inr'])}.",
        f"Term cover of 12x income plus loans (₹{fmt_inr(gaps['term_target_inr'])}); "
        f"gap ₹{fmt_inr(gaps['term_gap_inr'])}.",
        f"Health cover of at least ₹{fmt_inr(gaps['health_target_inr'])}; "
        f"gap ₹{fmt_inr(gaps['health_gap_inr'])}.",
    ]
    nominee_ok = p.nominee_present and all(h.nominee_present for h in p.holdings)
    items.append("Nominee registered on every folio and FD." + ("" if nominee_ok else " MISSING."))
    return items


def _disclosure(arn: str, euin: str) -> str:
    return (
        f"Prepared by an AMFI-registered mutual fund distributor ({arn}, EUIN {euin}) as "
        "incidental guidance for execution only. This is not investment advice; the "
        "distributor is not a SEBI-registered Investment Adviser (RIA) or a "
        "'Financial Planner'. For fee-based advice, PMS or AIF, the client is referred to "
        "the branch head or a SEBI RIA."
    )


def build_ips_and_review_schedule(
    p: HouseholdFinancialProfile, arn: str = "ARN-XXXXXX", euin: str = "E000000"
) -> tuple[InvestmentPurposeStatement, ReviewSchedule]:
    """IPS with ranked inflation-adjusted goals, binding risk and ±5% bands, plus cadence."""
    risk = compute_risk_profile(p)
    goals = sorted(p.goals, key=lambda g: (g.priority, g.years))
    primary_years = goals[0].years if goals else 10.0
    plan = compute_asset_allocation(risk.effective, primary_years)
    ranked: list[dict[str, object]] = [
        {
            "rank": i,
            "goal": g.name,
            "years": g.years,
            "today_cost_inr": round(g.today_cost_inr),
            "inflation_pct": g.inflation_pct,
            "inflation_adjusted_target_inr": calc_inflation_adjusted_corpus(
                g.today_cost_inr, g.years, g.inflation_pct
            ),
            "essential": g.essential,
        }
        for i, g in enumerate(goals, start=1)
    ]
    ips = InvestmentPurposeStatement(
        client_ref=p.client_ref,
        purpose=(
            "Fund the family's ranked goals at the lowest risk that can reach them, keeping "
            "protection and liquidity first."
        ),
        ranked_goals=ranked,
        risk={
            "capacity": risk.capacity,
            "tolerance": risk.tolerance,
            "effective": risk.effective,
            "binding_constraint": risk.binding_constraint,
            "required_return_pct": f"{risk.required_return_pct:g}",
        },
        target_allocation=plan.bands,
        drift_band_pct=DRIFT_BAND_PCT,
        prerequisites=_prerequisites(p),
        permitted_products=PERMITTED_PRODUCTS,
        distributor_disclosure=_disclosure(arn, euin),
        behavioural_guardrails=BEHAVIOURAL_GUARDRAILS,
        doc_ids=["CFP-IPS-01", "CFP-ALLOC-01", "SEBI-BOUND-01", "SEBI-COC-01"],
    )
    return ips, _schedule(p)


def _schedule(p: HouseholdFinancialProfile) -> ReviewSchedule:
    pre_goal = [
        f"{g.name}: glide-path review 18 months before the goal (in about "
        f"{max(0.0, g.years - 1.5):g} years)."
        for g in sorted(p.goals, key=lambda g: g.years)
    ]
    return ReviewSchedule(
        items=[
            ReviewItem(cadence="Quarterly", focus="SIP debits, cash flow and emergency fund"),
            ReviewItem(
                cadence="Semi-annual",
                focus="Allocation drift vs ±5% bands, bond credit ratings, product changes",
            ),
            ReviewItem(
                cadence="Annual",
                focus="Comprehensive review: goals, risk profile, protection, nominees, tax",
            ),
        ],
        pre_goal_reviews=pre_goal,
        life_event_triggers=LIFE_EVENTS,
    )
