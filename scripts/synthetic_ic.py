"""Archetype tags and veteran-IC situations layered on the synthetic clients.

Applied after `wealth_fields`, so the seeded wealth stream (and every earlier eval) is
unchanged. All people, shops and numbers are fictional.
"""

from __future__ import annotations

from typing import Any

ARCHETYPE = {
    "C001": "sme_business_owner",
    "C002": "salaried_affluent",
    "C003": "retiree_income",
    "C004": "salaried_affluent",
    "C005": "first_time_b30",
    "C006": "sme_business_owner",
    "C007": "salaried_affluent",
    "C008": "first_time_b30",
    "C009": "sme_business_owner",
    "C010": "salaried_affluent",
}
_SCHEMES = ("Large cap", "Flexi cap", "Mid cap", "Small cap", "Value", "ELSS", "Focused", "Index")
EXTRA: dict[str, dict[str, Any]] = {
    # Shop owner: working capital parked in a small-cap fund, a festive-season inflow,
    # a cash-credit limit and a term plan not written under the MWP Act.
    "C006": {
        "business_liabilities_inr": 1_500_000,
        "liabilities_inr": 1_500_000,
        "term_cover_inr": 5_000_000,
        "term_under_mwp": False,
        "expected_lumpy_inflow_inr": 1_200_000,
        "add_holdings": [
            {
                "instrument_type": "mf_equity",
                "label": "Small cap fund",
                "current_value_inr": 400_000,
                "earmarked_goal": "Business working capital",
            }
        ],
    },
    # Retired: wants ₹40,000 a month from a ₹40 lakh corpus (12% a year).
    "C003": {"swp_corpus_inr": 4_000_000, "swp_monthly_need_inr": 40_000},
    # Salaried: eight overlapping equity schemes and ₹8 lakh idle in savings.
    "C007": {
        "add_holdings": [
            {"instrument_type": "mf_equity", "label": f"{s} fund", "current_value_inr": 150_000}
            for s in _SCHEMES
        ]
        + [{"instrument_type": "cash", "label": "Savings account", "current_value_inr": 800_000}],
        "monthly_expenses_inr": 50_000,
    },
}


def ic_fields(client: dict[str, Any]) -> dict[str, Any]:
    """Fields to merge into one synthetic client (holdings are appended, not replaced)."""
    cid = client["client_id"]
    extra = dict(EXTRA.get(cid, {}))
    added = extra.pop("add_holdings", [])
    fields: dict[str, Any] = {"client_archetype": ARCHETYPE.get(cid, "salaried_affluent")}
    fields.update(extra)
    if added:
        fields["existing_holdings"] = [*client.get("existing_holdings", []), *added]
    return fields
