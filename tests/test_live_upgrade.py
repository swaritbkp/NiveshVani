"""Live API upgrade: dual endpoint, tunable VAD, connect fallback, server events, tools."""

from __future__ import annotations

import logging
from types import SimpleNamespace as NS
from typing import Any

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from backend import live_config
from backend.live_config import (
    build_live_config,
    function_declarations,
    function_response,
    is_config_rejection,
    open_live_session,
    optional_flags,
    tool_scheduling,
)
from backend.live_engine import GeminiLiveEngine
from tests.conftest import build_app, make_settings, next_event
from tests.test_live_engine import FakeConnect, FakeSession


def test_dual_endpoint_client(monkeypatch: pytest.MonkeyPatch) -> None:
    from google import genai

    made: list[dict[str, Any]] = []
    monkeypatch.setattr(genai, "Client", lambda **kw: made.append(kw) or kw)
    vertex = make_settings(monkeypatch, GOOGLE_CLOUD_PROJECT="p1", GCP_LOCATION="asia-south1")
    live_config.make_client(vertex)
    assert made[-1] == {"vertexai": True, "project": "p1", "location": "asia-south1"}
    assert vertex.live_endpoint == "vertexai"
    api = make_settings(
        monkeypatch,
        USE_VERTEXAI="false",
        GEMINI_API_KEY="k-test",
        GEMINI_LIVE_MODEL="gemini-4-live",
    )
    live_config.make_client(api)
    assert made[-1] == {"api_key": "k-test"}
    assert api.live_endpoint == "gemini-api" and api.live_model == "gemini-4-live"
    assert "k-test" not in repr(api)


def test_validate_requires_key_for_gemini_api(monkeypatch: pytest.MonkeyPatch) -> None:
    s = make_settings(monkeypatch, MOCK_LIVE="0", USE_VERTEXAI="false", WEBHOOK_SECRET="x" * 32)
    assert any("GEMINI_API_KEY" in p for p in s.validate())


def test_full_config_defaults(settings) -> None:  # type: ignore[no-untyped-def]
    cfg = build_live_config(settings, "pa")
    assert cfg.speech_config.language_code is None  # native audio rejects language_code
    vad = cfg.realtime_input_config.automatic_activity_detection
    assert vad.start_of_speech_sensitivity == types.StartSensitivity.START_SENSITIVITY_LOW
    assert vad.end_of_speech_sensitivity == types.EndSensitivity.END_SENSITIVITY_LOW
    assert (vad.prefix_padding_ms, vad.silence_duration_ms) == (200, 800)
    assert cfg.tools[0].function_declarations[0].behavior == types.Behavior.NON_BLOCKING
    assert cfg.thinking_config is None and cfg.enable_affective_dialog is None
    assert cfg.proactivity is None


def test_env_tuning_and_kill_switches(monkeypatch: pytest.MonkeyPatch) -> None:
    s = make_settings(
        monkeypatch,
        LIVE_ENABLE_VAD_TUNING="0",
        GEMINI_LIVE_LANGUAGE="",
        LIVE_ENABLE_NON_BLOCKING_TOOLS="0",
        GEMINI_THINKING_LEVEL="minimal",
    )
    cfg = build_live_config(s, "hi")
    assert cfg.realtime_input_config is None
    assert cfg.speech_config.language_code is None
    assert cfg.tools[0].function_declarations[0].behavior is None
    assert cfg.thinking_config.thinking_level == types.ThinkingLevel.MINIMAL
    monkeypatch.delenv("GEMINI_LIVE_LANGUAGE")  # primary unset -> LIVE_LANGUAGE_CODE alias
    tuned = make_settings(
        monkeypatch,
        LIVE_ENABLE_VAD_TUNING="1",
        VAD_START_SENSITIVITY="high",
        VAD_SILENCE_DURATION_MS="650",
        LIVE_LANGUAGE_CODE="hi-IN",
    )
    vad = build_live_config(tuned, "hi").realtime_input_config.automatic_activity_detection
    assert vad.start_of_speech_sensitivity == types.StartSensitivity.START_SENSITIVITY_HIGH
    assert vad.silence_duration_ms == 650
    assert build_live_config(tuned, "hi").speech_config.language_code == "hi-IN"


