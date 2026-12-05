"""Live smoke test against real Google Cloud (run once GCP is connected).

Checks, in order, and prints one JSON report:
  1. Gemini Live: connect with the app's exact config (same connect-time fallback),
     send a Punjabi client line (or beat1 WAV with --audio), measure time to first
     output, list tool calls, transcriptions, server events and token usage. Reports
     the endpoint (vertexai / gemini-api), model, location, which optional Live flags
     were requested and whether the minimal-config fallback was needed.
  2. Gemini text model used for post-meeting highlights.
  3. Vertex AI Search serving config (if VERTEX_SEARCH_SERVING_CONFIG is set),
     via the same KnowledgeService the app uses (shows fallback reason if any).

Usage:
    MOCK_LIVE=0 GOOGLE_CLOUD_PROJECT=my-proj python scripts/smoke_test_live.py [--audio]
    MOCK_LIVE=0 USE_VERTEXAI=false GEMINI_API_KEY=... GEMINI_LIVE_MODEL=gemini-3.8-live \
        python scripts/smoke_test_live.py        # Gemini Developer API latency benchmark
    python scripts/smoke_test_live.py --compare-regions asia-south1,us-central1
        # one short Live turn per region (max 3), prints a markdown table; .env untouched
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import sys
import time
import wave
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MOCK_LIVE", "0")

from google.genai import types  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.knowledge import KnowledgeService, vertex_remote  # noqa: E402
from backend.live_config import (  # noqa: E402
    make_client,
    make_text_client,
    open_live_session,
    optional_flags,
)
from backend.live_engine import PCM_MIME  # noqa: E402
from backend.mock_live import BEATS  # noqa: E402
from backend.prompt_cards import phase_instruction  # noqa: E402

BEAT1_WAV = ROOT / "frontend" / "sim" / "beat1_goal_punjabi.wav"


class LiveProbe:
    """One real Live turn with the app's exact config; collects what the server sends."""

    def __init__(self, session: Any) -> None:
        self.session = session
        self.start = time.perf_counter()
        self.out_text: list[str] = []
        self.in_text: list[str] = []
        self.tools: list[str] = []
        self.events: dict[str, int] = {}
        self.usage: dict[str, Any] = {}
        self.first_output_ms: float | None = None
        self.audio_bytes = 0

    def _count(self, key: str) -> None:
        self.events[key] = self.events.get(key, 0) + 1

    def _first_output(self) -> None:
        if self.first_output_ms is None:
            self.first_output_ms = round((time.perf_counter() - self.start) * 1000, 1)

    async def send_turn(self, use_audio: bool) -> None:
        self.start = time.perf_counter()
        if not (use_audio and BEAT1_WAV.exists()):
            turn = types.Content(role="user", parts=[types.Part(text=BEATS[1])])
            await self.session.send_client_content(turns=[turn], turn_complete=True)
            return
        with wave.open(str(BEAT1_WAV)) as w:
            pcm = w.readframes(w.getnframes())
        for i in range(0, len(pcm), 3200):  # 100 ms chunks, real-time pacing
            await self.session.send_realtime_input(
                audio=types.Blob(data=pcm[i : i + 3200], mime_type=PCM_MIME)
            )
            await asyncio.sleep(0.1)
        await self.session.send_realtime_input(audio_stream_end=True)

    async def read(self) -> None:
        """Consume server turns until a turn completes with model output."""
        while not (self.out_text or self.audio_bytes):
            async for msg in self.session.receive():
                for key in ("voice_activity", "tool_call", "go_away"):
                    if getattr(msg, key, None) is not None:
                        self._count(key)
                if msg.tool_call:
                    await self._answer_tools(msg.tool_call.function_calls or [])
                if msg.usage_metadata:
                    self.usage = {
                        "prompt_tokens": msg.usage_metadata.prompt_token_count,
                        "response_tokens": msg.usage_metadata.response_token_count,
                    }
                if msg.server_content and self._content(msg.server_content):
                    break

    async def _answer_tools(self, calls: list[Any]) -> None:
        self.tools.extend(c.name for c in calls)
        body = {"status": "ok", "retryable": False, "message": "smoke", "scheduling": "WHEN_IDLE"}
        await self.session.send_tool_response(
            function_responses=[
                types.FunctionResponse(id=c.id, name=c.name, response=body) for c in calls
            ]
        )

    def _content(self, sc: Any) -> bool:
        for key in ("interim_input_transcription", "interaction_status", "interrupted"):
            if getattr(sc, key, None):
                self._count(key)
        if sc.input_transcription and sc.input_transcription.text:
            self.in_text.append(sc.input_transcription.text)
        if sc.output_transcription and sc.output_transcription.text:
            self._first_output()
            self.out_text.append(sc.output_transcription.text)
        for part in (sc.model_turn.parts if sc.model_turn else None) or []:
            if part.inline_data and part.inline_data.data:
                self.audio_bytes += len(part.inline_data.data)
                self._first_output()
        return bool(sc.turn_complete)

    async def context_update(self) -> str:
        """Try the (undocumented) mid-session system-instruction update the app uses."""
        updater = getattr(self.session, "send_context_update", None)
        if not callable(updater):
            return "not_in_sdk"
        try:
            await updater(system_instruction=phase_instruction("OBJECTION_COACHING", "pa"))
        except Exception as exc:
            return f"rejected: {type(exc).__name__}: {str(exc)[:120]}"
        return "accepted"

    def report(self) -> dict[str, Any]:
        return {
            "first_output_ms": self.first_output_ms,
            "output_transcript": "".join(self.out_text)[:400],
            "input_transcript": "".join(self.in_text)[:400],
            "tool_calls": self.tools,
            "audio_bytes": self.audio_bytes,
            "server_events": self.events,
            "usage": self.usage,
        }


