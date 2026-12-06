"""Ethical deal closure: deterministic buying signals, a micro-commitment bridge and a plan card.

When the client signals readiness ("theek hai", "shuru kar sakte hain", "5000 ho jayega",
"step-up better hai", "aaj start karein"), or comes back after an objection was answered,
the engine stops the explaining and helps the distributor lock a small, reversible first
step: a starter SIP with a 10% yearly step-up, sized from the same wealth_math numbers the
client sees, plus one action today (KYC, nominee or SIP mandate). It never promises returns
and never pressures: amounts come from the client's own words or the goal maths.
"""

from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from backend.canvas_cards import Bar, CanvasCardEvent, ClientSafeView, DistributorView, local_title
from backend.canvas_session import emit_card
from backend.native_numbers import spell_to_digits
from backend.observability import get_logger
from backend.session_controls import active_step
from backend.wealth_math import fmt_inr
from backend.what_if import WhatIfRequest, what_if

if TYPE_CHECKING:
    from backend.session import SessionRuntime
    from backend.tool_context import SessionContext

STEP_UP_PCT = 10
REVIEW_DAYS = 90
MAX_SESSIONS = 500
_AMOUNT = r"(?:₹\s*)?(?<!\d)(\d{1,2}(?:,\d{3})+|\d{3,6})(?!\d)"  # never a slice of 5000000
_OK = r"\s*(?:di|ki|da|ka)?\s*(?:sip\s*)?(?:ho ja(?:yega|uga|vega)|chal ja(?:yega|uga)|kar sak)"
_START = (
    r"\baaj (?:hi )?(?:start|shuru)|shuru kar (?:sakte|sakde|do|dyo)"
    r"|ਅੱਜ (?:ਹੀ )?(?:ਸ਼ੁਰੂ|ਸਟਾਰਟ)|आज (?:ही )?(?:शुरू|स्टार्ट)"
)
_AGREE = (  # Vertex transcribes Punjabi in Gurmukhi: "ਠੀਕ ਹੈ ਜੀ, ਪਰ 8610 ਦੀ ਥਾਂ 5000 ਦੀ ਸਿਪ ਰੱਖੋ"
    r"\btheek (?:hai|ae|aa|ho)\b|\bchalo (?:karo|kar do|ji)\b|\bpakka\b"
    r"|ਠੀਕ (?:ਹੈ|ਏ|ਆ|ਹੋ)|ਚਲੋ (?:ਕਰੋ|ਜੀ)|ਪੱਕਾ|ठीक (?:है|हो)|चलो (?:करो|जी)|पक्का"
)
# Hesitation or an objection in the same line is never read as readiness ("FD hi theek hai").
NOT_READY = re.compile(
    r"\bfd hi\b|\bnahi?n?\b|baad (?:vich|mein)|soch|\bdar|ghabra|chinta|\bgir|\bloss\b"
    r"|ਐੱ?ਫ\.?\s?ਡੀ\.? ਹੀ|एफ\.?\s?डी\.? ही|ਨਹੀਂ|नहीं|ਬਾਅਦ ਵਿੱਚ|बाद में|ਸੋਚ|सोच"
    r"|ਡਰ|डर|ਘਬਰਾ|घबरा|ਚਿੰਤਾ|चिंता|ਡਿੱਗ|ਗਿਰ|गिर|ਘਾਟਾ|घाटा",
    re.I,
)
SIGNALS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (kind, re.compile(pattern, re.I))
    for kind, pattern in (
        ("amount_ok", _AMOUNT + _OK),
        ("start_today", _START),
        ("step_up_ok", r"step[- ]?up (?:better|changa|theek|sahi)"),
        ("agree", _AGREE),
    )
)
OBJECTION_CARDS = ("empathy_",)
WHISPER = "Buying signal—lock ₹{amount} starter SIP + {step}% step-up today; confirm nominee."
ACTIONS = ("Add nominee", "KYC check", "SIP mandate")


@dataclass(frozen=True)
class BuyingSignal:
    kind: str  # amount_ok | start_today | step_up_ok | agree | stall_recovery
    amount_inr: int | None = None


