"""Phase-0 data hygiene for the synthetic clients (applied after the IC layer).

Adds the fields the closure and fairness engines need (illustrative marginal tax slab,
short prior notes) and fixes household inconsistencies found in the audit: EMIs with no
loan, a retiree whose SWP corpus was not in their holdings, an emergency fund that was not
a holding, a child-education goal with no dependents. Fictional data only.
"""

from __future__ import annotations

from typing import Any

# Illustrative marginal slab used only for post-tax FD maths (not tax advice).
_SLABS = ((500_000, 0), (750_000, 10), (1_200_000, 20))
_NOTES = {
    "first_time_b30": "First SIP conversation; prefers Punjabi, wants simple numbers.",
    "sme_business_owner": "Cash flow is seasonal; keep business and family money apart.",
    "salaried_affluent": "Salaried, reviews once a year; asks about Direct vs Regular.",
    "retiree_income": "Needs monthly income; capital safety comes first.",
}
_FIXES: dict[str, dict[str, Any]] = {
    # Retired clerk: modest pension, the ₹40 lakh retirement payout sits in FDs.
    "C003": {
        "annual_income_inr": 300_000,
        "monthly_emi_inr": 0,
        "monthly_expenses_inr": 60_000,
        "liquid_emergency_inr": 360_000,
        "goals": [
            {
                "name": "Medical reserve",
                "today_cost_inr": 500_000,
                "years": 5,
                "inflation_pct": 10,
                "priority": 1,
                "current_monthly_sip_inr": 0,
            }
        ],
        "add_holdings": [
            {
                "instrument_type": "bank_fd",
                "label": "Retirement payout FD",
                "current_value_inr": 3_500_000,
                "earmarked_goal": "Monthly income",
            }
        ],
    },
    "C002": {"liabilities_inr": 720_000},  # ₹15,000 EMI → a home loan
    "C010": {"liabilities_inr": 720_000},
    "C009": {"monthly_emi_inr": 15_000},  # ₹9 lakh loan now has an EMI
    "C007": {"equity_experience_years": 3, "liquid_emergency_inr": 800_000},
    "C008": {"rename_goal": "House down payment"},  # no dependents yet
}


def tax_slab_pct(annual_income_inr: float) -> int:
    """Illustrative marginal slab (0/10/20/30) for FD post-tax maths."""
    for ceiling, slab in _SLABS:
        if annual_income_inr <= ceiling:
            return slab
    return 30


def _rename_goal(client: dict[str, Any], new: str) -> None:
    old = client["goals"][0]["name"]
    client["goals"][0]["name"] = new
    for holding in client["existing_holdings"]:
        if holding.get("earmarked_goal") == old:
            holding["earmarked_goal"] = new


def audit_fields(client: dict[str, Any]) -> None:
    """Apply the audit fixes and new fields to one client, in place."""
    fixes = dict(_FIXES.get(client["client_id"], {}))
    added = fixes.pop("add_holdings", [])
    rename = fixes.pop("rename_goal", "")
    client.update(fixes)
    holdings = [*client["existing_holdings"], *added]
    if not any(h["instrument_type"] == "cash" for h in holdings):
        holdings.append(
            {
                "instrument_type": "cash",
                "label": "Savings account",
                "current_value_inr": client["liquid_emergency_inr"],
            }
        )
    client["existing_holdings"] = holdings
    if rename:
        _rename_goal(client, rename)
    client["tax_slab_pct"] = tax_slab_pct(client["annual_income_inr"])
    nominee = "on file" if client["nominee_present"] else "pending"
    client["prior_notes"] = [_NOTES[client["client_archetype"]], f"Nominee {nominee}."]
