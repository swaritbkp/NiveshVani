"""Pre-warm cache and the interim-transcript visual fast path (no model, nothing leaves).

Pre-warm (`POST /api/session/prewarm`): CRM read, deterministic benchmark, IC hygiene,
readiness ribbon and a BM25 warm-up, cached in a 32-entry LRU for 5 minutes by client_id.
A `/ws/live` session inside that window is a `prewarm_hit`. The brief carries no names.

Fast path: a regex matcher on the PII-scrubbed interim transcription shows the Moment Card
before the model finishes. Cards are bound to the turn generation (stale → dropped), carry
`source="fastpath"`, are upgraded in place by the tool card and are rate-limited per card.
"""

from __future__ import annotations

import re
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from backend.canvas_battlecards import empathy_card, product_card
from backend.canvas_cards import CanvasCardEvent, goal_math_card
from backend.canvas_ic_cards import ic_card
from backend.canvas_session import CanvasState, _generation, _ribbon_from_client, emit_card
from backend.guardrails import parse_inr_amounts
from backend.observability import METRICS, get_logger
from backend.prompt_cards import ARCHETYPE_LABEL, ARCHETYPE_REGISTER
from backend.tools import ToolError, goal_sip
from backend.wealth_advisory import benchmark_portfolio_vs_goals, compute_risk_profile
from backend.wealth_ic_rules import ic_summary
from backend.wealth_math import fmt_inr
from backend.wealth_tools import DISPOSITION, profile_from_client

if TYPE_CHECKING:
    from backend.crm_store import CrmStore
    from backend.knowledge import KnowledgeService
    from backend.tool_context import SessionContext

log = get_logger("prewarm")
PREWARM_TTL_S = 300.0
PREWARM_MAX = 32
FASTPATH_COOLDOWN_S = 20.0
RIBBON_WORDS = {"ok": "ready", "gap": "gap", "missing": "missing"}


@dataclass
class Prewarm:
    """Server-side warm state for one client (never sent to a model)."""

    client_id: str
    created: float
    brief: list[str]
    ribbon: dict[str, Any]
    goal: dict[str, Any] | None
    risk: str
    ic_rules: list[str] = field(default_factory=list)
    prewarm_ms: float = 0.0


class PrewarmCache:
    """LRU of PREWARM_MAX entries with a PREWARM_TTL_S expiry, keyed by client_id."""

    def __init__(self, max_entries: int = PREWARM_MAX, ttl_s: float = PREWARM_TTL_S) -> None:
        self.max_entries, self.ttl_s = max_entries, ttl_s
        self._items: OrderedDict[str, Prewarm] = OrderedDict()

    def get(self, client_id: str) -> Prewarm | None:
        entry = self._items.get(client_id)
        if entry is None:
            return None
        if time.monotonic() - entry.created > self.ttl_s:
            del self._items[client_id]
            return None
        self._items.move_to_end(client_id)
        return entry

    def put(self, entry: Prewarm) -> None:
        self._items[entry.client_id] = entry
        self._items.move_to_end(entry.client_id)
        while len(self._items) > self.max_entries:
            self._items.popitem(last=False)

    def flush(self) -> int:
        count = len(self._items)
        self._items.clear()
        return count

    def __len__(self) -> int:
        return len(self._items)


PREWARM = PrewarmCache()


def _brief(ribbon: dict[str, Any], goal: dict[str, Any] | None, ic: dict[str, Any]) -> list[str]:
    archetype = ic["client_archetype"]
    register = ARCHETYPE_REGISTER.get(archetype, "")
    readiness = " · ".join(
        f"{label} {RIBBON_WORDS[ribbon[key]]}"
        for label, key in (
            ("Emergency fund", "emergency_status"),
            ("Term cover", "term_cover_status"),
            ("Nominee", "nominee_status"),
        )
    )
    if goal:
        third = (
            f"{goal['goal']}: {goal['funded_ratio_pct']:g}% funded, about "
            f"₹{fmt_inr(goal['additional_monthly_sip_inr'])}/mo more to close the gap"
        )
    else:
        first = (ic["findings"] or [{"headline": "No IC flags on file"}])[0]
        third = str(first["headline"])
    return [
        f"{ARCHETYPE_LABEL.get(archetype, 'Client')}: {register}",
        f"{readiness} · Risk {ribbon['binding_risk_profile']}",
        third,
    ]


