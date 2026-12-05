"""Tab 2 wealth cards: Portfolio Benchmark vs Goals, IPS & Review Schedule, warm recap.

Everything is computed deterministically from the CRM record. The recap is written with
the `CLIENT_REF` placeholder (the form any external API would be allowed to see) and
rehydrated with the client's first name only for the distributor's local screen.
"""

from __future__ import annotations

from typing import Any

from backend.config import Settings
from backend.pii_vault import SessionVault, assert_zero_pii_outbound, rehydrate_for_local_ui
from backend.tool_context import ToolError
from backend.wealth_advisory import benchmark_portfolio_vs_goals, compute_risk_profile
from backend.wealth_guardrails import FIXES, wealth_screen
from backend.wealth_ips import build_ips_and_review_schedule
from backend.wealth_math import fmt_inr
from backend.wealth_models import GoalFunding, HouseholdFinancialProfile
from backend.wealth_tools import profile_from_client

WEALTH_RECAP = {
    "pa_romanized": "Sat Sri Akal {ref} ji! Tuhadi FD te policy ne parivaar nu suraksha "
    "ditti hai, eh mazboot neev hai. {goal} da goal (₹{target}) hune {funded}% tayyar hai; "
    "₹{extra} mahina hor SIP naal, ja ₹{stepup} ton shuru karke har saal 10% vadha ke, poora "
    "ho sakda hai. Agli review 3 mahine baad. Mutual fund nivesh bazaar de jokham de adheen "
    "han; return pakke nahi hunde.",
    "pa_native": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ {ref} ਜੀ! ਤੁਹਾਡੀ FD ਅਤੇ ਪਾਲਿਸੀ ਨੇ ਪਰਿਵਾਰ ਨੂੰ ਸੁਰੱਖਿਆ ਦਿੱਤੀ ਹੈ, "
    "ਇਹ ਮਜ਼ਬੂਤ ਨੀਂਹ ਹੈ। {goal} ਦਾ ਟੀਚਾ (₹{target}) ਹੁਣ {funded}% ਤਿਆਰ ਹੈ; ₹{extra} ਮਹੀਨਾ ਹੋਰ "
    "SIP ਨਾਲ, ਜਾਂ ₹{stepup} ਤੋਂ ਸ਼ੁਰੂ ਕਰਕੇ ਹਰ ਸਾਲ 10% ਵਧਾ ਕੇ, ਪੂਰਾ ਹੋ ਸਕਦਾ ਹੈ। ਅਗਲੀ ਸਮੀਖਿਆ "
    "3 ਮਹੀਨੇ ਬਾਅਦ। ਮਿਊਚਲ ਫੰਡ ਨਿਵੇਸ਼ ਬਾਜ਼ਾਰ ਦੇ ਜੋਖਮ ਦੇ ਅਧੀਨ ਹਨ; ਰਿਟਰਨ ਪੱਕੇ ਨਹੀਂ ਹੁੰਦੇ।",
    "hi_romanized": "Namaste {ref} ji! Aapki FD aur policy ne parivaar ko suraksha di hai, "
    "yeh mazboot neev hai. {goal} ka lakshya (₹{target}) abhi {funded}% taiyaar hai; "
    "₹{extra} mahina aur SIP se, ya ₹{stepup} se shuru karke har saal 10% badhakar, poora "
    "ho sakta hai. Agli review 3 mahine baad. Mutual fund nivesh bazaar jokhimon ke adheen "
    "hain; return pakke nahi hote.",
    "hi_native": "नमस्ते {ref} जी! आपकी FD और पॉलिसी ने परिवार को सुरक्षा दी है, यह मज़बूत नींव "
    "है। {goal} का लक्ष्य (₹{target}) अभी {funded}% तैयार है; ₹{extra} महीना और SIP से, या "
    "₹{stepup} से शुरू करके हर साल 10% बढ़ाकर, पूरा हो सकता है। अगली समीक्षा 3 महीने बाद। "
    "म्यूचुअल फंड निवेश बाज़ार जोखिमों के अधीन हैं; रिटर्न पक्के नहीं होते।",
}


def benchmark_card(p: HouseholdFinancialProfile) -> dict[str, Any]:
    """Portfolio Benchmark vs Goals: allocation vs target, flags and per-goal funding."""
    risk = compute_risk_profile(p)
    report = benchmark_portfolio_vs_goals(p)
    return {
        "client_ref": p.client_ref,
        "risk": {
            "capacity": risk.capacity,
            "tolerance": risk.tolerance,
            "effective": risk.effective,
            "binding_constraint": risk.binding_constraint,
            "required_return_exceeds_effective": risk.risk_required_exceeds_effective,
        },
        "total_value_inr": report.total_value_inr,
        "allocation": [
            {
                "asset_class": c,
                "actual_pct": report.actual_allocation_pct[c],
                "target_pct": report.target_allocation_pct[c],
                "drift_pct": report.drift_pct[c],
            }
            for c in report.actual_allocation_pct
        ],
        "drift_breaches": report.drift_breaches,
        "concentration_flags": report.concentration_flags,
        "protection_flags": report.protection_flags,
        "goals": [g.model_dump() for g in report.goals],
        "assumptions_note": report.assumptions_note,
        "doc_ids": ["CFP-ALLOC-01", "CFP-HIER-01", "WM-TRUTH-01"],
    }


def ips_card(p: HouseholdFinancialProfile, settings: Settings) -> dict[str, Any]:
    """IPS & Review Schedule card (±5% bands, prerequisites, cadence, disclosure)."""
    ips, schedule = build_ips_and_review_schedule(
        p, settings.distributor_arn, settings.distributor_euin
    )
    return {"ips": ips.model_dump(), "review_schedule": schedule.model_dump()}


def _recap(goal: GoalFunding | None, vault: SessionVault) -> dict[str, Any]:
    if goal is None:
        return {"template": {}, "local": {}}
    fields = {
        "ref": "CLIENT_REF",
        "goal": goal.goal,
        "target": fmt_inr(goal.inflation_adjusted_target_inr),
        "funded": f"{goal.funded_ratio_pct:g}",
        "extra": fmt_inr(goal.additional_monthly_sip_inr),
        "stepup": fmt_inr(goal.step_up_10pct_sip_inr),
    }
    template = {k: v.format(**fields) for k, v in WEALTH_RECAP.items()}
    safe = assert_zero_pii_outbound(template, boundary="wealth_recap_template", session_vault=vault)
    local = {k: rehydrate_for_local_ui(v, vault) for k, v in safe.items()}
    return {"template": safe, "local": local}


def wealth_section(
    client: dict[str, Any], transcript_text: str, settings: Settings
) -> dict[str, Any] | None:
    """All Tab 2 wealth cards for one client, or None when the profile is incomplete."""
    vault = SessionVault()
    vault.register_client(client)
    try:
        profile = profile_from_client(client)
    except ToolError:
        return None
    bench = benchmark_card(profile)
    first = benchmark_portfolio_vs_goals(profile).goals
    flags = wealth_screen(transcript_text)
    return {
        "portfolio_benchmark": bench,
        "ips_review": ips_card(profile, settings),
        "recap": _recap(first[0] if first else None, vault),
        "flags": [{"rule": r, "fix": FIXES[r][0], "doc_id": FIXES[r][1]} for r in flags.rules],
    }
