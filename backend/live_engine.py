"""Gemini Live engine (google-genai SDK, Vertex AI, us-central1).

Bridges browser PCM to `client.aio.live.connect`, runs tool calls, flushes
audio on barge-in, tracks usage for the credit guard, and keeps the session
resumption handle so a reconnect resumes the same conversation.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Any

from google.genai import types

from backend.config import Settings
from backend.observability import get_logger
from backend.prompt_cards import stage_card, system_instruction
from backend.session import SessionRuntime
from backend.tools import FUNCTION_DECLARATIONS, run_tool

log = get_logger("live_engine")
PCM_MIME = "audio/pcm;rate=16000"
DOMAIN_VOCABULARY = (
    "Nivesh Vaani",
    "SIP",
    "AMFI",
    "ARN",
    "EUIN",
    "SEBI",
    "FD",
    "PMS",
    "Gurpreet",
    "Ludhiana",
)


def input_transcription_config(settings: Settings) -> types.AudioTranscriptionConfig:
    """Input transcription biased to domain terms when the installed SDK supports it.

    `custom_vocabulary` is only set if the SDK model has the field (older google-genai
    versions lack it) and LIVE_CUSTOM_VOCABULARY is on (turn off if the endpoint rejects it).
    """
    fields = getattr(types.AudioTranscriptionConfig, "model_fields", {})
    if settings.live_custom_vocabulary and "custom_vocabulary" in fields:
        return types.AudioTranscriptionConfig(custom_vocabulary=list(DOMAIN_VOCABULARY))
    return types.AudioTranscriptionConfig()


def build_live_config(
    settings: Settings, language: str, resumption_handle: str | None = None
) -> types.LiveConnectConfig:
    """Live config: audio out, both transcriptions, built-in VAD, compression, resumption.

    `enable_affective_dialog` is intentionally never set.
    """
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=system_instruction(language),
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=settings.live_voice)
            )
        ),
        input_audio_transcription=input_transcription_config(settings),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                disabled=False,
                start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_LOW,
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,
                prefix_padding_ms=200,
                silence_duration_ms=700,
            ),
            activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,
        ),
        context_window_compression=types.ContextWindowCompressionConfig(
            trigger_tokens=24_000, sliding_window=types.SlidingWindow(target_tokens=12_000)
        ),
        session_resumption=types.SessionResumptionConfig(handle=resumption_handle),
        tools=[types.Tool(function_declarations=FUNCTION_DECLARATIONS)],  # type: ignore[list-item]
    )


def make_client(settings: Settings) -> Any:  # pragma: no cover - needs GCP credentials
    from google import genai

    return genai.Client(vertexai=True, project=settings.gcp_project, location=settings.gcp_location)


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
        self._first_output_seen = False
        self._turn_text = ""

    async def start(self) -> None:
        settings = self.rt.ctx.settings
        config = build_live_config(settings, self.rt.ctx.language, self.resume_handle)
        self._cm = self.client.aio.live.connect(model=settings.live_model, config=config)
        self.session = await self._cm.__aenter__()
        self._reader = asyncio.create_task(self._read_loop())
        await self.rt.emit(
            {
                "type": "engine",
                "engine": self.name,
                "model": settings.live_model,
                "resumed": bool(self.resume_handle),
            }
        )

    async def on_audio(self, chunk: bytes) -> None:
        if self._turn_started_ns is None:
            self._turn_started_ns = time.perf_counter_ns()
        await self.session.send_realtime_input(audio=types.Blob(data=chunk, mime_type=PCM_MIME))

    async def on_text(self, text: str, beat: int | None = None) -> None:
        if not await self.rt.screen_client_text(text):
            return
        self._turn_started_ns = time.perf_counter_ns()
        self._first_output_seen = False
        await self.session.send_client_content(
            turns=types.Content(role="user", parts=[types.Part(text=text)]), turn_complete=True
        )

    async def on_stage(self, stage: str) -> None:
        """Push a concise SPIN card mid-session (append-only by default to keep the cache)."""
        card = stage_card(stage, self.rt.ctx.language)
        if self.rt.ctx.settings.prompt_card_mode == "context_update":
            await self.session.send_context_update(
                system_instruction=system_instruction(self.rt.ctx.language) + "\n" + card
            )
        else:
            await self.session.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=card)]),
                turn_complete=False,
            )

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
        content = getattr(message, "server_content", None)
        if content is not None:
            await self._handle_content(content)
        tool_call = getattr(message, "tool_call", None)
        if tool_call is not None and tool_call.function_calls:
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
        heard = getattr(content, "input_transcription", None)
        if heard is not None and heard.text:
            await self.rt.transcript("client", heard.text, final=bool(heard.finished))
            if heard.finished:
                await self.rt.screen_client_text(heard.text)
        spoken = getattr(content, "output_transcription", None)
        if spoken is not None and spoken.text:
            ttft = None
            if not self._first_output_seen and self._turn_started_ns is not None:
                ttft = round((time.perf_counter_ns() - self._turn_started_ns) / 1e6, 2)
                self._first_output_seen = True
            self._turn_text += spoken.text
            await self.rt.whisper(self._turn_text, "explicit_cue", ttft)
        turn = getattr(content, "model_turn", None)
        for part in getattr(turn, "parts", None) or []:
            blob = getattr(part, "inline_data", None)
            if blob is not None and blob.data:
                await self.rt.send_audio(blob.data)
        if getattr(content, "turn_complete", False):
            self._turn_started_ns = None
            self._first_output_seen = False
            self._turn_text = ""

    async def _handle_tool_call(self, calls: list[Any]) -> None:
        responses = []
        for call in calls:
            args = dict(call.args or {})
            result = await run_tool(self.rt.ctx, call.name, args)
            if call.name == "update_session_ui" and "spin_stage" in args:
                with contextlib.suppress(Exception):
                    await self.on_stage(str(args["spin_stage"]))
            responses.append(types.FunctionResponse(id=call.id, name=call.name, response=result))
        await self.session.send_tool_response(function_responses=responses)