async def prewarm_client(
    client_id: str, store: CrmStore, knowledge: KnowledgeService
) -> dict[str, Any] | None:
    """Warm (or reuse) one client's state; None when the client is unknown."""
    started = time.perf_counter()
    cached = PREWARM.get(client_id)
    fresh = cached is None
    if cached is None:
        client = await store.get_client(client_id)
        if client is None:
            return None
        profile = profile_from_client(client)
        report = benchmark_portfolio_vs_goals(profile)
        goal = report.goals[0].model_dump() if report.goals else None
        state = CanvasState()
        ribbon = _ribbon_from_client(state, client).model_dump()
        ic = ic_summary(client)
        knowledge.local("FD real return education SIP", "", 1)  # warm the BM25 path
        cached = Prewarm(
            client_id=client_id,
            created=time.monotonic(),
            brief=_brief(ribbon, goal, ic),
            ribbon=ribbon,
            goal=goal,
            risk=compute_risk_profile(profile).effective,
            ic_rules=[f["rule"] for f in ic["findings"]],
        )
        PREWARM.put(cached)
        cached.prewarm_ms = round((time.perf_counter() - started) * 1000, 2)
        METRICS.observe("prewarm_ms", cached.prewarm_ms)
    elapsed = round((time.perf_counter() - started) * 1000, 2)
    return {
        "client_id": client_id,
        "walk_in_brief": cached.brief,
        "ic_flags": cached.ic_rules,
        "prewarm_ms": cached.prewarm_ms if fresh else elapsed,
        "cached": not fresh,
        "ttl_s": int(PREWARM_TTL_S),
    }


async def apply_prewarm(ctx: SessionContext, resumed: bool) -> bool:
    """On a new socket: count the hit, seed goal/risk and paint the cached ribbon."""
    entry = PREWARM.get(ctx.client_id)
    METRICS.inc("prewarm_sessions_total", hit=str(entry is not None).lower())
    if entry is None:
        return False
    ctx.canvas.prewarm_hit = True
    age_ms = round((time.monotonic() - entry.created) * 1000)
    await ctx.emit(
        {
            "type": "action",
            "tool": "prewarm",
            "latency_ms": 0,
            "source": "prewarm_cache",
            "status": "ok",
            "summary": f"prewarm_hit=true · warmed {age_ms // 1000}s ago · brief ready",
        }
    )
    if not resumed:
        ctx.canvas.goal = ctx.canvas.goal or entry.goal
        ctx.canvas.risk = ctx.canvas.risk or entry.risk
        from backend.canvas_session import emit_ribbon

        await emit_ribbon(ctx, entry.ribbon)
    return True


# ---------- interim-transcript fast path ----------
FAST_CUES: tuple[tuple[str, str, re.Pattern[str]], ...] = tuple(
    (key, card_id, re.compile(pattern, re.I))
    for key, card_id, pattern in (
        ("nfo", "ic_thematic_nav", r"\bnfo\b|\b10\s*(?:rupaye|rupay|rs|₹)?\s*(?:wala|di)?\s*nav\b"),
        ("swp", "ic_swp_bucket", r"monthly income|\bswp\b"),
        ("disposition", "empathy_disposition", r"loss\s+(?:mein|vich|ch)\b.{0,30}barabar"),
        ("sif", "product_sif", r"\bsif\b"),
        ("pms", "product_pms", r"\bpms\b"),
        ("aif", "product_aif", r"\baif\b"),
        ("switch", "product_switch", r"fund\s+switch|switch\s+kar"),
        ("lic", "empathy_lic", r"\blic\b.{0,15}(?:band|surrender)|\bsurrender\b"),
        ("market_fall", "empathy_market_fall", r"market\s+(?:gir|crash|down|doob)"),
        ("fd", "empathy_fd", r"\bfd\b[^.?!]{0,15}\b(?:theek|thik|sahi|safe)\b"),
        ("goal", "goal_math_default", r"beti\s+d[ie]\s+padhai|\d+\s*lakh\b.{0,25}padhai"),
    )
)
CARD_IDS = {key: card_id for key, card_id, _ in FAST_CUES}
_YEARS = re.compile(r"(\d{1,2})\s*(?:saal|sal|years?|yrs?)", re.I)


