"""Gemini Live engine (google-genai SDK; Vertex AI by default, Gemini API optional).

Bridges browser PCM to the Live session, runs tool calls (non-blocking when enabled),
forwards speech state, interim captions, transcriptions and interaction status to the
PWA, flushes audio on barge-in, tracks usage for the credit guard, pushes cache-aware
context updates only on macro phase changes, and keeps the resumption handle.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Any

from google.genai import types

from backend.live_config import (
    DOMAIN_VOCABULARY,
    build_live_config,
    function_response,
    input_transcription_config,
    make_client,
    open_live_session,
)
from backend.observability import METRICS, get_logger
from backend.pii_vault import assert_zero_pii_outbound, scrub_transcript_pii
from backend.prewarm_fastpath import on_interim
from backend.prompt_cards import phase_instruction, stage_card
from backend.session import SessionRuntime
from backend.tools import run_tool

__all__ = [
    "DOMAIN_VOCABULARY",
    "PCM_MIME",
    "GeminiLiveEngine",
    "build_live_config",
    "input_transcription_config",
    "make_client",
]
log = get_logger("live_engine")
PCM_MIME = "audio/pcm;rate=16000"
_SPEECH = {"ACTIVITY_START": "SPEECH", "ACTIVITY_END": "NON_SPEECH"}


def _enum_name(value: Any) -> str:
    raw = str(getattr(value, "value", value) or "")
    return raw.rsplit(".", 1)[-1].replace("INTERACTION_STATUS_", "")


class GeminiLiveEngine:
    """One Gemini Live session per browser WebSocket."""

    name = "gemini_live"

    def __init__(self, rt: SessionRuntime, client: Any, resume_handle: str | None = None) -> None:
        self.rt = rt
        self.client = client
        self.resume_handle = resume_handle
        self.session: Any = None
        self._cm: Any = None
        self._reader: asyncio.Task[None] | None = None
        self._turn_started_ns: int | None = None
        self._heard_at_ns: int | None = None  # TTFA anchor: the client's latest speech this turn
        self._first_output_seen = False
        self._turn_text = ""
        self._heard_text = ""  # client words so far this utterance (fast-path input)
        self.fallback_used = False

    async def start(self) -> None:
        settings = self.rt.ctx.settings
        self._cm, self.session, self.fallback_used = await open_live_session(
            self.client, settings, self.rt.ctx.language, self.resume_handle
        )
        self._reader = asyncio.create_task(self._read_loop())
        await self.rt.emit(
            {
                "type": "engine",
                "engine": self.name,
                "model": settings.live_model,
                "endpoint": settings.live_endpoint,
                "resumed": bool(self.resume_handle),
                "config_fallback": self.fallback_used,
            }
        )

    async def on_audio(self, chunk: bytes) -> None:
        if self._turn_started_ns is None:
            self._turn_started_ns = time.perf_counter_ns()
        await self.session.send_realtime_input(audio=types.Blob(data=chunk, mime_type=PCM_MIME))

    async def on_text(self, text: str, beat: int | None = None) -> None:
        if not await self.rt.screen_client_text(text):
            return
        self._turn_started_ns = self._heard_at_ns = time.perf_counter_ns()
        self._first_output_seen = False
        await self.session.send_client_content(
            turns=types.Content(role="user", parts=[types.Part(text=self._out(text))]),
            turn_complete=True,
        )

    def _out(self, payload: Any, boundary: str = "live_client_content") -> Any:
        """Every byte of text we hand the Live model passes the Zero-PII firewall."""
        return assert_zero_pii_outbound(payload, boundary=boundary, session_vault=self.rt.ctx.vault)

    async def on_stage(self, stage: str) -> None:
        """Macro phase change: one context update. Within a phase: append a stage card.

        `send_context_update` is not in the public Live API docs (it exists in SDK 3.7),
        so any failure falls back to the documented `send_client_content`.
        """
        language = self.rt.ctx.language
        phase = self.rt.advance_phase(stage)
        if phase and await self._context_update(phase, language):
            return
        await self.session.send_client_content(
            turns=types.Content(
                role="user", parts=[types.Part(text=self._out(stage_card(stage, language)))]
            ),
            turn_complete=False,
        )

    async def _context_update(self, phase: str, language: str) -> bool:
        updater = getattr(self.session, "send_context_update", None)
        if not (self.rt.ctx.settings.live_enable_context_updates and callable(updater)):
            return False
        try:
            await updater(system_instruction=self._out(phase_instruction(phase, language)))
        except Exception as exc:
            METRICS.inc("context_update_fallback_total")
            log.warning("context update rejected (%s); using client content", type(exc).__name__)
            return False
        log.info("context_update", extra={"event_type": "context_update", "phase": phase})
        await self.rt.emit({"type": "context_update", "phase": phase})
        return True

    async def close(self) -> None:
        if self._reader is not None:
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader
        if self._cm is not None:
            with contextlib.suppress(Exception):
                await self._cm.__aexit__(None, None, None)

    async def _read_loop(self) -> None:
        try:
            while not self.rt.closed:
                async for message in self.session.receive():
                    await self.handle_message(message)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("live receive loop ended: %s", type(exc).__name__)
            await self.rt.emit(
                {
                    "type": "engine_error",
                    "detail": "Live session dropped",
                    "resumable": bool(self.rt.resumption_handle),
                }
            )

    async def handle_message(self, message: Any) -> None:
        """Dispatch one LiveServerMessage (duck-typed so tests can use fakes)."""
        activity = getattr(message, "voice_activity", None)
        state = _SPEECH.get(_enum_name(getattr(activity, "voice_activity_type", None)))
        if state:
            if state == "SPEECH":
                await self._flush_heard()  # a new client utterance closes the previous one
            else:
                self._heard_at_ns = time.perf_counter_ns()  # client stopped speaking
            await self.rt.emit({"type": "speech_state", "state": state})
        content = getattr(message, "server_content", None)
        if content is not None:
            await self._handle_content(content)
        tool_call = getattr(message, "tool_call", None)
        if tool_call is not None and tool_call.function_calls:
            await self._flush_heard()
            await self._handle_tool_call(tool_call.function_calls)
        usage = getattr(message, "usage_metadata", None)
        if usage is not None:
            await self.rt.record_usage(
                int(usage.prompt_token_count or 0), int(usage.response_token_count or 0)
            )
        update = getattr(message, "session_resumption_update", None)
        if update is not None and getattr(update, "resumable", False) and update.new_handle:
            self.rt.resumption_handle = update.new_handle
            await self.rt.emit({"type": "resumption", "handle": update.new_handle})
        if getattr(message, "go_away", None) is not None:
            await self.rt.emit({"type": "go_away", "resumable": bool(self.rt.resumption_handle)})

    async def _handle_content(self, content: Any) -> None:
        if getattr(content, "interrupted", False):
            await self.rt.barge_in(self._turn_started_ns or time.perf_counter_ns())
        status = _enum_name(getattr(content, "interaction_status", None))
        if status in {"IN_PROGRESS", "IDLE", "REQUIRES_ACTION"}:
            await self.rt.emit({"type": "interaction_status", "status": status})
        await self._transcripts(content)
        turn = getattr(content, "model_turn", None)
        if turn is not None or getattr(content, "turn_complete", False):
            await self._flush_heard()  # model output or turn end closes the client utterance
        for part in getattr(turn, "parts", None) or []:  # never assume one part per event
            blob = getattr(part, "inline_data", None)
            if blob is not None and blob.data:
                await self.rt.send_audio(blob.data)
        if getattr(content, "turn_complete", False):
            self._turn_started_ns = self._heard_at_ns = None
            self._first_output_seen = False
            self._turn_text = ""

    async def _transcripts(self, content: Any) -> None:
        interim = getattr(content, "interim_input_transcription", None)
        if interim is not None and getattr(interim, "text", None):
            text = scrub_transcript_pii(interim.text)
            await self.rt.emit({"type": "interim_input_transcription", "text": text})
            await on_interim(self.rt.ctx, text, self.rt.generation)  # card before the model
        heard = getattr(content, "input_transcription", None)
        if heard is not None and heard.text:
            text = scrub_transcript_pii(heard.text)  # before session state or any downstream API
            # Vertex Live sends no interim events and leaves `finished` unset, so chunks build
            # one utterance here: it drives the card fast path and the rolling caption, and is
            # flushed as the final transcript when the utterance ends (`_flush_heard`).
            self._heard_text = f"{self._heard_text}{text}"[-600:]  # chunks carry their spaces
            self._heard_at_ns = time.perf_counter_ns()
            await self.rt.transcript("client", self._heard_text, final=False)
            await on_interim(self.rt.ctx, self._heard_text, self.rt.generation)
        if heard is not None and heard.finished:
            await self._flush_heard()
        spoken = getattr(content, "output_transcription", None)
        if spoken is not None and spoken.text:
            await self._flush_heard()  # the coach answering means the client line is over
            await self.rt.whisper(self._accumulate(spoken.text), "explicit_cue", self._ttft())

    async def _flush_heard(self) -> None:
        """Emit the buffered client utterance once as final: captions, guardrails, closure."""
        text, self._heard_text = self._heard_text.strip(), ""
        if text:
            await self.rt.transcript("client", text, final=True)
            await self.rt.screen_client_text(text)

    def _accumulate(self, text: str) -> str:
        self._turn_text += text
        return self._turn_text

    def _ttft(self) -> float | None:
        """Ms from the client's latest heard speech (or the turn's first audio) to coach output.

        Mic audio streams continuously, so the first-chunk anchor alone counted the client's
        whole utterance (Beat 4 showed 18.8 s); the latest heard speech is the honest start.
        """
        anchor = self._heard_at_ns or self._turn_started_ns
        if self._first_output_seen or anchor is None:
            return None
        self._first_output_seen = True
        return round((time.perf_counter_ns() - anchor) / 1e6, 2)

    async def _handle_tool_call(self, calls: list[Any]) -> None:
        settings = self.rt.ctx.settings
        responses = []
        for call in calls:
            args = dict(call.args or {})
            result = await run_tool(self.rt.ctx, call.name, args)
            if call.name == "update_session_ui" and "spin_stage" in args:
                with contextlib.suppress(Exception):
                    await self.on_stage(str(args["spin_stage"]))
            result = self._out(result, "live_tool_response")  # run_tool already scrubbed; belt
            responses.append(function_response(settings, call.id, call.name, result))
        await self.session.send_tool_response(function_responses=responses)