def test_minimal_config_strips_optional_fields(settings) -> None:  # type: ignore[no-untyped-def]
    cfg = build_live_config(settings, "pa", minimal=True)
    assert cfg.response_modalities == [types.Modality.AUDIO]
    assert cfg.speech_config.voice_config.prebuilt_voice_config.voice_name == "Despina"
    assert cfg.speech_config.language_code is None
    assert cfg.input_audio_transcription.custom_vocabulary is None
    assert (
        cfg.output_audio_transcription is not None and len(cfg.tools[0].function_declarations) == 5
    )
    assert cfg.realtime_input_config is None and cfg.context_window_compression is None
    assert cfg.tools[0].function_declarations[0].behavior is None
    assert build_live_config(settings, "pa", "h-9", minimal=True).session_resumption.handle == "h-9"


def test_rejection_detection() -> None:
    assert is_config_rejection(NS(code=400))  # type: ignore[arg-type]
    assert is_config_rejection(ValueError("Invalid JSON payload: Unknown name 'custom_vocabulary'"))
    assert is_config_rejection(RuntimeError("field not supported for this model"))
    assert not is_config_rejection(PermissionError("403 caller lacks permission"))


class Rejecting(FakeConnect):
    async def __aenter__(self) -> FakeSession:
        raise ValueError("1007 Invalid argument: realtime_input_config")


async def test_connect_falls_back_once(settings, caplog: pytest.LogCaptureFixture) -> None:  # type: ignore[no-untyped-def]
    configs: list[Any] = []
    session = FakeSession()

    def connect(model: str, config: Any) -> FakeConnect:
        configs.append(config)
        return Rejecting(session) if len(configs) == 1 else FakeConnect(session)

    client = NS(aio=NS(live=NS(connect=connect)))
    with caplog.at_level(logging.WARNING):
        _, opened, fallback = await open_live_session(client, settings, "pa")
    assert opened is session and fallback is True
    assert configs[0].realtime_input_config is not None and configs[1].realtime_input_config is None
    assert "live_config_fallback" in caplog.text


async def test_connect_does_not_mask_other_errors(settings) -> None:  # type: ignore[no-untyped-def]
    class Denied(FakeConnect):
        async def __aenter__(self) -> FakeSession:
            raise PermissionError("403 permission denied")

    client = NS(aio=NS(live=NS(connect=lambda model, config: Denied(FakeSession()))))
    with pytest.raises(PermissionError):
        await open_live_session(client, settings, "pa")


async def test_engine_reports_fallback(runtime) -> None:  # type: ignore[no-untyped-def]
    rt, ws = runtime
    calls: list[int] = []
    session = FakeSession()

    def connect(model: str, config: Any) -> FakeConnect:
        calls.append(1)
        return Rejecting(session) if len(calls) == 1 else FakeConnect(session)

    engine = GeminiLiveEngine(rt, NS(aio=NS(live=NS(connect=connect))))
    await engine.start()
    assert ws.of("engine")[0]["config_fallback"] is True
    assert ws.of("engine")[0]["endpoint"] == "vertexai"
    await engine.close()