def match_fastpath(text: str) -> str | None:
    """First fast-path cue in an interim transcript, else None (pure regex, microseconds)."""
    return next((key for key, _, cue in FAST_CUES if cue.search(text or "")), None)


def _goal_card(ctx: SessionContext, text: str) -> CanvasCardEvent | None:
    goal = ctx.canvas.goal
    if not goal:
        return None  # no prewarm or benchmark yet: let the tool path draw it
    amounts = [a for a in parse_inr_amounts(text) if 10_000 <= a <= 1_000_000_000]
    years_m = _YEARS.search(text)
    args = {
        "target_amount_inr": amounts[0] if amounts else goal.get("today_cost_inr", 0),
        "years": float(years_m.group(1)) if years_m else goal.get("years", 5),
    }
    try:
        sip = goal_sip(float(args["target_amount_inr"]), float(args["years"]), 12.0)
    except (ToolError, TypeError, ValueError):
        return None
    return goal_math_card(sip, args, goal, ctx.canvas.risk, ctx.language)


def build_fast_card(key: str, ctx: SessionContext, text: str) -> CanvasCardEvent | None:
    lang, goal = ctx.language, ctx.canvas.goal
    builders: dict[str, Callable[[], CanvasCardEvent | None]] = {
        "nfo": lambda: ic_card(
            {"topic": "thematic", "cite": ["IC-MYTH-01"], "pending": True}, lang
        ),
        "swp": lambda: ic_card({"topic": "swp", "cite": ["IC-SWP-01"], "pending": True}, lang),
        "disposition": lambda: ic_card(
            {"topic": "disposition", "findings": [DISPOSITION.model_dump()], "cite": ["IC-BEH-01"]},
            lang,
        ),
        "lic": lambda: empathy_card("lic", goal, lang),
        "market_fall": lambda: empathy_card("market_fall", goal, lang),
        "fd": lambda: empathy_card("fd", goal, lang),
        "goal": lambda: _goal_card(ctx, text),
    }
    build = builders.get(key) or (lambda: product_card(key, None, [], lang))
    return build()


async def on_interim(ctx: SessionContext, text: str, generation: int) -> str | None:
    """Fast-path card for one scrubbed interim transcript; returns the card_id emitted."""
    started = time.perf_counter()
    key = match_fastpath(text)
    if key is None:
        return None
    card_id = CARD_IDS[key]
    state = ctx.canvas
    if generation != _generation():
        METRICS.inc("fastpath_dropped_total", reason="stale_generation")
        return None
    now = time.monotonic()
    on_screen = any(c["card_id"] == card_id for c in state.cards)
    if on_screen or now - state.fastpath_at.get(card_id, -1e9) < FASTPATH_COOLDOWN_S:
        METRICS.inc("fastpath_dropped_total", reason="cooldown")
        return None
    card = build_fast_card(key, ctx, text)
    if card is None:
        return None
    card.source = "fastpath"
    state.fastpath_at[card_id] = now
    await emit_card(ctx, card)
    ms = round((time.perf_counter() - started) * 1000, 3)
    METRICS.inc("fastpath_hits_total", card=key)
    METRICS.observe("visual_fastpath_ms", ms)
    log_entry = {"tool": "fastpath", "latency_ms": ms, "source": "interim", "status": "ok"}
    await ctx.emit({"type": "action", **log_entry, "summary": f"{card_id} before the model"})
    return card_id
