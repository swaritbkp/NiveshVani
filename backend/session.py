"""Per-WebSocket session runtime shared by the mock and Gemini Live engines."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Protocol

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from backend.guardrails import compliance_screen, detect_injection
from backend.observability import METRICS, get_logger
from backend.prompt_cards import enforce_whisper, macro_phase, should_whisper
from backend.security import SessionBudget
from backend.tools import SessionContext

log = get_logger("session")


class Engine(Protocol):
    """Voice engine interface (mock or Gemini Live)."""

    name: str

    async def start(self) -> None: ...
    async def on_audio(self, chunk: bytes) -> None: ...
    async def on_text(self, text: str, beat: int | None = None) -> None: ...
    async def on_stage(self, stage: str) -> None: ...
    async def close(self) -> None: ...


class SessionRuntime:
    """Owns the socket, tool context, budget and the event stream to the browser."""

    def __init__(
        self, ws: WebSocket, ctx: SessionContext, budget: SessionBudget, consent: bool
    ) -> None:
        self.ws = ws
        self.ctx = ctx
        self.budget = budget
        self.consent = consent
        self.resumption_handle: str | None = None
        self.closed = False
        self.speaking_until = 0.0
        self.phase = "DISCOVERY_SPIN"
        self._send_lock = asyncio.Lock()
        ctx.emit = self.emit

    async def emit(self, event: dict[str, Any]) -> None:
        """Send one JSON event to the browser (no-op once closed)."""
        if self.closed or self.ws.application_state != WebSocketState.CONNECTED:
            return
        async with self._send_lock:
            try:
                await self.ws.send_json(event)
            except (RuntimeError, ConnectionError):
                self.closed = True

    async def send_audio(self, pcm: bytes) -> None:
        if self.closed or self.ws.application_state != WebSocketState.CONNECTED:
            return
        async with self._send_lock:
            try:
                await self.ws.send_bytes(pcm)
            except (RuntimeError, ConnectionError):
                self.closed = True

    async def transcript(self, speaker: str, text: str, final: bool = True) -> None:
        if final and text.strip():
            self.ctx.transcript.append({"speaker": speaker, "text": text.strip()})
        await self.emit({"type": "transcript", "speaker": speaker, "text": text, "final": final})

    async def whisper(self, text: str, trigger: str, ttft_ms: float | None = None) -> bool:
        """Deliver a coach whisper if the trigger allows it; returns True when sent."""
        if not should_whisper(trigger):
            METRICS.inc("whispers_suppressed_total", trigger=trigger)
            return False
        text = enforce_whisper(text)
        screen = compliance_screen(text)
        if screen.blocked:
            METRICS.inc("guardrail_triggers_total", rule="coach_output_compliance")
            await self.emit(
                {
                    "type": "guardrail",
                    "rule": "coach_output_compliance",
                    "detail": "Coach whisper withheld by compliance screen.",
                }
            )
            return False
        if ttft_ms is not None:
            METRICS.observe("whisper_ttft_ms", ttft_ms)
        self.speaking_until = time.monotonic() + 1.2
        await self.emit({"type": "whisper", "text": text, "trigger": trigger, "ttft_ms": ttft_ms})
        return True

    async def barge_in(self, started_ns: int) -> None:
        """Tell the browser to flush queued coach audio immediately."""
        self.speaking_until = 0.0
        latency = round((time.perf_counter_ns() - started_ns) / 1e6, 2)
        METRICS.inc("barge_in_total")
        await self.emit({"type": "barge_in", "latency_ms": latency})

    def advance_phase(self, stage: str) -> str | None:
        """Return the new macro phase when `stage` crosses one, else None (no-op)."""
        phase = macro_phase(stage)
        if phase == self.phase:
            return None
        self.phase = phase
        return phase

    @property
    def coach_speaking(self) -> bool:
        return time.monotonic() < self.speaking_until

    async def record_usage(self, tokens_in: int, tokens_out: int) -> None:
        delta = self.budget.add_usage(tokens_in, tokens_out)
        await self.emit(
            {
                "type": "usage",
                "tokens_in": self.budget.tokens_in,
                "tokens_out": self.budget.tokens_out,
                "cost_inr_delta": round(delta, 4),
                "cost_inr_session": round(self.budget.cost_inr, 4),
                "cap_inr": self.budget.settings.max_session_cost_inr,
            }
        )

    async def screen_client_text(self, text: str) -> bool:
        """Run injection and compliance screens; False means the text must not reach the model."""
        injection = detect_injection(text)
        if injection.blocked:
            for rule in injection.rules[:1]:
                METRICS.inc("guardrail_triggers_total", rule=rule)
            log.warning("prompt injection blocked", extra={"rule": "prompt_injection"})
            await self.emit(
                {
                    "type": "guardrail",
                    "rule": "prompt_injection",
                    "blocked": True,
                    "detail": injection.detail,
                }
            )
            return False
        compliance = compliance_screen(text)
        if compliance.blocked:
            for rule in compliance.rules:
                METRICS.inc("guardrail_triggers_total", rule=rule)
            await self.emit(
                {"type": "compliance_flag", "rules": compliance.rules, "detail": compliance.detail}
            )
            await self.whisper(
                "Guaranteed return mat bolo; risk saaf dasso.", "suitability_mismatch"
            )
        return True
