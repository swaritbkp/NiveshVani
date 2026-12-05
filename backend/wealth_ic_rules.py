"""Veteran investment-counsellor (IC) judgements as deterministic rules.

Four checks a seasoned Indian IC runs in their head before a meeting, coded so the
numbers never come from a language model and no client identity is needed:

- `evaluate_sme_household`: business working capital ring-fenced from volatile or
  illiquid products, lumpy cash deployed by STP from a liquid/arbitrage fund, and an
  MWP Act (1874) awareness note on term cover when business liabilities exist.
- `evaluate_swp_sustainability`: annual withdrawal rate vs a ~4-6% illustrative
  starting range; above 6% flags capital erosion and proposes a 3-bucket structure.
- `evaluate_portfolio_hygiene`: fund sprawl ("diworsification") and idle savings cash.
- `evaluate_thematic_or_nfo_request`: satellite cap (15% of the equity sleeve), core-goal
  thematic chasing and the "₹10 NFO NAV is cheaper" myth.

All figures are illustrative education for a distributor (SEBI MFD incidental guidance),
never a recommendation, and every finding names the corpus doc that grounds it.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from backend.wealth_ic_models import ICFinding, SWPCheck, ThematicCheck
from backend.wealth_math import fmt_inr

Archetype = Literal["sme_business_owner", "salaried_affluent", "first_time_b30", "retiree_income"]
ARCHETYPES: tuple[str, ...] = (
    "sme_business_owner",
    "salaried_affluent",
    "first_time_b30",
    "retiree_income",
)
SWP_SAFE_MAX_PCT = 6.0
SWP_RANGE_TEXT = "about 4-6% a year (illustrative starting range)"
SATELLITE_CAP_PCT = 15.0
SPRAWL_EQUITY_SCHEMES = 6
SPRAWL_SMALL_PORTFOLIO_INR = 25_00_000
SPRAWL_TOTAL_SCHEMES = 10
IDLE_CASH_MONTHS = 6
SAVINGS_RATE_PCT = 3.0  # illustrative savings-account rate
LIQUID_RATE_PCT = 6.5  # illustrative liquid / short-duration fund yield
VOLATILE_OR_ILLIQUID = {"mf_equity", "sif", "pms", "aif", "insurance_endowment", "corporate_bond"}
LIQUID_TYPES = {"cash", "mf_debt"}
SCHEME_TYPES = {"mf_equity", "mf_hybrid", "mf_debt", "sif"}
CORE_GOAL = re.compile(r"educat|padhai|retire|marriage|shaadi|ghar|house|core", re.I)
NAV_MYTH = (
    "A ₹10 NFO NAV is not cheaper than a ₹100 NAV: both are just the price per unit. "
    "₹10,000 buys 1,000 units at ₹10 or 100 units at ₹100, and a 10% market move changes "
    "both holdings by the same ₹1,000."
)


def archetype_of(client: dict[str, Any]) -> str:
    """The tagged archetype, or one inferred from income stability and age."""
    tagged = client.get("client_archetype")
    if tagged in ARCHETYPES:
        return str(tagged)
    stability = client.get("income_stability")
    if stability == "business_variable":
        return "sme_business_owner"
    if stability == "retired_pension" or int(client.get("age", 40)) >= 60:
        return "retiree_income"
    return "salaried_affluent"


def _holdings(client: dict[str, Any]) -> list[dict[str, Any]]:
    return list(client.get("existing_holdings") or [])


def _working_capital_at_risk(client: dict[str, Any]) -> int:
    return sum(
        int(h.get("current_value_inr", 0))
        for h in _holdings(client)
        if "working capital" in str(h.get("earmarked_goal", "")).lower()
        and h.get("instrument_type") in VOLATILE_OR_ILLIQUID
    )


def _ringfence(client: dict[str, Any]) -> ICFinding | None:
    at_risk = _working_capital_at_risk(client)
    if not at_risk:
        return None
    return ICFinding(
        rule="sme_ringfence",
        severity="flag",
        headline=f"₹{fmt_inr(at_risk)} of business working capital sits in volatile/illiquid "
        "products",
        detail="Keep the shop's running money apart: a dedicated liquid or arbitrage fund "
        "buffer, so a stock-buying season never forces an equity sale in a fall.",
        doc_id="IC-SME-01",
    )


def _stp(client: dict[str, Any]) -> ICFinding | None:
    lumpy = int(client.get("expected_lumpy_inflow_inr", 0))
    if lumpy <= 0:
        return None
    months = 6 if lumpy <= 10_00_000 else 12
    return ICFinding(
        rule="sme_stp",
        severity="info",
        headline=f"Lumpy ₹{fmt_inr(lumpy)} inflow: STP over {months} months",
        detail=f"Park it in a liquid/arbitrage fund and move about ₹{fmt_inr(lumpy / months)} "
        "a month into equity by STP, rather than guessing the market top or bottom.",
        doc_id="IC-SME-01",
    )


def _mwp(client: dict[str, Any]) -> ICFinding | None:
    liabilities = int(client.get("business_liabilities_inr", client.get("liabilities_inr", 0)))
    if liabilities <= 0 or client.get("term_under_mwp"):
        return None
    has_cover = bool(client.get("term_cover_inr"))
    return ICFinding(
        rule="sme_mwp_awareness",
        severity="caution" if has_cover else "flag",
        headline="Term cover not marked under the MWP Act while business loans exist"
        if has_cover
        else "No pure term cover while business loans exist; MWP Act plan worth a look",
        detail="General awareness: a pure term plan written under the Married Women's "
        "Property Act, 1874 keeps the payout for spouse and children, out of business "
        "creditors' reach. Confirm with a legal or insurance specialist.",
        doc_id="IC-SME-01",
    )


def evaluate_sme_household(client: dict[str, Any]) -> list[ICFinding]:
    """Ring-fencing, STP and MWP checks for a business-owner household; [] otherwise."""
    if archetype_of(client) != "sme_business_owner":
        return []
    return [f for f in (_ringfence(client), _stp(client), _mwp(client)) if f]


def _buckets(corpus: float, annual: float) -> dict[str, int]:
    safety = min(corpus, annual * 2.5)
    rest = corpus - safety
    return {
        "liquid_debt_2_3y": round(safety),
        "hybrid_medium_term": round(rest * 0.4),
        "growth_long_term": round(rest * 0.6),
    }


def evaluate_swp_sustainability(corpus_inr: float, monthly_income_inr: float) -> SWPCheck:
    """Withdrawal rate % = 12 x monthly income / corpus; above 6% flags capital erosion."""
    if corpus_inr <= 0 or monthly_income_inr <= 0:
        raise ValueError("corpus and monthly income must be positive")
    annual = monthly_income_inr * 12
    rate = round(annual / corpus_inr * 100, 2)
    check = SWPCheck(
        corpus_inr=round(corpus_inr),
        monthly_income_inr=round(monthly_income_inr),
        annual_withdrawal_rate_pct=rate,
        sustainable=rate <= SWP_SAFE_MAX_PCT,
        buckets_inr=_buckets(corpus_inr, annual),
    )
    if not check.sustainable:
        check.finding = ICFinding(
            rule="swp_capital_erosion",
            severity="flag",
            headline=f"{rate:g}% a year withdrawal: capital erosion and sequence-of-returns risk",
            detail=f"A typical inflation-adjusted start is {SWP_RANGE_TEXT}. Use 3 buckets "
            "(2-3 years in liquid/debt, a medium-term hybrid, long-term growth) instead of "
            "chasing high-yield or credit-risk products.",
            doc_id="IC-SWP-01",
        )
    return check


def _sprawl(client: dict[str, Any]) -> ICFinding | None:
    schemes = [h for h in _holdings(client) if h.get("instrument_type") in SCHEME_TYPES]
    growth = [h for h in schemes if h.get("instrument_type") in {"mf_equity", "mf_hybrid"}]
    total = sum(int(h.get("current_value_inr", 0)) for h in schemes)  # the fund portfolio
    small_and_spread = len(growth) > SPRAWL_EQUITY_SCHEMES and total < SPRAWL_SMALL_PORTFOLIO_INR
    if not small_and_spread and len(schemes) <= SPRAWL_TOTAL_SCHEMES:
        return None
    return ICFinding(
        rule="fund_sprawl",
        severity="caution",
        headline=f"{len(schemes)} schemes ({len(growth)} equity/hybrid) in a "
        f"₹{fmt_inr(total)} fund portfolio",
        detail="Likely overlap without extra diversification; consolidate gradually, "
        "checking exit load and capital-gains tax before any switch.",
        doc_id="IC-MYTH-01",
    )


def _idle_cash(client: dict[str, Any]) -> ICFinding | None:
    cash = sum(
        int(h.get("current_value_inr", 0))
        for h in _holdings(client)
        if h.get("instrument_type") == "cash"
    )
    need = int(client.get("monthly_expenses_inr", 0)) * IDLE_CASH_MONTHS + int(
        client.get("near_term_needs_inr", 0)
    )
    excess = cash - need
    if need <= 0 or excess <= 0:
        return None
    drag = excess * (LIQUID_RATE_PCT - SAVINGS_RATE_PCT) / 100
    return ICFinding(
        rule="idle_cash_drag",
        severity="info",
        headline=f"₹{fmt_inr(excess)} idle above 6 months' needs in savings",
        detail=f"Illustrative pre-tax drag about ₹{fmt_inr(drag)} a year vs a liquid or "
        "short-duration fund; no extra risk is needed to fix this.",
        doc_id="IC-MYTH-01",
    )


def evaluate_portfolio_hygiene(client: dict[str, Any]) -> list[ICFinding]:
    """Fund sprawl and idle savings-cash drag."""
    return [f for f in (_sprawl(client), _idle_cash(client)) if f]


def evaluate_thematic_or_nfo_request(
    amount_inr: float,
    equity_sleeve_inr: float,
    goal: str = "",
    is_nfo: bool = False,
    nav_inr: float = 0.0,
) -> ThematicCheck:
    """Satellite cap, core-goal mapping and the ₹10 NAV myth for a thematic/NFO ask."""
    share = round(amount_inr / max(equity_sleeve_inr + amount_inr, 1) * 100, 1)
    check = ThematicCheck(
        amount_inr=round(amount_inr),
        share_of_equity_pct=share,
        over_cap=share > SATELLITE_CAP_PCT,
        core_goal=bool(CORE_GOAL.search(goal)),
        nav_myth=NAV_MYTH if is_nfo or 0 < nav_inr <= 10 else "",
    )
    if check.over_cap or check.core_goal:
        check.findings.append(
            ICFinding(
                rule="thematic_satellite_cap",
                severity="flag",
                headline=f"Thematic/sectoral at {share:g}% of equity"
                + (" for a core goal" if check.core_goal else ""),
                detail="Keep thematic/sectoral funds as a satellite of 10-15% of equity, "
                "never the engine for education or retirement money.",
                doc_id="IC-MYTH-01",
            )
        )
    if check.nav_myth:
        check.findings.append(
            ICFinding(
                rule="nfo_nav_myth",
                severity="caution",
                headline="₹10 NFO NAV is not 'cheaper'",
                detail=NAV_MYTH,
                doc_id="IC-MYTH-01",
            )
        )
    return check


def ic_summary(client: dict[str, Any]) -> dict[str, Any]:
    """Archetype and all profile-level findings (SME, hygiene, SWP when on file)."""
    findings = evaluate_sme_household(client) + evaluate_portfolio_hygiene(client)
    swp = None
    if client.get("swp_corpus_inr") and client.get("swp_monthly_need_inr"):
        swp = evaluate_swp_sustainability(
            float(client["swp_corpus_inr"]), float(client["swp_monthly_need_inr"])
        )
        findings += [swp.finding] if swp.finding else []
    return {
        "client_archetype": archetype_of(client),
        "findings": [f.model_dump() for f in findings],
        "swp": swp.model_dump() if swp else None,
        "doc_ids": sorted({f.doc_id for f in findings}),
    }