log = get_logger("closure")
CLOSURES: OrderedDict[str, dict[str, Any]] = OrderedDict()


def detect_buying_signal(text: str, objection_resolved: bool = False) -> BuyingSignal | None:
    """First matching signal; an agreement right after an answered objection is stall recovery."""
    if NOT_READY.search(text or ""):
        return None
    for kind, pattern in SIGNALS:
        match = pattern.search(text or "")
        if match is None:
            continue
        amount = int(match.group(1).replace(",", "")) if kind == "amount_ok" else None
        if kind == "agree" and objection_resolved:
            kind = "stall_recovery"
        return BuyingSignal(kind, amount)
    return None


def stated_amount(text: str) -> int | None:
    """The last plausible monthly amount the client named (₹500 to ₹5 lakh)."""
    nums = [int(n.replace(",", "")) for n in re.findall(_AMOUNT, spell_to_digits(text or ""))]
    nums = [n for n in nums if 500 <= n <= 500_000]
    return nums[-1] if nums else None


def micro_commitment_bridge(seed: dict[str, Any], stated: int | None) -> dict[str, Any]:
    """Starter SIP + 10% step-up from the goal maths (e.g. ₹8,610 flat → ₹5,000 or ₹7,156)."""
    base = WhatIfRequest(**{**seed, "step_up_pct": float(STEP_UP_PCT)})
    sizing = what_if(base)
    flat, step = int(sizing["required_flat_sip_inr"]), int(sizing["required_step_up_sip_inr"])
    starter = stated if stated and stated < max(step, 1) else max(step, 500)
    starter = max(1_000, min(500_000, starter))
    funded = what_if(base.model_copy(update={"monthly_sip_inr": float(starter)}))
    return {
        "required_flat_sip_inr": flat,
        "full_step_up_sip_inr": step,
        "starter_sip_inr": starter,
        "step_up_pct": STEP_UP_PCT,
        "options_inr": sorted({starter, step}),
        "funded_pct_with_starter": funded["funded_pct"],
        "seed": {**seed, "monthly_sip_inr": float(starter), "step_up_pct": float(STEP_UP_PCT)},
    }


def first_action(nominee_ok: bool) -> str:
    return "KYC check and SIP mandate" if nominee_ok else "Add nominee, then KYC and SIP mandate"


def build_plan(
    goal: str, bridge: dict[str, Any], nominee_ok: bool, today: date | None = None
) -> dict[str, Any]:
    review = (today or date.today()) + timedelta(days=REVIEW_DAYS)
    return {
        "agreed_goal": goal,
        "starter_sip_inr": bridge["starter_sip_inr"],
        "step_up_pct": bridge["step_up_pct"],
        "first_action_today": first_action(nominee_ok),
        "next_review_date": review.isoformat(),
        "funded_pct_with_starter": bridge.get("funded_pct_with_starter"),
    }


def plan_lines(plan: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        ("Agreed goal", str(plan["agreed_goal"])),
        (
            "Starter SIP + yearly step-up",
            f"₹{fmt_inr(plan['starter_sip_inr'])}/month, +{plan['step_up_pct']}% each year",
        ),
        ("First action today", str(plan["first_action_today"])),
        ("Next review", str(plan["next_review_date"])),
    ]


def closure_card(plan: dict[str, Any], seed: dict[str, Any], lang: str) -> CanvasCardEvent:
    bars = [Bar(label=k, value_text=v) for k, v in plan_lines(plan)]
    amount = fmt_inr(plan["starter_sip_inr"])
    return CanvasCardEvent(
        card_id="closure_plan",
        card_type="closure_plan",
        client_view_eligible=True,
        what_if_seed=seed,
        citations=["WM-TRUTH-01", "CFP-HIER-01"],
        distributor_view=DistributorView(
            headline=f"Ready to close: ₹{amount} starter SIP + {plan['step_up_pct']}% step-up",
            empathy_cue="Thank them; read back amount, date and nominee.",
            bridge_question="Shall we finish the nominee and KYC step now?",
            metrics=bars,
        ),
        client_safe_view=ClientSafeView(
            title_en="Your plan, agreed today",
            title_local=local_title(lang, "ਅੱਜ ਦੀ ਪੱਕੀ ਯੋਜਨਾ", "आज की पक्की योजना", "Your plan"),
            subtitle_en="A small start that rises each year; you can pause or change it anytime.",
            visual_type="key_points",
            bars_or_points=bars,
        ),
    )