async def live_check(settings: Any, use_audio: bool, timeout_s: float) -> dict[str, Any]:
    client = make_client(settings)
    report: dict[str, Any] = {
        "endpoint": settings.live_endpoint,
        "model": settings.live_model,
        "voice": settings.live_voice,
        "requested_flags": optional_flags(settings),
    }
    cm, session, fallback = await open_live_session(client, settings, "pa")
    report.update(connected=True, config_fallback=fallback)
    requested = report["requested_flags"]
    report["flags_active"] = {} if fallback else {k: v for k, v in requested.items() if v}
    probe = LiveProbe(session)
    try:
        await probe.send_turn(use_audio)
        try:
            await asyncio.wait_for(probe.read(), timeout=timeout_s)
            report["turn_complete"] = True
        except TimeoutError:
            report["turn_complete"] = False
        if settings.live_enable_context_updates:
            report["context_update"] = await probe.context_update()
    finally:
        with contextlib.suppress(Exception):
            await cm.__aexit__(None, None, None)
    return {**report, **probe.report()}


async def text_check(settings: Any) -> dict[str, Any]:
    client = make_text_client(settings)
    start = time.perf_counter()
    resp = await client.aio.models.generate_content(
        model=settings.text_model, contents="Reply with the single word: ready"
    )
    return {
        "model": settings.text_model,
        "location": settings.text_location if settings.use_vertexai else None,
        "latency_ms": round((time.perf_counter() - start) * 1000),
        "reply": (resp.text or "")[:40],
    }


async def search_check(settings: Any) -> dict[str, Any]:
    service = KnowledgeService(settings, vertex_remote(settings))
    result = await service.search("FD hi theek hai, market da bharosa nahi", "playbook")
    return {
        k: result.get(k) for k in ("source_engine", "latency_ms", "fallback_reason", "citations")
    }


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Live GCP smoke test")
    parser.add_argument("--audio", action="store_true", help="stream beat1 WAV instead of text")
    parser.add_argument("--timeout", type=float, default=25.0)
    parser.add_argument("--compare-regions", default="", help="e.g. asia-south1,us-central1")
    args = parser.parse_args(argv)
    settings = get_settings()
    problems = [p for p in settings.validate() if "WEBHOOK_SECRET" not in p]
    if settings.mock_live or problems:
        print("Set MOCK_LIVE=0 and " + ("; ".join(problems) or "credentials"), file=sys.stderr)
        return 2
    if args.compare_regions:
        from scripts.region_probe import compare_regions

        text, code = await compare_regions(settings, args.compare_regions, args.timeout)
        print(text)
        return code
    report: dict[str, Any] = {
        "endpoint": settings.live_endpoint,
        "project": settings.gcp_project if settings.use_vertexai else None,
        "location": settings.gcp_location if settings.use_vertexai else None,
    }
    for name, check in (
        ("live", lambda: live_check(settings, args.audio, args.timeout)),
        ("text", lambda: text_check(settings)),
        ("search", lambda: search_check(settings)),
    ):
        try:
            report[name] = await check()
        except Exception as exc:  # report every failure, keep going
            report[name] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    ok = "error" not in report["live"] and report["live"].get("first_output_ms") is not None
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
