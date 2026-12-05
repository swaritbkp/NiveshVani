"""Session X-Ray for the Agent Loop drawer: what the coach did, as counts, never content.

Read-only and PII-free by construction: integers, booleans and fixed engine/mode labels only.
A live session reads its runtime; an ended one falls back to its audit counters.
"""

from __future__ import annotations

from typing import Any

from backend.audit_packet import SESSION_AUDIT, session_audit
from backend.session_controls import controls_for

XRAY_FIELDS = (
    "turn_generation_id",
    "prewarm_hit",
    "fastpath_hits",
    "knowledge_engine",
    "outbound_api_calls_checked",
    "outbound_pii_leaks_detected",
    "copilot_mode",
    "estimated_cost_inr",
)


def knowledge_engine(knowledge: Any) -> str:
    if getattr(knowledge, "remote", None) is None:
        return "local_bm25"
    breaker = getattr(knowledge, "breaker", None)
    return "local_bm25_fallback" if getattr(breaker, "opened_at", None) else "vertex_ai_search"


def session_xray(session_id: str, active: Any, knowledge: Any) -> dict[str, Any] | None:
    """X-ray for one session id, or None when the server has never seen it."""
    rt = next((r for r in active if r.ctx.session_id == session_id), None)
    if rt is not None:
        out = rt.ctx.vault.outbound
        return {
            "session_id": session_id,
            "live": True,
            "turn_generation_id": int(rt.generation),
            "prewarm_hit": bool(rt.ctx.canvas.prewarm_hit),
            "fastpath_hits": len(rt.ctx.canvas.fastpath_at),
            "knowledge_engine": knowledge_engine(rt.ctx.knowledge),
            "outbound_api_calls_checked": int(out.get("outbound_api_calls_checked", 0)),
            "outbound_pii_leaks_detected": int(out.get("outbound_pii_leaks_detected", 0)),
            "copilot_mode": controls_for(session_id).intensity,
            "estimated_cost_inr": round(float(rt.budget.cost_inr), 4),
        }
    if session_id not in SESSION_AUDIT:
        return None
    audit = session_audit(session_id)
    counters = audit["counters"]
    return {
        "session_id": session_id,
        "live": False,
        "turn_generation_id": None,
        "prewarm_hit": None,
        "fastpath_hits": None,
        "knowledge_engine": knowledge_engine(knowledge),
        "outbound_api_calls_checked": int(counters.get("outbound_api_calls_checked", 0)),
        "outbound_pii_leaks_detected": int(counters.get("outbound_pii_leaks_detected", 0)),
        "copilot_mode": controls_for(session_id).intensity,
        "estimated_cost_inr": None,
    }
