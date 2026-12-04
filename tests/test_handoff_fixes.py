"""Pre-handoff fixes: transcription vocab, structured tool responses, sim audio, loop cap."""

from __future__ import annotations

import dataclasses
import importlib.util
import sys
from pathlib import Path
from typing import Any, ClassVar

import pytest

from backend.live_engine import DOMAIN_VOCABULARY, build_live_config, input_transcription_config
from backend.tools import run_tool, structured

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_custom_vocabulary_on_input_transcription(settings) -> None:  # type: ignore[no-untyped-def]
    cfg = build_live_config(settings, "pa")
    assert cfg.input_audio_transcription.custom_vocabulary == list(DOMAIN_VOCABULARY)
    assert {"SIP", "SEBI", "Gurpreet", "Nivesh Vaani"} <= set(DOMAIN_VOCABULARY)
    assert cfg.output_audio_transcription.custom_vocabulary is None
    assert cfg.enable_affective_dialog is None


def test_custom_vocabulary_can_be_switched_off(settings) -> None:  # type: ignore[no-untyped-def]
    off = dataclasses.replace(settings, live_custom_vocabulary=False)
    assert input_transcription_config(off).custom_vocabulary is None


def test_custom_vocabulary_skipped_on_older_sdk(settings, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    from google.genai import types

    class OldConfig:
        model_fields: ClassVar[dict[str, Any]] = {}

        def __init__(self, **kwargs: Any) -> None:
            assert not kwargs

    monkeypatch.setattr(types, "AudioTranscriptionConfig", OldConfig)
    assert isinstance(input_transcription_config(settings), OldConfig)


def test_structured_never_empty() -> None:
    assert structured({}, "ok", "") == {
        "status": "no_results",
        "retryable": False,
        "message": "no_results",
    }
    hit = structured({"citations": ["a"]}, "ok", "found a")
    assert (hit["status"], hit["message"], hit["retryable"]) == ("ok", "found a", False)
    assert structured({"citations": []}, "ok", "none")["status"] == "no_results"
    task = structured({"task_id": "ESC-1", "status": "open"}, "ok", "hand-off")
    assert task["record_status"] == "open" and task["status"] == "ok"
    err = structured({"error": "x"}, "error", "x")
    assert err["status"] == "error" and err["retryable"] is False


async def test_every_tool_response_is_structured(ctx) -> None:  # type: ignore[no-untyped-def]
    calls = [
        ("crm_get_client", {"client_id": "C001"}),
        ("calc_goal_sip", {"target_amount_inr": 1_400_000, "years": 15}),
        ("unknown_tool", {}),
        ("calc_goal_sip", {"bogus": 1}),
    ]
    for name, args in calls:
        result = await run_tool(ctx, name, args)
        assert result["status"] in {"ok", "no_results", "error"}
        assert result["retryable"] is False and result["message"]
    assert ctx.action_log[-1]["status"] == "error"


def test_sim_audio_voice_chain_and_gurmukhi_beats() -> None:
    sim = _load("generate_sim_audio")
    assert sim.DEFAULT_VOICE == "pa-IN-Chirp3-HD-Achird"
    assert sim.voice_chain(sim.DEFAULT_VOICE) == ["pa-IN-Chirp3-HD-Achird", "pa-IN-Wavenet-A", ""]
    assert sim.voice_chain("pa-IN-Wavenet-A") == ["pa-IN-Wavenet-A", ""]
    assert set(sim.TTS_BEATS) == set(sim.FILES)
    for text in sim.TTS_BEATS.values():
        assert any("਀" <= ch <= "੿" for ch in text)  # Gurmukhi block
    assert "FD" in sim.TTS_BEATS[2] and "PMS" in sim.TTS_BEATS[3] and "SIP" in sim.TTS_BEATS[4]
    bed = sim.traffic_bed(seconds=1.0)
    assert len(bed) == sim.RATE and max(abs(x) for x in bed) <= 0.46 and bed[0] == 0.0


def test_sim_audio_offline_never_calls_tts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sim = _load("generate_sim_audio")
    monkeypatch.setattr(sim, "synthesize", lambda *a: pytest.fail("TTS called offline"))
    monkeypatch.setattr(sim, "traffic_bed", lambda: [0.0] * 160)
    assert sim.main(["--offline", "--out", str(tmp_path)]) == 0
    assert (tmp_path / sim.TRAFFIC).exists() and (tmp_path / sim.FILES[1]).exists()


@pytest.mark.parametrize(
    ("argv", "expected_verifies", "expected_sleeps"),
    [
        ([], 1, 0),
        (["--loop-minutes", "30"], 4, 3),
        (["--loop-minutes", "30", "--max-loops", "1"], 2, 1),
    ],
)
def test_deploy_runs_once_by_default_and_caps_loops(
    monkeypatch: pytest.MonkeyPatch, argv: list[str], expected_verifies: int, expected_sleeps: int
) -> None:
    gcp = _load("gcp_up")
    seen: dict[str, Any] = {"verify": 0, "sleep": 0}

    def fake_deploy(project: str, location: str, live: str, text: str) -> str:
        seen.update(location=location, text=text)
        return "https://svc.example"

    def fake_verify(project: str, location: str, url: str) -> int:
        seen["verify"] += 1
        return 0

    monkeypatch.setattr(gcp, "deploy", fake_deploy)
    monkeypatch.setattr(gcp, "verify", fake_verify)
    monkeypatch.setattr(gcp.time, "sleep", lambda s: seen.__setitem__("sleep", seen["sleep"] + 1))
    monkeypatch.delenv("GCP_LOCATION", raising=False)
    monkeypatch.delenv("GEMINI_TEXT_MODEL", raising=False)
    assert gcp.main(["deploy", "--project", "p", *argv]) == 0
    assert (seen["verify"], seen["sleep"]) == (expected_verifies, expected_sleeps)
    assert seen["location"] == "us-central1" and seen["text"] == "gemini-3.8-flash"


def test_location_override(monkeypatch: pytest.MonkeyPatch) -> None:
    gcp = _load("gcp_up")
    assert gcp.run_region("asia-south1") == "asia-south1"
    assert gcp.run_region("us") == "us-central1"
    monkeypatch.setenv("GCP_LOCATION", "asia-south1")
    seen: dict[str, str] = {}
    monkeypatch.setattr(gcp, "setup", lambda project, location: seen.update(loc=location))
    assert gcp.main(["setup", "--project", "p"]) == 0
    assert seen["loc"] == "asia-south1"
    with pytest.raises(SystemExit):
        gcp.main(["setup", "--project", "p", "--location", "europe-west1"])


def test_live_env_forwarded_to_cloud_run(monkeypatch: pytest.MonkeyPatch) -> None:
    gcp = _load("gcp_up")
    for key in (*gcp.LIVE_ENV_DEFAULTS, "LIVE_LANGUAGE_CODE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "local-only-key")
    monkeypatch.setenv("USE_VERTEXAI", "false")
    env = gcp.live_env()
    assert env["USE_VERTEXAI"] == "true" and "GEMINI_API_KEY" not in env
    assert env["GEMINI_LIVE_LANGUAGE"] == "en-IN" and env["VAD_SILENCE_DURATION_MS"] == "800"
    assert "GEMINI_THINKING_LEVEL" not in env  # empty = omitted
    monkeypatch.setenv("GEMINI_LIVE_LANGUAGE", "")
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "MINIMAL")
    monkeypatch.setenv("LIVE_ENABLE_VAD_TUNING", "0")
    env = gcp.live_env()
    assert env["GEMINI_LIVE_LANGUAGE"] == "off" and env["GEMINI_THINKING_LEVEL"] == "MINIMAL"
    assert env["LIVE_ENABLE_VAD_TUNING"] == "0"
    monkeypatch.delenv("GEMINI_LIVE_LANGUAGE")
    monkeypatch.setenv("LIVE_LANGUAGE_CODE", "hi-IN")
    assert gcp.live_env()["GEMINI_LIVE_LANGUAGE"] == "hi-IN"
    captured: list[str] = []
    monkeypatch.setattr(gcp, "gcloud", lambda *a, **k: captured.extend(a) or "https://svc.example")
    gcp.deploy("p", "us-central1", "gemini-3.8-live", "gemini-3.8-flash")
    flag = next(a for a in captured if a.startswith("--set-env-vars="))
    assert "LIVE_ENABLE_NON_BLOCKING_TOOLS=1" in flag and "local-only-key" not in flag
