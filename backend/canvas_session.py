"""Per-session Moment Canvas state: tool hook, client-tone ribbon and reconnect hydration.

Cards and the ribbon are stored in their Zero-PII form (vault tokens) and rehydrated
with the client's first name only at the moment they are sent to the browser socket.
Nothing here is ever handed to the Live model, Vertex AI Search, ADK or a raw log.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from backend.canvas_battlecards import (
    OBJECTION_DOCS,
    PRODUCT_DOCS,
    empathy_card,
    handoff_card,
    ips_card,
    product_card,
)
from backend.canvas_cards import (
    CanvasCardEvent,
    ReadinessRibbonEvent,
    benchmark_card,
    goal_math_card,
    ribbon_from_gaps,
)
from backend.canvas_ic_cards import ic_card
from backend.fairness_views import with_trace
from backend.observability import METRICS, get_logger, turn_id_var
from backend.pii_vault import SessionVault, rehydrate_for_local_ui
from backend.wealth_advisory import compute_risk_profile
from backend.wealth_math import calc_protection_and_liquidity_gaps

if TYPE_CHECKING:
    from backend.tool_context import SessionContext

log = get_logger("canvas")
MAX_CARDS = 12
ANXIOUS = r"\b(darr?|ghabra\w*|chinta|tension|gir\w*|doob\w*|loss|dar lag)"
HESITANT = r"\b(soch\w*|pakka nahi|baad (vich|mein)|dekh(ange|enge)|abhi nahi)"
CALM = r"\b(chalo|haan ji|theek hai,? karo|confirm|pakka karo|ready)\b"
TONE_RULES = tuple(
    (tone, re.compile(pat, re.I))
    for tone, pat in (("anxious", ANXIOUS), ("hesitant", HESITANT), ("calm", CALM))
)
Event = CanvasCardEvent | ReadinessRibbonEvent
_SCALARS = ("ribbon", "tone", "goal", "risk", "capacity", "tolerance", "tax_slab")


@dataclass
class CanvasState:
    """Ordered cards (last 12), the latest ribbon and what later cards build on."""

    seq: int = 0
    cards: list[dict[str, Any]] = field(default_factory=list)
    ribbon: dict[str, Any] | None = None
    tone: str = "calm"
    goal: dict[str, Any] | None = None
    risk: str = ""
    capacity: str = ""
    tolerance: str = ""
    tax_slab: int = 30
    fastpath_at: dict[str, float] = field(default_factory=dict)  # card_id -> monotonic s
    prewarm_hit: bool = False  # session opened inside the pre-warm window (X-ray only)

    def snapshot(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("seq", "cards", *_SCALARS)}

    @classmethod
    def restore(cls, data: dict[str, Any] | None) -> CanvasState:
        data = data or {}
        state = cls(**{k: data[k] for k in ("seq", *_SCALARS) if k in data})
        state.cards = list(data.get("cards", []))[-MAX_CARDS:]
        return state


def detect_tone(text: str) -> str | None:
    return next((tone for tone, pat in TONE_RULES if pat.search(text)), None)


def to_local(obj: Any, vault: SessionVault) -> Any:
    """Rehydrate tokens with display names, for the browser socket only."""
    if isinstance(obj, dict):
        return {k: to_local(v, vault) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_local(v, vault) for v in obj]
    if isinstance(obj, str):
        return rehydrate_for_local_ui(obj, vault).replace("CLIENT_REF ji", "you")
    return obj


def _generation() -> int:
    raw = turn_id_var.get()
    return int(raw) if raw.isdigit() else 0


def _ribbon_from_client(state: CanvasState, payload: dict[str, Any]) -> ReadinessRibbonEvent:
    from backend.wealth_tools import profile_from_client  # avoid an import cycle with tools

    p = profile_from_client(payload)
    gaps = calc_protection_and_liquidity_gaps(
        p.monthly_expenses_inr,
        p.annual_income_inr,
        p.liquid_emergency_inr,
        p.term_cover_inr,
        p.liabilities_inr,
        p.health_cover_inr,
        p.dependents,
    )
    nominee_ok = p.nominee_present and all(h.nominee_present is not False for h in p.holdings)
    risk = compute_risk_profile(p)
    state.risk, state.capacity, state.tolerance = risk.effective, risk.capacity, risk.tolerance
    state.tax_slab = int(payload.get("tax_slab_pct", state.tax_slab))
    return ribbon_from_gaps(gaps, nominee_ok, state.risk, state.tone)


def _from_benchmark(state: CanvasState, payload: dict[str, Any], lang: str) -> list[Event]:
    bench = payload.get("benchmark", {})
    goals = bench.get("goals") or []
    state.goal = goals[0] if goals else state.goal
    state.risk = payload.get("risk_profile", {}).get("effective", state.risk)
    flags = " ".join(bench.get("protection_flags", []) + bench.get("concentration_flags", []))
    gaps = {
        "emergency_gap_inr": int("Emergency fund short" in flags),
        "term_gap_inr": int("Term cover short" in flags),
    }
    nominee_ok = (state.ribbon or {}).get("nominee_status") == "ok" and "ominee" not in flags
    ribbon = ribbon_from_gaps(gaps, nominee_ok, state.risk, state.tone)
    return [ribbon, benchmark_card(payload, lang)]


def _from_search(state: CanvasState, payload: dict[str, Any], lang: str) -> list[Event]:
    docs = payload.get("doc_ids") or []
    top = docs[0] if docs else ""
    if top in OBJECTION_DOCS:
        return [empathy_card(OBJECTION_DOCS[top], state.goal, lang)]
    if top in PRODUCT_DOCS:
        return [product_card(PRODUCT_DOCS[top], None, docs, lang)]
    return []


def build_events(ctx: SessionContext, name: str, args: dict[str, Any], payload: dict[str, Any]):
    """Map one successful tool result to ribbon and card events (safe, tokenised form)."""
    state, lang = ctx.canvas, ctx.language
    builders = {
        "crm_get_client": lambda: [_ribbon_from_client(state, payload)],
        "benchmark_client_portfolio": lambda: _from_benchmark(state, payload, lang),
        "calc_goal_sip": lambda: [goal_math_card(payload, args, state.goal, state.risk, lang)],
        "search_product_playbook": lambda: _from_search(state, payload, lang),
        "check_product_eligibility": lambda: [
            product_card(str(payload.get("product_type")), payload, [], lang)
        ],
        "generate_ips_and_review_plan": lambda: [ips_card(payload, lang)],
        "escalate_to_branch_head": lambda: [handoff_card(payload, lang)],
        "evaluate_ic_rules": lambda: [c for c in [ic_card(payload, lang)] if c],
    }
    return builders[name]() if name in builders else []


async def on_tool(
    ctx: SessionContext, name: str, args: dict[str, Any], payload: dict[str, Any]
) -> None:
    """Called by run_tool after every tool; never raises into the voice path."""
    if payload.get("status") != "ok":
        return
    try:
        events = build_events(ctx, name, args, payload)
    except Exception:  # a canvas failure must never break the meeting
        log.warning("canvas build skipped for %s", name)
        return
    for event in events:
        if isinstance(event, ReadinessRibbonEvent):
            await emit_ribbon(ctx, event.model_dump())
        else:
            await emit_card(ctx, event)


async def emit_ribbon(ctx: SessionContext, ribbon: dict[str, Any]) -> None:
    ribbon = {**ribbon, "client_tone": ctx.canvas.tone, "timestamp_ms": 0}
    old = {**(ctx.canvas.ribbon or {}), "timestamp_ms": 0}
    if ribbon == old:
        return  # unchanged readiness: no repaint
    ribbon["timestamp_ms"] = int(time.time() * 1000)
    ctx.canvas.ribbon = ribbon
    await ctx.emit(to_local(ribbon, ctx.vault))


async def emit_card(ctx: SessionContext, card: CanvasCardEvent) -> None:
    state = ctx.canvas
    body = with_trace(card, state).model_dump()
    same = ("client_view_eligible", "distributor_view", "client_safe_view", "source")
    old = next((c for c in state.cards if c["card_id"] == card.card_id), None)
    if old and all(old[k] == body[k] for k in same):
        return  # deterministic dedupe: identical card already on screen
    state.seq += 1
    body.update(
        sequence_no=state.seq,
        turn_generation_id=_generation(),
        timestamp_ms=int(time.time() * 1000),
    )
    state.cards = [c for c in state.cards if c["card_id"] != card.card_id][-(MAX_CARDS - 1) :]
    state.cards.append(body)
    METRICS.inc("canvas_cards_emitted_total", card_type=card.card_type)
    await ctx.emit(to_local(body, ctx.vault))


async def on_transcript(ctx: SessionContext, speaker: str, text: str) -> None:
    """Client tone drives the ribbon's Calm / Hesitant / Anxious pill."""
    tone = detect_tone(text) if speaker == "client" else None
    if tone is None or tone == ctx.canvas.tone:
        return
    ctx.canvas.tone = tone
    if ctx.canvas.ribbon:
        await emit_ribbon(ctx, ctx.canvas.ribbon)


def hydration_event(ctx: SessionContext, spin_stage: str, cost_inr: float) -> dict[str, Any]:
    """`session_hydrated` frame for a resumed socket: ribbon, ordered cards, stage, cost."""
    state = ctx.canvas
    return {
        "type": "session_hydrated",
        "ribbon": to_local(state.ribbon, ctx.vault) if state.ribbon else None,
        "cards": [to_local(c, ctx.vault) for c in state.cards],
        "spin_stage": spin_stage,
        "cost_inr_session": round(cost_inr, 4),
    }
