"""Empathy battlecards, product-nuance and IPS cards for the Moment Canvas.

The distributor sees "1. Validate -> 2. Reframe -> 3. Bridge Question"; the client sees
only an educational visual (no psychology tags). Product cards for PMS, AIF, a ticket
breach or a branch-head hand-off are never eligible for the Client View.
"""

from __future__ import annotations

from typing import Any

from backend.canvas_cards import Bar, CanvasCardEvent, ClientSafeView, DistributorView, safe_points
from backend.canvas_cards import local_title as _lt
from backend.wealth_math import (
    DEFAULT_EDUCATION_INFLATION_PCT,
    calc_post_tax_real_return,
    calc_required_monthly_sip,
    fmt_inr,
)

FD_RATE_PCT = 7.0
SLAB_PCT = 30.0
OBJECTION_DOCS = {
    "PB-OBJ-FD-01": "fd",
    "PB-OBJ-MKT-01": "market_fall",
    "PB-OBJ-DELAY-01": "delay",
    "CFP-INS-02": "lic",
}
PRODUCT_DOCS = {
    "PROD-FD-01": "bank_fd",
    "PROD-BOND-01": "corporate_bond",
    "PROD-MF-01": "mutual_fund",
    "PROD-SIF-01": "sif",
    "PROD-PMS-01": "pms",
    "PROD-AIF-01": "aif",
    "SEBI-TAX-01": "switch",
}
NEVER_CLIENT_ELIGIBLE = {"pms", "aif"}
BATTLE = {
    "fd": (
        "FD hi theek hai",
        "1. Validate: the FD kept the family safe -> 2. Reframe: after tax and education "
        "inflation it shrinks -> 3. Bridge Question",
        "Keep the FD for safety; shall we let a small SIP do the growing?",
    ),
    "market_fall": (
        "Market girega taan?",
        "1. Validate: the fear is real -> 2. Reframe: a fall buys more units in a SIP -> "
        "3. Bridge Question",
        "If prices dip, would buying more units each month feel fair?",
    ),
    "delay": (
        "Baad vich karange",
        "1. Validate: timing matters -> 2. Reframe: waiting raises the monthly amount -> "
        "3. Bridge Question",
        "Would a small start now, one decision at a time, feel easier?",
    ),
    "lic": (
        "LIC policy di gal",
        "1. Validate: the policy protected the family -> 2. Reframe: compare surrender vs "
        "paid-up, never blind -> 3. Bridge Question",
        "Shall we first check the policy's paid-up value together, with no rush?",
    ),
}
PRODUCT_EDU = {
    "bank_fd": ("Bank FD", ["Safety and fixed interest", "Insured up to ₹5 lakh per bank"]),
    "corporate_bond": ("Bonds", ["Check rating and yield to maturity", "Match maturity to goal"]),
    "mutual_fund": ("Mutual funds", ["Category by horizon", "Riskometer shown before investing"]),
    "sif": ("Specialised Investment Funds", ["₹10 lakh minimum", "Higher-risk strategies"]),
    "pms": ("Portfolio Management Services", ["₹50 lakh minimum", "Held in your own demat"]),
    "aif": ("Alternative Investment Funds", ["₹1 crore minimum", "Long lock-in periods"]),
    "switch": ("Before any switch", ["Tax on gains under 12 months", "Exit load may apply"]),
}


def _fd_bars() -> list[Bar]:
    post_tax = round(FD_RATE_PCT * (1 - SLAB_PCT / 100), 2)
    real = calc_post_tax_real_return(FD_RATE_PCT, SLAB_PCT, DEFAULT_EDUCATION_INFLATION_PCT)
    return [
        Bar(
            label=f"FD after tax ({FD_RATE_PCT:g}% at {SLAB_PCT:g}% slab)",
            value_text=f"{post_tax:g}%",
            pct=post_tax * 10,
            tone="neutral",
        ),
        Bar(
            label="Education inflation",
            value_text=f"{DEFAULT_EDUCATION_INFLATION_PCT:g}%",
            pct=DEFAULT_EDUCATION_INFLATION_PCT * 10,
            tone="warn",
        ),
        Bar(label="Real return after inflation", value_text=f"{real:g}%", tone="warn"),
    ]


