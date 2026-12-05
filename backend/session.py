"""Per-WebSocket session runtime shared by the mock and Gemini Live engines."""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Any, Protocol

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from backend.audio_pipeline import DropOldestQueue
from backend.canvas_session import on_transcript
from backend.closure_engine import closure_hook
from backend.guardrails import compliance_screen, detect_injection, needs_escalation
from backend.observability import METRICS, get_logger, turn_id_var
from backend.pii_vault import scrub_transcript_pii
from backend.prompt_cards import enforce_whisper, macro_phase
from backend.security import SessionBudget
from backend.session_controls import whisper_allowed
from backend.tools import SessionContext, run_tool
from backend.wealth_guardrails import fix_for, wealth_screen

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
        self.generation = 0
        self.persisted_cost = 0.0
        self._send_lock = asyncio.Lock()
        self._outbound: DropOldestQueue[tuple[int, bytes]] = DropOldestQueue(
            ctx.settings.audio_out_queue_max, "out"
        )
        self._sender: asyncio.Task[None] | None = None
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

    async def send_audio(self, pcm: bytes, generation: int | None = None) -> None:
        """Queue coach audio for the browser, fenced by turn generation.

        Audio stamped with an older generation (a turn the client already interrupted)
        is dropped here and never reaches the speaker.
        """
        gen = self.generation if generation is None else generation
        if self.closed:
            return
        if gen < self.generation:
            METRICS.inc("audio_frames_dropped_total", direction="out", reason="stale_generation")
            return
        self._outbound.put((gen, pcm))
        if self._sender is None or self._sender.done():
            self._sender = asyncio.create_task(self._send_loop())

    async def _send_loop(self) -> None:
        while not self.closed:
            gen, pcm = await self._outbound.get()
            try:
                await self._send_frame(gen, pcm)
            finally:
                self._outbound.task_done()

    async def _send_frame(self, gen: int, pcm: bytes) -> None:
        if self.ws.application_state != WebSocketState.CONNECTED:
            return
        async with self._send_lock:
            if gen != self.generation:  # checked under the lock: no stale frame after a flush
                METRICS.inc(
                    "audio_frames_dropped_total", direction="out", reason="stale_generation"
                )
                return
            try:
                await self.ws.send_bytes(pcm)
            except (RuntimeError, ConnectionError):
                self.closed = True

    async def drain_audio(self, timeout_s: float = 2.0) -> None:
        """Wait until queued coach audio is sent or dropped (tests, graceful close)."""
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._outbound.join(), timeout_s)

    async def aclose(self) -> None:
        """Stop the outbound sender (idempotent)."""
        self.closed = True
        self._outbound.clear()
        if self._sender is not None:
            self._sender.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._sender

    async def transcript(
        self, speaker: str, text: str, final: bool = True, gloss: str = ""
    ) -> None:
        """Emit a caption; `gloss` is an English subtitle when one is known (scripted beats)."""
        text = scrub_transcript_pii(text)
        if final and text.strip():
            self.ctx.transcript.append({"speaker": speaker, "text": text.strip()})
            await on_transcript(self.ctx, speaker, text)
            if speaker == "client":
                await closure_hook(self, text)
        event = {"type": "transcript", "speaker": speaker, "text": text, "final": final}
        await self.emit({**event, "gloss": gloss} if gloss else event)

    async def whisper(
        self, text: str, trigger: str, ttft_ms: float | None = None, gloss: str = ""
    ) -> bool:
        """Deliver a coach whisper if the trigger allows it; returns True when sent."""
        if not whisper_allowed(self.ctx, trigger):
            METRICS.inc("whispers_suppressed_total", trigger=trigger)
            return False
        text = enforce_whisper(text)
        screen = compliance_screen(text)
        if screen.blocked or wealth_screen(text).blocked:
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
        event = {"type": "whisper", "text": text, "trigger": trigger, "ttft_ms": ttft_ms}
        await self.emit({**event, "gloss": gloss} if gloss else event)
        return True

    async def barge_in(self, started_ns: int) -> None:
        """Client spoke over the coach: fence the old turn, flush queued audio, tell the browser.

        `latency_ms` is detection latency (turn start → interrupt); `flush_ms` is how long the
        server took to invalidate and drop the stale turn's audio.
        """
        flush_start = time.perf_counter_ns()
        self.generation += 1
        turn_id_var.set(str(self.generation))
        dropped = self._outbound.clear()
        if dropped:
            METRICS.inc("audio_frames_dropped_total", dropped, direction="out", reason="barge_in")
        self.speaking_until = 0.0
        flush_ms = round((time.perf_counter_ns() - flush_start) / 1e6, 3)
        latency = round((time.perf_counter_ns() - started_ns) / 1e6, 2)
        METRICS.inc("barge_in_total")
        METRICS.observe("barge_in_flush_ms", flush_ms)
        log.info("barge_in", extra={"event_type": "barge_in", "latency_ms": flush_ms})
        await self.emit(
            {
                "type": "barge_in",
                "latency_ms": latency,
                "flush_ms": flush_ms,
                "generation": self.generation,
                "frames_dropped": dropped,
            }
        )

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
        await self.flag_wealth(text, set(compliance.rules))
        await self.enforce_scope(text)
        return True

    async def flag_wealth(self, text: str, seen: set[str]) -> None:
        """Surface wealth guardrail rules (a)–(g) on the distributor's screen."""
        rules = [r for r in wealth_screen(text).rules if r not in seen]
        if rules:
            fix, doc_ids = fix_for(rules)
            for rule in rules:
                METRICS.inc("guardrail_triggers_total", rule=rule)
            await self.emit(
                {"type": "compliance_flag", "rules": rules, "detail": fix, "doc_ids": doc_ids}
            )

    async def enforce_scope(self, text: str) -> None:
        """Force a branch-head hand-off for PMS/AIF/RIA or ₹50L+ discretionary asks.

        The model is told to escalate; this server-side rule makes sure it happens even
        when the model does not call the tool.
        """
        if not needs_escalation(text) or self.ctx.escalations:
            return
        METRICS.inc("guardrail_triggers_total", rule="forced_escalation")
        await run_tool(
            self.ctx,
            "escalate_to_branch_head",
            {
                "client_id": self.ctx.client_id,
                "reason": "Outside MFD scope (PMS/AIF/RIA or ₹50L+ ticket): forced by guardrail.",
                "product_requested": "PMS/AIF/RIA",
            },
        )
        await self.emit({"type": "guardrail", "rule": "forced_escalation", "blocked": False})
