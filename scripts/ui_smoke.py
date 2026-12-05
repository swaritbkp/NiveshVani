"""Headless UI smoke check against a running server (mock mode is enough).

Not a pixel render: it checks the contract the browser depends on.

1. Every static asset the page and service worker load returns 200 with the right type.
2. Every element id the JS modules look up with $("…") exists in index.html.
3. A scripted demo over the WebSocket (beats 1-4 plus a barge-in) emits every event the
   UI renders: subtitles with English gloss, prompt card ids, barge-in flush_ms, usage.

Usage:
    MOCK_LIVE=true uvicorn backend.main:app --port 8000 &
    python scripts/ui_smoke.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any

import httpx
import websockets

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
ID_REF = re.compile(r"""\$\(\s*["']([\w-]+)["']\s*\)""")
SW_SHELL = re.compile(r'"(/[^"]*)"')


def static_assets(http: httpx.Client) -> list[str]:
    """Fetch every shell asset; return problems."""
    sw = (FRONTEND / "sw.js").read_text()
    shell = SW_SHELL.findall(sw.split("const BYPASS")[0])
    problems = []
    for path in [*shell, "/sw.js", "/sim/beat1_goal_punjabi.wav"]:
        resp = http.get(path)
        if resp.status_code != 200:
            problems.append(f"{path} → HTTP {resp.status_code}")
    js = http.get("/js/app.js").headers.get("content-type", "")
    if "javascript" not in js:
        problems.append(f"/js/app.js served as {js!r}")
    return problems


def dom_contract(html: str) -> list[str]:
    """Every $("id") used by a module must exist in the served index.html."""
    ids = set(re.findall(r'id="([\w-]+)"', html))
    missing = []
    for module in sorted((FRONTEND / "js").glob("*.js")):
        for ref in sorted(set(ID_REF.findall(module.read_text()))):
            if ref not in ids:
                missing.append(f"{module.name}: #{ref}")
    return missing


async def scripted_demo(base: str) -> dict[str, Any]:
    """Drive beats 1-4 through the real WebSocket and collect what the UI would render."""
    url = base.replace("http", "ws", 1) + "/ws/live?client_id=C001&lang=pa&consent=granted"
    events: list[dict[str, Any]] = []
    audio_frames = 0
    async with websockets.connect(url, origin=base) as ws:
        for beat in (1, 2, 3, 4):
            await ws.send(json.dumps({"type": "sim_beat", "beat": beat}))
            await asyncio.sleep(0.6)
        await ws.send(json.dumps({"type": "end"}))
        while True:
            raw = await asyncio.wait_for(ws.recv(), 10)
            if isinstance(raw, bytes):
                audio_frames += 1
                continue
            event = json.loads(raw)
            events.append(event)
            if event["type"] == "session_end":
                break
    kinds = [e["type"] for e in events]
    barge = [e for e in events if e["type"] == "barge_in"]
    return {
        "events": len(events),
        "audio_frames": audio_frames,
        "glossed_subtitles": sum(1 for e in events if e.get("gloss")),
        "prompt_card_ids": sorted({e["prompt_card_id"] for e in events if e.get("prompt_card_id")}),
        "barge_in_flush_ms": [b.get("flush_ms") for b in barge],
        "whispers": kinds.count("whisper"),
        "escalations": kinds.count("escalation"),
        "usage_events": kinds.count("usage"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    with httpx.Client(base_url=base, timeout=10) as http:
        html = http.get("/").text
        asset_problems = static_assets(http)
    missing_ids = dom_contract(html)
    demo = asyncio.run(scripted_demo(base))
    checks = {
        "static_assets_ok": not asset_problems,
        "dom_ids_ok": not missing_ids,
        "subtitles_have_gloss": demo["glossed_subtitles"] >= 4,
        "card_ids_visible": len(demo["prompt_card_ids"]) >= 3,
        "barge_in_flush_reported": bool(demo["barge_in_flush_ms"]),
        "whispers_rendered": demo["whispers"] >= 3,
        "escalation_rendered": demo["escalations"] == 1,
    }
    report = {"checks": checks, "demo": demo, "problems": asset_problems + missing_ids}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
