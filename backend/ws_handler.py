"""`/ws/live`: origin check, rate limit, DPDP consent gate, budget watchdog, frame caps."""

from __future__ import annotations

import asyncio
import contextlib
import json
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from backend.config import Settings
from backend.guardrails import consent_allows_audio
from backend.observability import METRICS, get_logger, session_id_var
from backend.prompt_cards import LANGUAGES, quick_tap
from backend.security import SessionBudget, client_ip, origin_allowed
from backend.session import Engine, SessionRuntime
from backend.tools import SessionContext, run_tool

log = get_logger("ws")
ACTIVE: set[SessionRuntime] = set()
EngineFactory = Callable[[SessionRuntime, str | None], Engine]
QUICK_STAGE = {
    "OBJECTION_FD": "OBJECTION",
    "OBJECTION_MARKET_FALL": "OBJECTION",
    "OBJECTION_LOCK_IN": "OBJECTION",
    "OBJECTION_FEES": "OBJECTION",
}


def default_engine_factory(settings: Settings) -> EngineFactory:
    def factory(rt: SessionRuntime, resume: str | None) -> Engine:
        if settings.mock_live:
            from backend.mock_live import MockLiveEngine

            return MockLiveEngine(rt)
        from backend.live_engine import GeminiLiveEngine, make_client  # pragma: no cover

        return GeminiLiveEngine(rt, make_client(settings), resume)  # pragma: no cover

    return factory


async def close_all(reason: str = "server_shutdown") -> int:
    """Close every active session cleanly (used by the SIGTERM lifespan handler)."""
    sessions = list(ACTIVE)
    for rt in sessions:
        with contextlib.suppress(Exception):
            await rt.emit(
                {"type": "session_end", "reason": reason, "resumption_handle": rt.resumption_handle}
            )
            await rt.ws.close(code=1001)
        rt.closed = True
    return len(sessions)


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


async def live_endpoint(ws: WebSocket) -> None:
    """Main WebSocket handler; `ws.app.state` carries settings, store, knowledge, limiter."""
    state = ws.app.state
    settings: Settings = state.settings
    headers = {k.lower(): v for k, v in ws.headers.items()}
    if not origin_allowed(headers.get("origin"), settings, headers.get("host")):
        METRICS.inc("ws_rejected_total", reason="origin")
        await ws.close(code=1008)
        return
    if not state.ws_limiter.allow(client_ip(headers, ws.client.host if ws.client else None)):
        METRICS.inc("ws_rejected_total", reason="rate_limit")
        await ws.close(code=1013)
        return
    params = ws.query_params
    client_id = params.get("client_id", "C001")
    language = params.get("lang", "pa")
    consent = consent_allows_audio(params.get("consent") == "granted")
    if language not in LANGUAGES or not (len(client_id) == 4 and client_id.startswith("C")):
        await ws.close(code=1008)
        return
    if await state.store.get_client(client_id) is None:
        await ws.close(code=1008)
        return
    await ws.accept()
    session_id = uuid.uuid4().hex[:12]
    session_id_var.set(session_id)
    ctx = SessionContext(
        session_id=session_id,
        client_id=client_id,
        language=language,
        store=state.store,
        knowledge=state.knowledge,
        settings=settings,
    )
    rt = SessionRuntime(ws, ctx, SessionBudget(settings), consent)
    ACTIVE.add(rt)
    METRICS.gauge_add("active_ws_sessions", 1)
    METRICS.inc("total_sessions")
    engine: Engine | None = None
    watchdog = asyncio.create_task(_watchdog(rt))
    try:
        mode = "live" if consent else "silent_quick_tap"
        if consent:
            engine = state.engine_factory(rt, params.get("resume") or None)
            await engine.start()
        await rt.emit(
            {
                "type": "session",
                "session_id": session_id,
                "mode": mode,
                "engine": engine.name if engine else "none",
                "client_id": client_id,
                "max_session_seconds": settings.max_session_seconds,
                "max_session_cost_inr": settings.max_session_cost_inr,
            }
        )
        await _pump(ws, rt, engine, settings)
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("ws session failed")
        await rt.emit({"type": "error", "code": "internal_error"})
    finally:
        rt.closed = True
        watchdog.cancel()
        if engine is not None:
            with contextlib.suppress(Exception):
                await engine.close()
        ACTIVE.discard(rt)
        METRICS.gauge_add("active_ws_sessions", -1)


async def _pump(ws: WebSocket, rt: SessionRuntime, engine: Engine | None, s: Settings) -> None:
    while not rt.closed:
        frame = await ws.receive()
        if frame["type"] == "websocket.disconnect":
            return
        data: bytes | None = frame.get("bytes")
        text: str | None = frame.get("text")
        if data is not None:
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
                continue
            await engine.on_audio(data)
        elif text is not None:
            if len(text) > 4096:
                await rt.emit({"type": "error", "code": "frame_too_large"})
                continue
            await _control(rt, engine, text)


async def _control(rt: SessionRuntime, engine: Engine | None, raw: str) -> None:
    from backend.schemas import WsClientMessage

    try:
        msg = WsClientMessage.model_validate(json.loads(raw))
    except (ValidationError, json.JSONDecodeError, TypeError):
        await rt.emit({"type": "error", "code": "bad_message"})
        return
    if msg.type == "ping":
        await rt.emit({"type": "pong"})
    elif msg.type == "end":
        await rt.emit({"type": "session_end", "reason": "client_end"})
        rt.closed = True
        await rt.ws.close(code=1000)
    elif msg.type == "quick_tap" and msg.card:
        stage = QUICK_STAGE.get(msg.card)
        args: dict[str, Any] = {
            "spin_stage": stage or rt.ctx.ui_state.get("spin_stage", "S"),
            "active_prompt_card": msg.card,
        }
        await run_tool(rt.ctx, "update_session_ui", args)
        await rt.whisper(quick_tap(msg.card, rt.ctx.language), "explicit_cue", 0.0)
    elif msg.type == "stage" and msg.stage:
        await run_tool(rt.ctx, "update_session_ui", {"spin_stage": msg.stage})
        if engine is not None:
            await engine.on_stage(msg.stage)
    elif msg.type in ("text_cue", "sim_beat"):
        if engine is None:
            await rt.emit(
                {
                    "type": "error",
                    "code": "silent_mode",
                    "detail": "Live coaching is off without consent; use quick taps.",
                }
            )
            return
        if msg.type == "sim_beat" and engine.name != "mock":
            return  # the live engine hears the simulator WAV through the audio mixer
        await engine.on_text(msg.text or "", msg.beat)
