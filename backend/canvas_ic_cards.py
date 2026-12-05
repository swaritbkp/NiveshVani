"""Moment Canvas cards for the veteran-IC rules (`evaluate_ic_rules` tool results).

Five deterministic cards, one per topic. The distributor sees the finding, the empathy
cue and a bridge question; the client sees plain-language points or bars with no
product jargon, no rule names and no coaching words.
"""

from __future__ import annotations

from typing import Any

from backend.canvas_cards import Bar, CanvasCardEvent, ClientSafeView, DistributorView, safe_points
from backend.canvas_cards import local_title as _lt
from backend.wealth_math import fmt_inr

BUCKET_LABELS = {
    "liquid_debt_2_3y": "Next 2-3 years of income",
    "hybrid_medium_term": "Years 4-7",
    "growth_long_term": "Year 8 onwards",
}
TOPIC_META = {  # topic: (card_id, card_type, client title, local pa, local hi)
    "sme": (
        "ic_sme_ringfence",
        "portfolio_benchmark",
        "Business money and family goals, kept apart",
        "ਕਾਰੋਬਾਰ ਤੇ ਘਰ ਦਾ ਪੈਸਾ ਵੱਖ",
        "कारोबार और घर का पैसा अलग",
    ),
    "swp": (
        "ic_swp_bucket",
        "goal_math",
        "A steady monthly income in three parts",
        "ਤਿੰਨ ਹਿੱਸਿਆਂ ਵਿੱਚ ਮਹੀਨੇ ਦੀ ਆਮਦਨ",
        "तीन हिस्सों में महीने की आमदनी",
    ),
    "disposition": (
        "empathy_disposition",
        "empathy_battlecard",
        "Judging a fund by today's goal",
        "ਅੱਜ ਦੇ ਟੀਚੇ ਨਾਲ ਫ਼ੰਡ ਦੀ ਪਰਖ",
        "आज के लक्ष्य से फ़ंड की परख",
    ),
    "thematic": (
        "ic_thematic_nav",
        "product_nuance",
        "Unit price is not the same as value",
        "ਯੂਨਿਟ ਦੀ ਕੀਮਤ ਤੇ ਮੁੱਲ",
        "यूनिट की कीमत और मूल्य",
    ),
    "hygiene": (
        "ic_portfolio_hygiene",
        "portfolio_benchmark",
        "Fewer funds, a clearer picture",
        "ਘੱਟ ਫ਼ੰਡ, ਸਾਫ਼ ਤਸਵੀਰ",
        "कम फ़ंड, साफ़ तस्वीर",
    ),
}
CLIENT_POINTS = {
    "sme": [
        "Money the shop needs stays ready, not in market-linked funds",
        "A large amount can move into growth in monthly steps",
        "A term plan can be written so its payout stays with the family",
    ],
    "disposition": [
        "What we paid is history; the goal ahead decides",
        "Tax and exit charges are checked before any change",
        "No rush: one decision at a time",
    ],
    "swp": [
        "Two to three years of income kept in steady funds",
        "The middle years in balanced funds",
        "The rest left to grow for later years",
    ],
    "hygiene": [
        "A few well-chosen funds are easier to track",
        "Extra cash can earn more while staying easy to reach",
        "Every fund should have one clear job",
    ],
}
EMPATHY = {
    "sme": (
        "Respect the dukaan first: its cash flow feeds the family.",
        "Which part of this money must stay ready for the business?",
    ),
    "swp": (
        "Honour the wish for a steady income; show the corpus lasting.",
        "Would a smaller monthly amount that lasts longer feel safer?",
    ),
    "disposition": (
        "1. Validate: nobody likes booking a loss -> 2. Reframe: judge today's goal fit "
        "-> 3. Bridge Question",
        "If you had this money in cash today, would you buy this fund again?",
    ),
    "thematic": (
        "Enjoy the excitement; keep the theme small and the goals safe.",
        "Shall we keep this to a small slice and protect the core goal?",
    ),
    "hygiene": (
        "No blame for past choices; tidy up together.",
        "Which fund is doing which job for you?",
    ),
}


def _metrics(payload: dict[str, Any]) -> list[Bar]:
    return [
        Bar(label=f["headline"], value_text=f["detail"][:140], tone="warn")
        for f in payload.get("findings", [])[:4]
    ]


def _swp_bars(payload: dict[str, Any]) -> list[Bar]:
    swp = payload.get("swp") or {}
    buckets = swp.get("buckets_inr") or {}
    total = max(sum(buckets.values()), 1)
    bars = [
        Bar(label=BUCKET_LABELS[k], value_text=f"₹{fmt_inr(v)}", pct=round(v / total * 100, 1))
        for k, v in buckets.items()
        if k in BUCKET_LABELS
    ]
    rate = swp.get("annual_withdrawal_rate_pct")
    if rate is not None:
        tone = "good" if swp.get("sustainable") else "warn"
        bars.append(Bar(label="Yearly withdrawal", value_text=f"{rate:g}% of savings", tone=tone))
    return bars


def _nav_bars() -> list[Bar]:
    return [
        Bar(label="₹10,000 at ₹10 a unit", value_text="1,000 units", pct=50.0),
        Bar(label="₹10,000 at ₹100 a unit", value_text="100 units", pct=50.0),
        Bar(label="If markets rise 10%", value_text="Both gain ₹1,000", tone="good"),
    ]


def _client_points(topic: str, payload: dict[str, Any]) -> tuple[str, list[Bar]]:
    if topic == "swp" and payload.get("swp"):
        return "allocation_bars", _swp_bars(payload)
    if topic == "thematic":
        return "comparison_bars", _nav_bars()
    return "key_points", [Bar(label=p, value_text="") for p in CLIENT_POINTS[topic]]


def ic_card(payload: dict[str, Any], lang: str) -> CanvasCardEvent | None:
    """One card for an `evaluate_ic_rules` result; None for an unknown topic."""
    topic = str(payload.get("topic", ""))
    if topic not in TOPIC_META:
        return None
    card_id, card_type, title, pa, hi = TOPIC_META[topic]
    cue, bridge = EMPATHY[topic]
    findings = payload.get("findings", [])
    visual, points = _client_points(topic, payload)
    pending = bool(payload.get("pending"))  # fast-path card: the rules engine has not run yet
    verdict = "verifying with the rules engine" if pending else "no flags"
    headline = findings[0]["headline"] if findings else f"IC check ({topic}): {verdict}"
    return CanvasCardEvent(
        card_id=card_id,
        card_type=card_type,  # type: ignore[arg-type]
        client_view_eligible=True,
        citations=list(payload.get("cite") or ["IC-MYTH-01"])[:4],
        distributor_view=DistributorView(
            headline=headline,
            empathy_cue=cue,
            bridge_question=bridge,
            metrics=_metrics(payload)
            or [Bar(label="Verifying" if pending else "All clear", value_text="")],
        ),
        client_safe_view=ClientSafeView(
            title_en=title,
            title_local=_lt(lang, pa, hi, title),
            subtitle_en="Illustrative, for discussion only.",
            visual_type=visual,  # type: ignore[arg-type]
            bars_or_points=safe_points(points),
        ),
    )
