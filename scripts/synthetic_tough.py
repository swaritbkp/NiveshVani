"""Five tough, multi-constraint households layered last on the synthetic clients.

Applied after `audit_fields`, so the seeded wealth stream (and C001's demo household) is
unchanged. Each slot keeps its archetype; profile, holdings and goals are replaced as a
whole, then the tax slab and notes are re-derived. Every person, firm and number here is
fictional; no real bank, insurer or employer is named.
"""

from __future__ import annotations

from typing import Any

try:
    from scripts.synthetic_audit import tax_slab_pct
except ModuleNotFoundError:  # run as `python scripts/build_synthetic_data.py`
    from synthetic_audit import tax_slab_pct  # type: ignore[no-redef]


def _h(kind: str, label: str, value: int, **extra: Any) -> dict[str, Any]:
    return {"instrument_type": kind, "label": label, "current_value_inr": value, **extra}


def _goal(name: str, cost: int, years: float, inflation: float, sip: int = 0) -> dict[str, Any]:
    return {
        "name": name,
        "today_cost_inr": cost,
        "years": years,
        "inflation_pct": inflation,
        "priority": 1,
        "current_monthly_sip_inr": sip,
    }


_SCHEMES = (
    "Large cap", "Flexi cap", "Mid cap", "Small cap", "Multi cap", "Focused", "Value",
    "ELSS", "Contra", "Large & mid cap", "Index", "Dividend yield", "Business cycle",
    "Momentum",
)  # fmt: skip
TOUGH: dict[str, dict[str, Any]] = {
    "C006": {  # Ludhiana auto-parts unit: business loan, ₹0 term cover, nominee missing
        "city": "Ludhiana",
        "age": 46,
        "occupation": "Auto-parts unit owner",
        "income_stability": "business_variable",
        "annual_income_inr": 3_800_000,
        "monthly_expenses_inr": 150_000,
        "monthly_emi_inr": 210_000,
        "liabilities_inr": 11_000_000,
        "business_liabilities_inr": 11_000_000,
        "term_cover_inr": 0,
        "term_under_mwp": False,
        "health_cover_inr": 1_000_000,
        "dependents": 3,
        "nominee_present": False,
        "drawdown_comfort_pct": 15,
        "equity_experience_years": 6,
        "liquid_emergency_inr": 600_000,
        "expected_lumpy_inflow_inr": 1_200_000,
        "existing_holdings": [
            _h("bank_fd", "Bank FD", 500_000),
            _h("mf_equity", "Flexi cap fund", 600_000, earmarked_goal="Son's college"),
            _h("mf_equity", "Small cap fund", 400_000, earmarked_goal="Business working capital"),
            _h("insurance_endowment", "Legacy endowment policy", 1_000_000),
            _h("cash", "Savings account", 600_000),
        ],
        "goals": [_goal("Son's college", 2_500_000, 4, 10, 10_000)],
    },
    "C003": {  # Retired engineer: wants 12% "safe" income, FDs in one bank, idle savings
        "age": 63,
        "occupation": "Retired engineer",
        "income_stability": "retired_pension",
        "annual_income_inr": 600_000,
        "monthly_pension_inr": 18_000,
        "monthly_expenses_inr": 68_000,
        "monthly_emi_inr": 0,
        "liabilities_inr": 0,
        "term_cover_inr": 0,
        "health_cover_inr": 500_000,
        "dependents": 1,
        "nominee_present": True,
        "liquid_emergency_inr": 2_000_000,
        "swp_corpus_inr": 5_000_000,
        "swp_monthly_need_inr": 50_000,
        "existing_holdings": [
            _h("bank_fd", "FDs at a single bank", 5_500_000, earmarked_goal="Monthly income"),
            _h("cash", "Savings account", 2_000_000),
        ],
        "goals": [_goal("Medical reserve", 500_000, 5, 10)],
    },
    "C004": {  # Over-confident salaried couple: 9/10 tolerance, low capacity, 14 funds
        "age": 37,
        "occupation": "Salaried couple (corporate)",
        "income_stability": "salaried_stable",
        "risk_profile": "High",
        "risk_tolerance_score": 9,
        "drawdown_comfort_pct": 10,
        "annual_income_inr": 4_200_000,
        "monthly_expenses_inr": 110_000,
        "monthly_emi_inr": 120_000,
        "liabilities_inr": 9_500_000,
        "term_cover_inr": 20_000_000,
        "health_cover_inr": 1_000_000,
        "dependents": 1,
        "nominee_present": True,
        "equity_experience_years": 3,
        "liquid_emergency_inr": 165_000,
        "existing_holdings": [
            *(
                _h(
                    "mf_equity",
                    f"{s} fund",
                    150_000 if i else 250_000,
                    held_months=8 if s == "Flexi cap" else 30,
                )
                for i, s in enumerate(_SCHEMES)
            ),
            _h("corporate_bond", "Unlisted NCD", 800_000, credit_rating="AA-", listed=False),
            _h("cash", "Savings account", 165_000),
        ],
        "goals": [_goal("Plot down payment", 1_500_000, 2, 6)],
    },
    "C005": {  # Joint family: land windfall, loss-anchored fund, 3 LIC plans, wedding soon
        "age": 52,
        "occupation": "Farmer (joint family)",
        "income_stability": "business_variable",
        "annual_income_inr": 1_100_000,
        "monthly_expenses_inr": 60_000,
        "monthly_emi_inr": 0,
        "liabilities_inr": 0,
        "term_cover_inr": 0,
        "health_cover_inr": 500_000,
        "dependents": 3,
        "nominee_present": True,
        "liquid_emergency_inr": 300_000,
        "expected_lumpy_inflow_inr": 6_500_000,
        "existing_holdings": [
            _h("bank_fd", "Bank FDs", 1_000_000, bank_count=3),
            _h("gold", "Family gold", 600_000),
            _h(
                "mf_equity",
                "Mid cap fund (2021 lump sum)",
                320_000,
                purchase_value_inr=500_000,
                held_months=44,
            ),
            *(
                _h(
                    "insurance_endowment",
                    f"Legacy endowment plan {n}",
                    400_000,
                    annual_premium_inr=60_000,
                    surrender_value_inr=280_000,
                    paid_up_value_inr=350_000,
                )
                for n in (1, 2, 3)
            ),
            _h("cash", "Savings account", 300_000),
        ],
        "goals": [
            _goal("Daughter's wedding", 2_000_000, 1.5, 6),
            _goal("Son's clinic", 3_500_000, 6, 7),
        ],
    },
    "C002": {  # Panipat exporter: accredited-investor scale, asks for fees, tips, Cat III
        "city": "Panipat",
        "age": 49,
        "occupation": "Textile exporter",
        "preferred_language": "hi-en",
        "income_stability": "business_variable",
        "annual_income_inr": 12_000_000,
        "monthly_expenses_inr": 300_000,
        "monthly_emi_inr": 0,
        "liabilities_inr": 0,
        "term_cover_inr": 50_000_000,
        "health_cover_inr": 2_500_000,
        "dependents": 2,
        "nominee_present": True,
        "equity_experience_years": 15,
        "drawdown_comfort_pct": 25,
        "liquid_emergency_inr": 1_500_000,
        "existing_holdings": [
            _h("mf_equity", "Flexi cap fund", 20_000_000),
            _h("mf_equity", "Large cap fund", 20_000_000),
            _h("mf_hybrid", "Balanced advantage fund", 20_000_000),
            _h("mf_debt", "Liquid fund (surplus parked)", 18_000_000),
            _h("bank_fd", "Bank FDs", 2_000_000, bank_count=4),
            _h("cash", "Savings account", 1_500_000),
        ],
        "goals": [_goal("Retirement", 50_000_000, 11, 6)],
    },
}
_NOTES = {
    "C006": "Business loan on the unit; no pure term cover yet; nominee to update.",
    "C003": "Wants a high fixed monthly income; FDs sit in one bank.",
    "C004": "Rates own risk 9/10; short goal and thin emergency cash.",
    "C005": "Land-sale money due; wedding in 18 months; anchored on an old loss.",
    "C002": "Large surplus; asks for paid advice and unlisted products.",
}


def tough_fields(client: dict[str, Any]) -> None:
    """Replace one tough slot's profile in place (no-op for every other client)."""
    cid = client["client_id"]
    if cid not in TOUGH:
        return
    client.update(TOUGH[cid])
    client["tax_slab_pct"] = tax_slab_pct(client["annual_income_inr"])
    nominee = "on file" if client["nominee_present"] else "pending"
    client["prior_notes"] = [_NOTES[cid], f"Nominee {nominee}."]
