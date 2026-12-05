"""Gemini Live connection config, client factory and connect-time fallback.

Every optional Live feature is behind an env kill switch and an SDK field check, so
an older google-genai or an endpoint that rejects a field never breaks the demo:
`open_live_session` retries once with a minimal safe config on a config rejection.
"""

from __future__ import annotations

from typing import Any

from google.genai import types

from backend.config import Settings
from backend.observability import get_logger
from backend.pii_vault import assert_zero_pii_outbound
from backend.prompt_cards import system_instruction
from backend.tools import FUNCTION_DECLARATIONS

log = get_logger("live_config")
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
_REJECTION_HINTS = ("invalid", "unknown name", "not supported", "unsupported", "unrecognized")


def has_field(model: Any, name: str) -> bool:
    """True when the installed SDK's pydantic model declares `name`."""
    return name in getattr(model, "model_fields", {})


def make_client(settings: Settings, *, location: str | None = None) -> Any:
    """Vertex AI (default, GCP credits) or the Gemini Developer API (GEMINI_API_KEY)."""
    from google import genai

    if settings.use_vertexai:
        return genai.Client(
            vertexai=True,
            project=settings.gcp_project,
            location=location or settings.gcp_location,
        )
    return genai.Client(api_key=settings.gemini_api_key)


def make_text_client(settings: Settings) -> Any:
    """Vertex AI text/ADK client at `settings.text_location` (global), or Gemini API."""
    return make_client(settings, location=settings.text_location)


def input_transcription_config(settings: Settings) -> types.AudioTranscriptionConfig:
    """Input transcription biased to domain terms when the SDK has `custom_vocabulary`."""
    if settings.live_custom_vocabulary and has_field(
        types.AudioTranscriptionConfig, "custom_vocabulary"
    ):
        return types.AudioTranscriptionConfig(custom_vocabulary=list(DOMAIN_VOCABULARY))
    return types.AudioTranscriptionConfig()


def speech_config(settings: Settings, minimal: bool = False) -> types.SpeechConfig:
    voice = types.VoiceConfig(
        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=settings.live_voice)
    )
    # Native-audio Live models reject language_code; it is sent only when explicitly set.
    if not minimal and settings.live_language and has_field(types.SpeechConfig, "language_code"):
        return types.SpeechConfig(voice_config=voice, language_code=settings.live_language)
    return types.SpeechConfig(voice_config=voice)


def _sensitivity(enum: Any, prefix: str, level: str) -> Any:
    return getattr(enum, f"{prefix}_{level}", None) or getattr(enum, f"{prefix}_LOW")


def realtime_input_config(settings: Settings) -> types.RealtimeInputConfig | None:
    """Tuned automatic VAD for noisy shop counters; None (server defaults) when switched off."""
    if not settings.live_enable_vad_tuning:
        return None
    return types.RealtimeInputConfig(
        automatic_activity_detection=types.AutomaticActivityDetection(
            disabled=False,
            start_of_speech_sensitivity=_sensitivity(
                types.StartSensitivity, "START_SENSITIVITY", settings.vad_start_sensitivity
            ),
            end_of_speech_sensitivity=_sensitivity(
                types.EndSensitivity, "END_SENSITIVITY", settings.vad_end_sensitivity
            ),
            prefix_padding_ms=settings.vad_prefix_padding_ms,
            silence_duration_ms=settings.vad_silence_duration_ms,
        ),
        activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,
    )


def non_blocking_enabled(settings: Settings) -> bool:
    return settings.live_enable_non_blocking_tools and has_field(
        types.FunctionDeclaration, "behavior"
    )


def function_declarations(settings: Settings, minimal: bool = False) -> list[dict[str, Any]]:
    """Tool declarations, marked NON_BLOCKING when enabled and supported."""
    if minimal or not non_blocking_enabled(settings):
        return [dict(d) for d in FUNCTION_DECLARATIONS]
    return [{**d, "behavior": "NON_BLOCKING"} for d in FUNCTION_DECLARATIONS]


