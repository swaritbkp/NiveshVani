"""`/ws/live`: origin check, rate limit, DPDP consent gate, budget watchdog, frame caps,
bounded inbound audio queue and server-side session resumption."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from backend import resumption
from backend.audio_pipeline import DropOldestQueue, forward_inbound
from backend.audit_packet import audit_close, audit_open
from backend.canvas_session import hydration_event
from backend.config import Settings
from backend.guardrails import consent_allows_audio
from backend.observability import METRICS, get_logger, session_id_var, turn_id_var
from backend.pii_vault import AUDIT_SCOPE
from backend.prewarm_fastpath import PREWARM, apply_prewarm
from backend.prompt_cards import LANGUAGES
from backend.security import SessionBudget, client_ip, origin_allowed
from backend.session import Engine, SessionRuntime
from backend.tools import SessionContext
from backend.ws_control import QUICK_STAGE, control

__all__ = ["ACTIVE", "QUICK_STAGE", "close_all", "default_engine_factory", "live_endpoint"]

log = get_logger("ws")
ACTIVE: set[SessionRuntime] = set()
EngineFactory = Callable[[SessionRuntime, str | None], Engine]


def default_engine_factory(settings: Settings) -> EngineFactory:
    def factory(rt: SessionRuntime, resume: str | None) -> Engine:
        if settings.mock_live:
            from backend.mock_live import MockLiveEngine

            return MockLiveEngine(rt)
        from backend.live_engine import GeminiLiveEngine, make_client  # pragma: no cover

        return GeminiLiveEngine(rt, make_client(settings), resume)  # pragma: no cover

    return factory


async def close_all(reason: str = "server_shutdown") -> int:
    """SIGTERM path: persist each session for resumption, log its summary, close with 1001."""
    sessions = list(ACTIVE)
    for rt in sessions:
        with contextlib.suppress(Exception):
            await resumption.save(rt.ctx.store, rt)
            await resumption.record_spend(rt.ctx.store, rt)
            log.info(
                "session summary %s",
                rt.ctx.session_id,
                extra={"event_type": "session_summary", "reason": reason, **_summary(rt)},
            )
            await rt.emit(
                {
                    "type": "session_end",
                    "reason": reason,
                    "session_id": rt.ctx.session_id,
                    "resumption_handle": rt.resumption_handle,
                }
            )
            await rt.ws.close(code=1001)
        rt.closed = True
    return len(sessions)


def _summary(rt: SessionRuntime) -> dict[str, Any]:
    snap = rt.budget.snapshot()
    return {
        "status": rt.ctx.ui_state.get("spin_stage", "S"),
        "latency_ms": round(snap["elapsed_s"] * 1000),
        "tool": f"{len(rt.ctx.action_log)} tool calls; cost INR {snap['cost_inr']:.4f}",
    }


async def _watchdog(rt: SessionRuntime, interval: float = 1.0) -> None:
    while not rt.closed:
        limit = rt.budget.exceeded()
        if limit:
            METRICS.inc("guardrail_triggers_total", rule=limit)
            await rt.emit({"type": "session_end", "reason": limit})
            rt.closed = True
            with contextlib.suppress(Exception):
                await rt.ws.close(code=1000)
            return
        await asyncio.sleep(interval)


async def _admit(ws: WebSocket) -> tuple[str, str, bool] | None:
    """Origin, rate-limit and parameter checks before accept; None means closed."""
    state = ws.app.state
    headers = {k.lower(): v for k, v in ws.headers.items()}
    if not origin_allowed(headers.get("origin"), state.settings, headers.get("host")):
        METRICS.inc("ws_rejected_total", reason="origin")
        await ws.close(code=1008)
        return None
    if not state.ws_limiter.allow(client_ip(headers, ws.client.host if ws.client else None)):
        METRICS.inc("ws_rejected_total", reason="rate_limit")
        await ws.close(code=1013)
        return None
    params = ws.query_params
    client_id, language = params.get("client_id", "C001"), params.get("lang", "pa")
    valid = language in LANGUAGES and len(client_id) == 4 and client_id.startswith("C")
    if not valid or await state.store.get_client(client_id) is None:
        METRICS.inc("ws_rejected_total", reason="bad_params")
        await ws.close(code=1008)
        return None
    return client_id, language, consent_allows_audio(params.get("consent") == "granted")


async def _runtime(ws: WebSocket, client_id: str, language: str, consent: bool) -> SessionRuntime:
    """Build the session runtime, restoring a saved session when `resume_session` matches."""
    state, settings = ws.app.state, ws.app.state.settings
    saved = await resumption.load(state.store, ws.query_params.get("resume_session", ""), client_id)
    session_id = saved["session_id"] if saved else uuid.uuid4().hex[:12]
    session_id_var.set(session_id)
    turn_id_var.set("0")
    ctx = SessionContext(
        session_id=session_id,
        client_id=client_id,
        language=language,
        store=state.store,
        knowledge=state.knowledge,
        settings=settings,
    )
    record = await state.store.get_client(client_id)
    if record:
        ctx.vault.register_client(record)  # raw identity stays here; outbound gets tokens
    rt = SessionRuntime(ws, ctx, SessionBudget(settings), consent)
    if saved:
        resumption.restore(rt, saved)
    rt.resumption_handle = rt.resumption_handle or ws.query_params.get("resume") or None
    rt.mic_available = ws.query_params.get("mic_available", "true") != "false"  # judge mode
    await resumption.seed_spend(state.store)
    return rt


async def live_endpoint(ws: WebSocket) -> None:
    """Main WebSocket handler; `ws.app.state` carries settings, store, knowledge, limiter."""
    admitted = await _admit(ws)
    if admitted is None:
        return
    await ws.accept()
    state, settings = ws.app.state, ws.app.state.settings
    rt = await _runtime(ws, *admitted)
    AUDIT_SCOPE.set(rt.ctx.vault)  # this task's outbound checks count for this session only
    audit_open(rt.ctx.session_id, rt.consent, rt.ctx.vault)
    ACTIVE.add(rt)
    METRICS.gauge_add("active_ws_sessions", 1)
    METRICS.inc("total_sessions")
    engine: Engine | None = None
    tasks = [asyncio.create_task(_watchdog(rt))]
    inbound: DropOldestQueue[bytes] = DropOldestQueue(settings.audio_in_queue_max, "in")
    try:
        if rt.consent:
            engine = state.engine_factory(rt, rt.resumption_handle)
            await engine.start()
            tasks.append(asyncio.create_task(forward_inbound(inbound, engine.on_audio)))
        event = _session_event(rt, engine)
        event["prewarm_hit"] = PREWARM.get(rt.ctx.client_id) is not None
        await rt.emit(event)
        await apply_prewarm(rt.ctx, resumed=bool(event["resumed"]))
        if event["resumed"]:  # reconnect: restore ribbon, cards, stage and cost in one frame
            await rt.emit(hydration_event(rt.ctx, event["spin_stage"], event["cost_inr_session"]))
        await _pump(ws, rt, engine, inbound, settings)
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("ws session failed")
        await rt.emit({"type": "error", "code": "internal_error"})
    finally:
        await _finish(rt, engine, tasks)


def _session_event(rt: SessionRuntime, engine: Engine | None) -> dict[str, Any]:
    s = rt.ctx.settings
    return {
        "type": "session",
        "session_id": rt.ctx.session_id,
        "mode": "live" if engine else "silent_quick_tap",
        "engine": engine.name if engine else "none",
        "client_id": rt.ctx.client_id,
        "resumed": rt.persisted_cost > 0
        or rt.ctx.ui_state.get("spin_stage", "S") != "S"
        or bool(rt.ctx.canvas.cards),
        "mic_available": getattr(rt, "mic_available", True),
        "spin_stage": rt.ctx.ui_state.get("spin_stage", "S"),
        "cost_inr_session": round(rt.budget.cost_inr, 4),
        "max_session_seconds": s.max_session_seconds,
        "max_session_cost_inr": s.max_session_cost_inr,
    }


async def _finish(
    rt: SessionRuntime, engine: Engine | None, tasks: list[asyncio.Task[None]]
) -> None:
    for task in tasks:
        task.cancel()
    if engine is not None:
        with contextlib.suppress(Exception):
            await engine.close()
    if rt in ACTIVE:
        await resumption.save(rt.ctx.store, rt)
        await resumption.record_spend(rt.ctx.store, rt)
        log.info("session summary", extra={"event_type": "session_summary", **_summary(rt)})
        ACTIVE.discard(rt)
        audit_close(rt.ctx.session_id)
        METRICS.gauge_add("active_ws_sessions", -1)
    await rt.aclose()


async def _pump(
    ws: WebSocket,
    rt: SessionRuntime,
    engine: Engine | None,
    inbound: DropOldestQueue[bytes],
    s: Settings,
) -> None:
    while not rt.closed:
        frame = await ws.receive()
        if frame["type"] == "websocket.disconnect":
            return
        data: bytes | None = frame.get("bytes")
        text: str | None = frame.get("text")
        if data is not None:
            await _audio_frame(ws, rt, engine, inbound, data, s)
        elif text is not None:
            if len(text) > 4096:
                await rt.emit({"type": "error", "code": "frame_too_large"})
                continue
            await control(rt, engine, text)


async def _audio_frame(
    ws: WebSocket,
    rt: SessionRuntime,
    engine: Engine | None,
    inbound: DropOldestQueue[bytes],
    data: bytes,
    s: Settings,
) -> None:
    """Frame cap, DPDP consent gate, then a non-blocking enqueue (drop-oldest)."""
    if len(data) > s.ws_max_frame_bytes:
        METRICS.inc("guardrail_triggers_total", rule="frame_too_large")
        await rt.emit({"type": "error", "code": "frame_too_large"})
        await ws.close(code=1009)
        rt.closed = True
        return
    if not rt.consent or engine is None:
        METRICS.inc("guardrail_triggers_total", rule="dpdp_consent_required")
        await rt.emit(
            {
                "type": "error",
                "code": "consent_required",
                "detail": "Audio rejected: client consent not granted.",
            }
        )
        return
    inbound.put(data)
