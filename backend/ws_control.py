"""JSON control frames on /ws/live: ping, end, Silent Quick-Tap, stage, text cues, tough case."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import ValidationError

from backend.prewarm_fastpath import apply_prewarm, prewarm_client
from backend.prompt_cards import quick_tap
from backend.schemas import WsClientMessage
from backend.session import Engine, SessionRuntime
from backend.session_controls import ControlsRequest, apply_controls
from backend.tools import run_tool
from backend.tough_live import run_tough

QUICK_STAGE = {
    "OBJECTION_FD": "OBJECTION",
    "OBJECTION_MARKET_FALL": "OBJECTION",
    "OBJECTION_LOCK_IN": "OBJECTION",
    "OBJECTION_FEES": "OBJECTION",
}


async def control(rt: SessionRuntime, engine: Engine | None, raw: str) -> None:
    try:
        msg = WsClientMessage.model_validate(json.loads(raw))
    except (ValidationError, json.JSONDecodeError, TypeError):
        await rt.emit({"type": "error", "code": "bad_message"})
        return
    handler = _HANDLERS.get(msg.type)
    if handler is not None:
        await handler(rt, engine, msg)


async def _ping(rt: SessionRuntime, _: Engine | None, __: Any) -> None:
    await rt.emit({"type": "pong"})


async def _end(rt: SessionRuntime, _: Engine | None, __: Any) -> None:
    await rt.emit({"type": "session_end", "reason": "client_end"})
    rt.closed = True
    await rt.ws.close(code=1000)


async def _quick_tap(rt: SessionRuntime, _: Engine | None, msg: Any) -> None:
    if not msg.card:
        return
    stage = QUICK_STAGE.get(msg.card)
    args: dict[str, Any] = {
        "spin_stage": stage or rt.ctx.ui_state.get("spin_stage", "S"),
        "active_prompt_card": msg.card,
    }
    await run_tool(rt.ctx, "update_session_ui", args)
    await rt.whisper(quick_tap(msg.card, rt.ctx.language), "explicit_cue", 0.0)


async def _stage(rt: SessionRuntime, engine: Engine | None, msg: Any) -> None:
    if not msg.stage:
        return
    await run_tool(rt.ctx, "update_session_ui", {"spin_stage": msg.stage})
    if engine is not None:
        await engine.on_stage(msg.stage)


async def _cue(rt: SessionRuntime, engine: Engine | None, msg: Any) -> None:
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


async def _controls(rt: SessionRuntime, _: Engine | None, msg: Any) -> None:
    req = ControlsRequest(intensity=msg.intensity, feedback=msg.feedback, capture=msg.capture)
    await apply_controls(rt, rt.ctx, req)


async def _switch_client(rt: SessionRuntime, client_id: str | None) -> None:
    if not client_id or client_id == rt.ctx.client_id:
        return
    record = await rt.ctx.store.get_client(client_id)
    if record is None:
        return
    rt.ctx.client_id = client_id
    rt.ctx.vault.register_client(record)
    rt.ctx.canvas.goal = None
    rt.ctx.canvas.risk = ""
    await prewarm_client(client_id, rt.ctx.store, rt.ctx.knowledge)
    await apply_prewarm(rt.ctx, resumed=False)


async def _select_client(rt: SessionRuntime, _: Engine | None, msg: Any) -> None:
    await _switch_client(rt, msg.client_id)


async def _tough(rt: SessionRuntime, _: Engine | None, msg: Any) -> None:
    await _switch_client(rt, msg.client_id)
    result = await run_tough(rt)
    await rt.emit({"type": "tough_case", **{k: v for k, v in result.items() if k != "line"}})


_HANDLERS: dict[str, Callable[[SessionRuntime, Engine | None, Any], Awaitable[None]]] = {
    "ping": _ping,
    "end": _end,
    "quick_tap": _quick_tap,
    "stage": _stage,
    "text_cue": _cue,
    "sim_beat": _cue,
    "controls": _controls,
    "simulate_tough": _tough,
    "select_client": _select_client,
}
