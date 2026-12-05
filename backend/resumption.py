"""Server-side session resumption and the cross-instance daily spend ledger.

Cloud Run session affinity is best effort and a Live connection lasts about ten minutes,
so a reconnect may land on another instance. The resumption handle plus everything the
coach needs to carry on (SPIN stage, phase, UI state, budget counters) is persisted per
session ID with a TTL in the CRM store (Firestore in production, memory offline).
"""

from __future__ import annotations

import re
import time
from typing import Any

from backend.budget import GLOBAL_SPEND, ist_day
from backend.canvas_session import CanvasState
from backend.crm_store import CrmStore
from backend.observability import METRICS, get_logger
from backend.session import SessionRuntime

log = get_logger("resumption")
SESSIONS = "live_sessions"
SPEND = "daily_spend"
SESSION_ID = re.compile(r"^[0-9a-f]{12}$")


def snapshot(rt: SessionRuntime) -> dict[str, Any]:
    """Everything needed to resume this coached meeting elsewhere."""
    ctx = rt.ctx
    return {
        "session_id": ctx.session_id,
        "client_id": ctx.client_id,
        "language": ctx.language,
        "resumption_handle": rt.resumption_handle,
        "phase": rt.phase,
        "ui_state": dict(ctx.ui_state),
        "last_sip": ctx.last_sip,
        "escalations": [e.get("task_id") for e in ctx.escalations],
        "budget": rt.budget.snapshot(),
        "canvas": ctx.canvas.snapshot(),  # tokenised form: names are rehydrated on send
        "expires_at": time.time() + ctx.settings.resume_ttl_s,
    }


async def save(store: CrmStore, rt: SessionRuntime) -> None:
    """Persist the resumable state (best effort: a failed save never breaks the session)."""
    try:
        await store.kv_put(SESSIONS, rt.ctx.session_id, snapshot(rt))
    except Exception as exc:
        log.warning("resumption save failed: %s", type(exc).__name__)


async def load(store: CrmStore, session_id: str, client_id: str) -> dict[str, Any] | None:
    """Saved state for `session_id`, only if unexpired and bound to the same client."""
    if not SESSION_ID.match(session_id or ""):
        return None
    state = await store.kv_get(SESSIONS, session_id)
    if state is None:
        reason = "unknown"
    elif float(state.get("expires_at", 0)) < time.time():
        reason = "expired"
    elif state.get("client_id") != client_id:
        reason = "client_mismatch"
    else:
        METRICS.inc("session_resumptions_total", outcome="restored")
        return state
    METRICS.inc("session_resumptions_total", outcome=reason)
    return None


def restore(rt: SessionRuntime, state: dict[str, Any]) -> None:
    """Apply saved SPIN stage, phase, UI state and budget counters to a new runtime."""
    ctx = rt.ctx
    ctx.ui_state.update(state.get("ui_state") or {})
    ctx.last_sip = state.get("last_sip")
    ctx.escalations.extend({"task_id": t} for t in state.get("escalations") or [] if t)
    rt.phase = str(state.get("phase") or rt.phase)
    rt.resumption_handle = state.get("resumption_handle")
    rt.budget.restore(state.get("budget") or {})
    ctx.canvas = CanvasState.restore(state.get("canvas"))
    rt.persisted_cost = rt.budget.cost_inr


async def seed_spend(store: CrmStore) -> None:
    """Fold today's persisted spend from other instances into the local daily guard."""
    try:
        row = await store.kv_get(SPEND, ist_day())
    except Exception:
        return
    if row:
        GLOBAL_SPEND.seed_today(float(row.get("cost_inr", 0.0)))


async def record_spend(store: CrmStore, rt: SessionRuntime) -> None:
    """Add this session's not-yet-persisted cost to today's ledger."""
    delta = rt.budget.cost_inr - rt.persisted_cost
    if delta <= 0:
        return
    day = ist_day()
    try:
        row = await store.kv_get(SPEND, day) or {}
        total = float(row.get("cost_inr", 0.0)) + delta
        await store.kv_put(SPEND, day, {"cost_inr": round(total, 6), "updated": time.time()})
        rt.persisted_cost = rt.budget.cost_inr
    except Exception as exc:
        log.warning("spend ledger write failed: %s", type(exc).__name__)