def _rca_bars() -> list[Bar]:
    return [
        Bar(label="₹10,000 SIP at price ₹100", value_text="100 units", pct=80.0),
        Bar(
            label="₹10,000 SIP after a fall to ₹80", value_text="125 units", pct=100.0, tone="good"
        ),
        Bar(label="Average cost over 3 months (100, 80, 100)", value_text="₹92.31"),
    ]


def _delay_bars(goal: dict[str, Any] | None) -> list[Bar]:
    target = float((goal or {}).get("inflation_adjusted_target_inr", 10_00_000))
    years = max(3.0, float((goal or {}).get("years", 7)))
    now = calc_required_monthly_sip(target, years, 10.0)
    later = calc_required_monthly_sip(target, years - 2, 10.0)
    return [
        Bar(
            label=f"Start now ({years:g} years)",
            value_text=f"₹{fmt_inr(now)}/mo",
            pct=round(now / later * 100, 1),
        ),
        Bar(
            label=f"Start 2 years later ({years - 2:g} years)",
            value_text=f"₹{fmt_inr(later)}/mo",
            pct=100.0,
            tone="warn",
        ),
    ]


def _lic_points() -> list[Bar]:
    return [
        Bar(label="Your policy protected the family", value_text="Keep that strength"),
        Bar(label="Compare surrender value and paid-up value", value_text="Before any change"),
        Bar(label="Check life cover separately", value_text="Term cover need"),
    ]


def empathy_card(kind: str, goal: dict[str, Any] | None, lang: str) -> CanvasCardEvent:
    label, cue, bridge = BATTLE[kind]
    bars = {
        "fd": _fd_bars,
        "market_fall": _rca_bars,
        "lic": _lic_points,
    }.get(kind, lambda: _delay_bars(goal))()
    visual = "key_points" if kind == "lic" else "comparison_bars"
    titles = {
        "fd": "Your FD's real growth vs education costs",
        "market_fall": "How a monthly SIP handles a market fall",
        "delay": "What waiting does to the monthly amount",
        "lic": "Building on your policy, step by step",
    }
    doc = next(d for d, k in OBJECTION_DOCS.items() if k == kind)
    return CanvasCardEvent(
        card_id=f"empathy_{kind}",
        card_type="empathy_battlecard",
        client_view_eligible=True,
        citations=[doc, "EMP-CORE-01", "WM-TRUTH-01"],
        distributor_view=DistributorView(
            headline=f'Heard: "{label}"', empathy_cue=cue, bridge_question=bridge, metrics=bars
        ),
        client_safe_view=ClientSafeView(
            title_en=titles[kind],
            title_local=_lt(lang, "ਕੋਈ ਜਲਦੀ ਨਹੀਂ, ਇੱਕ ਕਦਮ", "कोई जल्दी नहीं, एक कदम", titles[kind]),
            subtitle_en="One decision at a time, with no rush.",
            visual_type=visual,  # type: ignore[arg-type]
            bars_or_points=safe_points(bars),
        ),
    )