def build_live_config(
    settings: Settings,
    language: str,
    resumption_handle: str | None = None,
    minimal: bool = False,
) -> types.LiveConnectConfig:
    """Live config: AUDIO out, both transcriptions, tools; plus optional tuned features.

    `minimal=True` is the safe fallback (no VAD tuning, vocabulary, language code,
    non-blocking flags, thinking level or compression). `enable_affective_dialog` and
    `proactivity` are intentionally never set.
    """
    tools = [types.Tool(function_declarations=function_declarations(settings, minimal))]  # type: ignore[list-item]
    base: dict[str, Any] = {
        "response_modalities": [types.Modality.AUDIO],
        "system_instruction": assert_zero_pii_outbound(
            system_instruction(language), boundary="live_system_instruction"
        ),
        "speech_config": speech_config(settings, minimal),
        "output_audio_transcription": types.AudioTranscriptionConfig(),
        "tools": tools,
    }
    if resumption_handle or not minimal:
        base["session_resumption"] = types.SessionResumptionConfig(handle=resumption_handle)
    if minimal:
        return types.LiveConnectConfig(
            input_audio_transcription=types.AudioTranscriptionConfig(), **base
        )
    extra: dict[str, Any] = {
        "input_audio_transcription": input_transcription_config(settings),
        "context_window_compression": types.ContextWindowCompressionConfig(
            trigger_tokens=24_000, sliding_window=types.SlidingWindow(target_tokens=12_000)
        ),
    }
    vad = realtime_input_config(settings)
    if vad is not None:
        extra["realtime_input_config"] = vad
    if settings.thinking_level and has_field(types.ThinkingConfig, "thinking_level"):
        extra["thinking_config"] = types.ThinkingConfig(thinking_level=settings.thinking_level)
    return types.LiveConnectConfig(**base, **extra)


def is_config_rejection(exc: BaseException) -> bool:
    """A handshake failure plausibly caused by an optional field (400 / WS 1007 / invalid)."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in (400, 1007, 1008, "INVALID_ARGUMENT"):
        return True
    text = f"{type(exc).__name__} {exc}".lower()
    return any(hint in text for hint in _REJECTION_HINTS)


def optional_flags(settings: Settings) -> dict[str, Any]:
    """Which optional Live features this config asks for (for smoke reports and logs)."""
    return {
        "vad_tuning": settings.live_enable_vad_tuning,
        "custom_vocabulary": settings.live_custom_vocabulary,
        "language_code": settings.live_language or None,
        "non_blocking_tools": non_blocking_enabled(settings),
        "context_updates": settings.live_enable_context_updates,
        "thinking_level": settings.thinking_level or None,
    }


async def open_live_session(
    client: Any, settings: Settings, language: str, resumption_handle: str | None = None
) -> tuple[Any, Any, bool]:
    """Open a Live session; on a config rejection retry once with the minimal config.

    Returns (context_manager, session, fallback_used).
    """
    config = build_live_config(settings, language, resumption_handle)
    cm = client.aio.live.connect(model=settings.live_model, config=config)
    try:
        return cm, await cm.__aenter__(), False
    except Exception as exc:
        if not is_config_rejection(exc):
            raise
        log.warning(
            "live_config_fallback",
            extra={
                "event_type": "live_config_fallback",
                "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                "stripped": [k for k, v in optional_flags(settings).items() if v],
            },
        )
    minimal = build_live_config(settings, language, resumption_handle, minimal=True)
    cm = client.aio.live.connect(model=settings.live_model, config=minimal)
    return cm, await cm.__aenter__(), True


def tool_scheduling(name: str, result: dict[str, Any]) -> str:
    """INTERRUPT only for high-priority suitability warnings; otherwise WHEN_IDLE."""
    flag = str(result.get("suitability_flag", "")).lower()
    if name == "escalate_to_branch_head" or "mismatch" in flag or "escalat" in flag:
        return "INTERRUPT"
    return "WHEN_IDLE"


def function_response(
    settings: Settings, call_id: str | None, name: str, result: dict[str, Any]
) -> types.FunctionResponse:
    """Tool response keeping the {status, retryable, message, ...} contract.

    For NON_BLOCKING tools the Live API reads `scheduling` from inside the `response`
    object (SILENT / WHEN_IDLE / INTERRUPT), not from a separate field.
    """
    if non_blocking_enabled(settings):
        result = {**result, "scheduling": tool_scheduling(name, result)}
    return types.FunctionResponse(id=call_id, name=name, response=result)