async def test_server_events_forwarded(runtime) -> None:  # type: ignore[no-untyped-def]
    rt, ws = runtime
    engine = GeminiLiveEngine(rt, None)
    await engine.handle_message(
        NS(voice_activity=NS(voice_activity_type=types.VoiceActivityType.ACTIVITY_START))
    )
    content = NS(
        interrupted=True,
        interaction_status=types.InteractionStatus.IN_PROGRESS,
        interim_input_transcription=NS(text="FD hi"),
        input_transcription=None,
        output_transcription=None,
        model_turn=NS(
            parts=[
                NS(inline_data=NS(data=b"\x01")),
                NS(inline_data=None, text="thinking"),
                NS(inline_data=NS(data=b"\x02\x03")),
            ]
        ),
        turn_complete=False,
    )
    await engine.handle_message(NS(server_content=content))
    await engine.handle_message(
        NS(voice_activity=NS(voice_activity_type=types.VoiceActivityType.ACTIVITY_END))
    )
    await engine.handle_message(
        NS(server_content=NS(interaction_status=types.InteractionStatus.IDLE))
    )
    assert [e["state"] for e in ws.of("speech_state")] == ["SPEECH", "NON_SPEECH"]
    assert ws.of("interim_input_transcription")[0]["text"] == "FD hi"
    assert [e["status"] for e in ws.of("interaction_status")] == ["IN_PROGRESS", "IDLE"]
    await rt.drain_audio()
    assert ws.of("barge_in") and ws.audio == [b"\x01", b"\x02\x03"]


async def test_non_blocking_tool_responses(runtime) -> None:  # type: ignore[no-untyped-def]
    rt, _ = runtime
    session = FakeSession()
    engine = GeminiLiveEngine(rt, None)
    engine.session = session
    calls = [
        NS(id="a", name="calc_goal_sip", args={"target_amount_inr": 1_400_000, "years": 15}),
        NS(id="b", name="escalate_to_branch_head", args={"client_id": "C001", "reason": "PMS"}),
    ]
    await engine.handle_message(NS(server_content=None, tool_call=NS(function_calls=calls)))
    sip, esc = session.sent[-1][1]["function_responses"]
    assert sip.response["scheduling"] == "WHEN_IDLE"  # inside the response dict, per the docs
    assert esc.response["scheduling"] == "INTERRUPT"
    for r in (sip, esc):
        assert r.response["status"] == "ok" and r.response["retryable"] is False
        assert r.response["message"]


def test_scheduling_rules_and_blocking_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    assert (
        tool_scheduling("update_session_ui", {"suitability_flag": "Risk mismatch"}) == "INTERRUPT"
    )
    assert tool_scheduling("search_product_playbook", {}) == "WHEN_IDLE"
    off = make_settings(monkeypatch, LIVE_ENABLE_NON_BLOCKING_TOOLS="0")
    r = function_response(off, "x", "calc_goal_sip", {"status": "ok"})
    assert r.scheduling is None and r.response == {"status": "ok"}
    assert all("behavior" not in d for d in function_declarations(off))
    assert optional_flags(off)["non_blocking_tools"] is False


def test_mock_session_emits_live_events(settings) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(build_app(settings))
    events: list[dict[str, Any]] = []
    url = "/ws/live?client_id=C001&lang=pa&consent=granted"
    with client.websocket_connect(url, headers={"origin": "http://localhost:8080"}) as ws:
        for beat in (1, 2, 4):
            ws.send_json({"type": "sim_beat", "beat": beat})
        ws.send_json({"type": "end"})
        while True:
            ev = next_event(ws)
            events.append(ev)
            if ev["type"] == "session_end":
                break
    kinds = [e["type"] for e in events]
    for kind in ("speech_state", "interim_input_transcription", "interaction_status"):
        assert kind in kinds
    phases = [e["phase"] for e in events if e["type"] == "context_update"]
    assert phases == ["OBJECTION_COACHING", "POST_MEETING_READBACK"]
    assert kinds.index("interim_input_transcription") < kinds.index("transcript")


def test_prompt_card_phases() -> None:
    from backend.prompt_cards import macro_phase, phase_instruction

    assert {macro_phase(s) for s in "SPIN"} == {"DISCOVERY_SPIN"}
    assert macro_phase("OBJECTION") == "OBJECTION_COACHING"
    assert macro_phase("READBACK") == "POST_MEETING_READBACK"
    assert "[PHASE]" in phase_instruction("OBJECTION_COACHING", "pa")
