"""Mock-engine routing for veteran-IC cues (shop money, SWP, NFO/thematic, sprawl, anchoring).

Each cue calls the real `evaluate_ic_rules` tool (deterministic Python) plus the playbook
search, so the canvas card, citations and the ≤12-word whisper match what the live model
would get from the same tools.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from backend.guardrails import parse_inr_amounts
from backend.pii_vault import scrub_transcript_pii
from backend.tools import run_tool

if TYPE_CHECKING:
    from backend.mock_live import MockLiveEngine

IC_CUES: tuple[tuple[str, re.Pattern[str], str, str, str], ...] = (
    # topic, cue, playbook query, whisper (≤12 words), English gloss
    (
        "thematic",
        re.compile(r"\bnfo\b|thematic|sectoral|defence fund", re.I),
        "nfo nav 10 rupay sasta thematic",
        "Theme chhota rakho; ₹10 NAV koi discount nahi hunda.",
        "Keep the theme small; a ₹10 NAV is no discount.",
    ),
    (
        "swp",
        re.compile(r"\bswp\b|monthly income|pension wang", re.I),
        "swp monthly income retire corpus",
        "Rate chhe pratishat ton ghat rakho; teen bucket banao.",
        "Keep withdrawals under 6% a year; build three buckets.",
    ),
    (
        "disposition",
        re.compile(r"loss (?:mein|vich|ch)\b.{0,40}(?:barabar|wapas|recover)|barabar aa", re.I),
        "loss barabar hold anchoring",
        "Ghate da dukh mano; aaj de goal naal fund parkho.",
        "Accept the hurt of a loss; judge the fund on today's goal.",
    ),
    (
        "sme",
        re.compile(r"dukaan|working capital|business (?:da|ka|di) paisa", re.I),
        "dukaan business working capital mwp stp",
        "Dukaan da paisa vakh rakho; vaddi rakam STP naal.",
        "Keep shop money separate; move a large sum by STP.",
    ),
    (
        "hygiene",
        re.compile(
            r"(?:bahut|kinne|kaafi) saare fund|too many funds|savings (?:account|khate)", re.I
        ),
        "bahut saare fund savings account idle cash",
        "Kam fund, har fund da ik kamm; vadhu cash vi kamm te.",
        "Fewer funds, one job each; put idle cash to work.",
    ),
)


def match_ic(text: str) -> tuple[str, str, str, str] | None:
    """(topic, query, whisper, gloss) for the first IC cue in the text, else None."""
    for topic, cue, query, line, gloss in IC_CUES:
        if cue.search(text or ""):
            return topic, query, line, gloss
    return None


def _args(topic: str, client_id: str, text: str) -> dict[str, Any]:
    args: dict[str, Any] = {"client_id": client_id, "topic": topic}
    if topic == "thematic":
        amounts = [a for a in parse_inr_amounts(scrub_transcript_pii(text)) if a >= 10_000]
        args.update(
            amount_inr=amounts[0] if amounts else 2_00_000,
            goal=text[:120],
            is_nfo=bool(re.search(r"\bnfo\b", text, re.I)),
        )
    return args


async def respond_ic(engine: MockLiveEngine, text: str, started: int) -> bool:
    """Handle an IC cue end to end; False when the text carries none."""
    hit = match_ic(text)
    if not hit:
        return False
    topic, query, line, gloss = hit
    ctx = engine.rt.ctx
    await run_tool(ctx, "evaluate_ic_rules", _args(topic, ctx.client_id, text))
    result = await run_tool(ctx, "search_product_playbook", {"query": query})
    cite = (result.get("doc_ids") or [""])[0]
    await run_tool(
        ctx,
        "update_session_ui",
        {"spin_stage": "I", "need_found": f"IC check: {topic}", "cite_doc_id": cite},
    )
    await engine._think()
    sent = await engine.rt.whisper(line, "objection_heard", engine._ttft(started), gloss)
    if sent and result.get("citations"):
        await engine._cite([result])
    return True