def _goal_seed(ctx: SessionContext) -> dict[str, Any] | None:
    card = next((c for c in reversed(ctx.canvas.cards) if c.get("what_if_seed")), None)
    return dict(card["what_if_seed"]) if card else None


def _remember(session_id: str, plan: dict[str, Any]) -> None:
    CLOSURES[session_id] = plan
    CLOSURES.move_to_end(session_id)
    while len(CLOSURES) > MAX_SESSIONS:
        CLOSURES.popitem(last=False)


async def on_client_line(
    rt: SessionRuntime, text: str, silent: bool = False
) -> BuyingSignal | None:
    """Live hook: on a buying signal, emit the closure card and one short nudge."""
    ctx = rt.ctx
    resolved = any(c["card_id"].startswith(OBJECTION_CARDS) for c in ctx.canvas.cards)
    signal = detect_buying_signal(text, resolved)
    seed = _goal_seed(ctx)
    if signal is None or seed is None:
        return signal
    bridge = micro_commitment_bridge(seed, signal.amount_inr or stated_amount(text))
    nominee_ok = (ctx.canvas.ribbon or {}).get("nominee_status") != "missing"
    goal = ctx.canvas.goal.get("goal", "Family goal") if ctx.canvas.goal else "Family goal"
    plan = build_plan(str(goal), bridge, nominee_ok)
    previous = CLOSURES.get(ctx.session_id)
    _remember(ctx.session_id, plan)
    await emit_card(ctx, closure_card(plan, bridge["seed"], ctx.language))
    if not silent and (previous is None or previous["starter_sip_inr"] != plan["starter_sip_inr"]):
        line = WHISPER.format(amount=fmt_inr(plan["starter_sip_inr"]), step=STEP_UP_PCT)
        await rt.whisper(line, "buying_signal", 0.0)
    return signal


async def closure_hook(rt: SessionRuntime, text: str) -> None:
    """Never lets a closure failure reach the voice path."""
    try:
        if await on_client_line(rt, text) is None:
            await active_step(rt)
    except Exception:  # pragma: no cover - defensive
        log.warning("closure hook skipped")


def closure_for(session_id: str) -> dict[str, Any] | None:
    return CLOSURES.get(session_id or "")


def plan_for_draft(draft: dict[str, Any], live: dict[str, Any] | None) -> dict[str, Any]:
    """The plan as approved in Tab 2: the edited SIP amount wins over the live estimate."""
    f = draft.get("fields") or {}
    goal = f"{f.get('goal', 'Goal')}: ₹{fmt_inr(f.get('goal_amount_inr', 0))} in {f.get('years')}y"
    bridge = {"starter_sip_inr": int(f.get("sip_amount_inr", 0)), "step_up_pct": STEP_UP_PCT}
    nominee_ok = not live or "nominee" not in str(live.get("first_action_today", "")).lower()
    plan = build_plan(goal, bridge, nominee_ok)
    plan["sip_date"] = int(f.get("sip_date", 5))
    plan["funded_pct_with_starter"] = (live or {}).get("funded_pct_with_starter")
    return plan


def recap_line(plan: dict[str, Any]) -> str:
    """One closing line for the WhatsApp recap (English; numbers only from the plan)."""
    return (
        f"Plan: ₹{fmt_inr(plan['starter_sip_inr'])}/month from day {plan.get('sip_date', 5)}, "
        f"+{plan['step_up_pct']}% each year. Today: {plan['first_action_today']}. "
        f"Next review: {plan['next_review_date']}."
    )
