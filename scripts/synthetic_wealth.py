"""Synthetic household finances and holdings for the demo clients (no real people).

C001 ("Gurpreet S. · Ludhiana") is hand-built for the demo: FD- and endowment-heavy, a
5-year education goal, protection and nominee gaps, and an 8-month-old equity fund. It
also carries obviously synthetic identifiers (phone, PAN, email, folio, address) so the
Zero-PII audit has something real-looking to block.
"""

from __future__ import annotations

import random
from typing import Any

GURPREET: dict[str, Any] = {
    "dob": "1984-03-15",
    "phone": "9800000001",
    "email": "gurpreet.s@example.com",
    "pan": "ABCPS1234K",
    "address": "House 12, Model Town, Ludhiana",
    "family": [
        {"name": "Simran", "relation": "daughter", "age": 12},
        {"name": "Jasleen", "relation": "spouse", "age": 39},
    ],
    "income_stability": "business_variable",
    "annual_income_inr": 1_800_000,
    "monthly_expenses_inr": 70_000,
    "monthly_emi_inr": 15_000,
    "liquid_emergency_inr": 150_000,
    "liabilities_inr": 600_000,
    "term_cover_inr": 2_500_000,
    "health_cover_inr": 500_000,
    "dependents": 3,
    "risk_tolerance_score": 5,
    "drawdown_comfort_pct": 10,
    "equity_experience_years": 1,
    "nominee_present": False,
    "existing_holdings": [
        {
            "instrument_type": "bank_fd",
            "label": "Bank A FD",
            "current_value_inr": 600_000,
            "issuer": "Bank A",
            "nominee_present": False,
        },
        {
            "instrument_type": "bank_fd",
            "label": "Bank B FD",
            "current_value_inr": 200_000,
            "issuer": "Bank B",
        },
        {
            "instrument_type": "insurance_endowment",
            "label": "Endowment policy (LIC-type)",
            "current_value_inr": 350_000,
            "lock_in_years_left": 8,
            "liquidity_days": 30,
            "earmarked_goal": "Retirement top-up",
        },
        {
            "instrument_type": "corporate_bond",
            "label": "NBFC NCD",
            "current_value_inr": 100_000,
            "credit_rating": "AA",
            "listed": False,
        },
        {
            "instrument_type": "mf_equity",
            "label": "Flexi cap fund",
            "current_value_inr": 120_000,
            "earmarked_goal": "Daughter's education",
            "held_months": 8,
            "folio": "FOL-55120931",
        },
        {"instrument_type": "gold", "label": "Family gold (ETF)", "current_value_inr": 100_000},
        {"instrument_type": "cash", "label": "Savings account", "current_value_inr": 150_000},
    ],
    "goals": [
        {
            "name": "Daughter's education",
            "today_cost_inr": 800_000,
            "years": 5,
            "inflation_pct": 8,
            "priority": 1,
            "current_monthly_sip_inr": 5_000,
        },
        {
            "name": "Retirement top-up",
            "today_cost_inr": 3_000_000,
            "years": 18,
            "inflation_pct": 6,
            "priority": 2,
            "current_monthly_sip_inr": 8_000,
        },
    ],
}

STABILITY = {
    "Teacher": "salaried_stable",
    "Doctor": "salaried_stable",
    "Bank clerk": "salaried_stable",
    "IT engineer": "salaried_stable",
    "Govt officer": "salaried_stable",
    "Retired clerk": "retired_pension",
}
TOLERANCE = {"Conservative": 3, "Moderate": 5, "Moderately High": 7, "High": 8}


def wealth_fields(client: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    """Household finances for one client; C001 is fixed, the rest are seeded."""
    if client["client_id"] == "C001":
        return GURPREET
    income = rng.choice([600_000, 900_000, 1_200_000, 1_800_000, 2_400_000])
    expenses = round(income / 12 * rng.choice([0.45, 0.55, 0.65]), -3)
    fd = client["existing_fd_inr"]
    return {
        "income_stability": STABILITY.get(client["occupation"], "business_variable"),
        "annual_income_inr": income,
        "monthly_expenses_inr": expenses,
        "monthly_emi_inr": rng.choice([0, 0, 8_000, 15_000]),
        "liquid_emergency_inr": round(expenses * rng.choice([1, 3, 6, 8])),
        "liabilities_inr": rng.choice([0, 0, 300_000, 900_000]),
        "term_cover_inr": rng.choice([0, 5_000_000, 10_000_000]),
        "health_cover_inr": rng.choice([0, 500_000, 1_000_000]),
        "dependents": rng.choice([0, 1, 2, 3]),
        "risk_tolerance_score": TOLERANCE.get(client["risk_profile"], 5),
        "drawdown_comfort_pct": rng.choice([5, 10, 20, 25]),
        "equity_experience_years": rng.choice([0, 1, 3, 6]),
        "nominee_present": rng.random() < 0.7,
        "existing_holdings": [
            {"instrument_type": "bank_fd", "label": "Bank FD", "current_value_inr": fd},
            {
                "instrument_type": "mf_equity",
                "label": "Equity fund",
                "current_value_inr": rng.choice([0, 50_000, 150_000, 400_000]),
                "earmarked_goal": "Child education",
            },
        ],
        "goals": [
            {
                "name": "Child education",
                "today_cost_inr": rng.choice([800_000, 1_200_000, 1_500_000]),
                "years": rng.choice([5, 8, 12, 15]),
                "inflation_pct": 8,
                "priority": 1,
                "current_monthly_sip_inr": rng.choice([0, 2_000, 3_000, 5_000]),
            }
        ],
    }