def product_card(
    product: str, result: dict[str, Any] | None, doc_ids: list[str], lang: str
) -> CanvasCardEvent:
    """Eligibility (result given) or search education (result None) for one product."""
    name, points = PRODUCT_EDU[product]
    result = result or {}
    record = result.get("record_status", "eligible")
    escalate = bool(result.get("escalation_required")) or record in {"blocked", "escalate"}
    eligible = not escalate and product not in NEVER_CLIENT_ELIGIBLE
    alert = ""
    if escalate or product in NEVER_CLIENT_ELIGIBLE:
        alert = f"{name}: outside MFD scope or ticket rule; hand off to the branch head."
    notes = result.get("reasons", []) + result.get("risk_notes", []) + result.get("tax_notes", [])
    metrics = [Bar(label=f"Note {i + 1}", value_text=n) for i, n in enumerate(notes[:5])]
    return CanvasCardEvent(
        card_id=f"product_{product}",
        card_type="product_nuance",
        client_view_eligible=eligible,
        citations=list(dict.fromkeys(result.get("doc_ids", []) + doc_ids))[:4],
        distributor_view=DistributorView(
            headline=f"{name}: {record}",
            empathy_cue="Acknowledge the wish warmly; explain the rule plainly.",
            bridge_question="What would this money need to do for the family?",
            guardrail_alert=alert,
            metrics=metrics or [Bar(label=p, value_text="") for p in points],
        ),
        client_safe_view=ClientSafeView(
            title_en=f"{name}: what to know",
            title_local=_lt(lang, "ਜਾਣਨ ਯੋਗ ਗੱਲਾਂ", "जानने योग्य बातें", f"{name}: what to know"),
            visual_type="key_points",
            bars_or_points=safe_points([Bar(label=p, value_text="") for p in points]),
        ),
    )


def handoff_card(task: dict[str, Any], lang: str) -> CanvasCardEvent:
    product = str(task.get("product_requested") or "Request")[:40]
    return CanvasCardEvent(
        card_id="product_branch_handoff",
        card_type="product_nuance",
        client_view_eligible=False,
        citations=["SEBI-BOUND-01", "PROD-PMS-01"],
        distributor_view=DistributorView(
            headline=f"Branch-head hand-off: {product}",
            empathy_cue="Thank them for the trust; a specialist will take this forward.",
            bridge_question="May I ask my branch head to call you this week?",
            guardrail_alert=f"Escalated ({task.get('task_id', 'task')}): outside MFD scope.",
        ),
        client_safe_view=ClientSafeView(
            title_en="A specialist will follow up",
            title_local=_lt(
                lang, "ਮਾਹਿਰ ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਕਰਨਗੇ", "विशेषज्ञ आपसे बात करेंगे", "A specialist will follow up"
            ),
            visual_type="key_points",
            bars_or_points=[Bar(label="Your request is noted", value_text="No rush")],
        ),
    )


def ips_card(payload: dict[str, Any], lang: str) -> CanvasCardEvent:
    ips, schedule = payload.get("ips", {}), payload.get("review_schedule", {})
    risk = ips.get("risk", {})
    cadence = [
        Bar(label=str(i.get("cadence", "")), value_text=str(i.get("focus", "")))
        for i in schedule.get("items", [])
    ]
    return CanvasCardEvent(
        card_id="ips_summary",
        card_type="ips_summary",
        client_view_eligible=True,
        citations=["CFP-IPS-01", "CFP-ALLOC-01", "SEBI-SUIT-01"],
        distributor_view=DistributorView(
            headline=f"IPS · binding risk {risk.get('effective', 'n/a')} "
            f"({risk.get('binding_constraint', 'n/a')}) · ±{ips.get('drift_band_pct', 5):g}% bands",
            empathy_cue="Read the purpose aloud; let the client correct it.",
            bridge_question="Shall we meet every quarter to keep this on track?",
            guardrail_alert=" · ".join(ips.get("prerequisites", [])[:3]),
            metrics=cadence,
        ),
        client_safe_view=ClientSafeView(
            title_en="Your family's money plan, reviewed regularly",
            title_local=_lt(lang, "ਤੁਹਾਡੀ ਯੋਜਨਾ ਅਤੇ ਸਮੀਖਿਆ", "आपकी योजना और समीक्षा", "Your plan"),
            subtitle_en=str(ips.get("purpose", ""))[:160],
            visual_type="review_cadence",
            bars_or_points=safe_points(cadence),
        ),
    )
