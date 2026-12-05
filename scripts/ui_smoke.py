"""Headless UI smoke check against a running server (mock mode is enough).

Not a pixel render: it checks the contract the browser depends on.

1. Every static asset the page and service worker load returns 200 with the right type.
2. Every element id the JS modules look up with $("…") exists in index.html.
3. A scripted demo over the WebSocket (beats 1-4 plus a barge-in) emits every event the
   UI renders: subtitles with English gloss, prompt card ids, barge-in flush_ms, usage,
   readiness ribbon and Moment Canvas cards.
4. The Moment Canvas contract: ribbon, canvas, rail, a Client View dialog with focus trap
   and pin lock, the Agent Loop drawer, the no-mic silent source and the 401 token dialog,
   with zero HTML string sinks anywhere in frontend/js.
5. Practitioner surfaces: Walk-In Brief (+ live /api/session/prewarm), Latency Waterfall,
   Acoustic Presence Ring, What-If sliders (+ live /api/wealth/what-if), Export Audit
   Packet button, and a Latin-script title_roman on every client-safe card.
6. Product surfaces (scripts/ui_product_checks.py): intensity toggle, agenda chips,
   Quick-Capture chips, Check-the-Math drawer, tax-slab what-if, Take-Home export,
   specialist badge and zero HTML sinks across the page, JS and service worker.
7. Adoption surfaces (scripts/ui_adoption_checks.py): walk-in dialog, script switcher,
   dip test and cost of waiting, copy recap, receipt pill, judge tour, Session X-Ray.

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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui_adoption_checks import adoption_contract
from ui_product_checks import product_contract

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
ID_REF = re.compile(r"""\$\(\s*["']([\w-]+)["']\s*\)""")
SW_SHELL = re.compile(r'"(/[^"]*)"')
UNSAFE_DOM = re.compile(r"\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write")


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


def _has(html: str, element_id: str, *attrs: str) -> bool:
    tag = re.search(rf'<[^>]*id="{element_id}"[^>]*>', html)
    return bool(tag) and all(a in tag.group(0) for a in attrs)


def canvas_contract(html: str) -> dict[str, bool]:
    """Static checks the Moment Canvas and Client View rely on."""
    js = {p.name: p.read_text() for p in (FRONTEND / "js").glob("*.js")}
    canvas, audio, demo = js["canvas.js"], js["audio.js"], js["demo-ui.js"]
    ribbon = ("rb-emergency", "rb-term", "rb-nominee", "rb-risk", "rb-tone")
    return {
        "ribbon_present": all(_has(html, r) for r in ribbon),
        "canvas_present": _has(html, "moment-canvas") and _has(html, "canvas-bars"),
        "rail_present": _has(html, "card-rail"),
        "client_view_dialog": _has(
            html, "client-view-overlay", 'role="dialog"', 'aria-modal="true"', "hidden"
        ),
        "client_view_pin_lock": "pinnedId" in canvas and "trapFocus" in canvas,
        "client_view_safe_only": "client_safe_view" in canvas
        and "distributor_view" not in canvas.split("function paintClient")[1].split("\n}")[0],
        "canvas_no_innerhtml": not any(UNSAFE_DOM.search(src) for src in js.values()),
        "agent_loop_drawer": _has(html, "agent-loop") and "Draft & Gate" in demo,
        "no_mic_silent_source": "createConstantSource" in audio and "gain.value = 0" in audio,
        "judge_banner": _has(html, "judge-banner", 'role="status"'),
        "token_dialog_401": _has(html, "token-dialog", 'role="dialog"', 'aria-modal="true"')
        and "status === 401" in demo
        and "sessionStorage" in demo
        and "window.prompt" not in demo,
        "hotkeys_skip_inputs": "input, select, textarea" in canvas,
    }


def practitioner_contract(html: str, http: httpx.Client) -> dict[str, bool]:
    """Milestone-3 surfaces: static markup plus the two read-only endpoints behind them."""
    js = {p.name: p.read_text() for p in (FRONTEND / "js").glob("*.js")}
    sliders = (("wi-sip", "1000", "25000", "500"), ("wi-step", "0", "20", "5"))
    sliders += (("wi-years", "3", "15", "1"),)
    brief = http.post("/api/session/prewarm", json={"client_id": "C001"})
    what_if = http.post(
        "/api/wealth/what-if",
        json={"goal_amount_today_inr": 800000, "years": 5, "monthly_sip_inr": 8000},
    )
    return {
        "walk_in_brief": _has(html, "walk-in-brief")
        and _has(html, "brief-list")
        and "consent-yes" in js["brief.js"]
        and brief.status_code == 200
        and len(brief.json().get("walk_in_brief", [])) == 3,
        "latency_waterfall": all(_has(html, f"wf-{k}") for k in ("rtt", "ttfa", "tool", "flush")),
        "presence_ring": _has(html, "presence-ring", 'role="img"')
        and all(s in js["presence.js"] for s in ("idle", "flowing", "whisper", "guardrail")),
        "what_if_sliders": all(
            _has(html, i, 'type="range"', f'min="{lo}"', f'max="{hi}"', f'step="{st}"')
            for i, lo, hi, st in sliders
        )
        and "DEBOUNCE_MS = 120" in js["whatif.js"]
        and what_if.status_code == 200,
        "export_audit_button": _has(html, "audit-btn") and "audit-packet" in js["readback.js"],
        "title_roman_rendered": _has(html, "cv-roman") and "title_roman" in js["canvas.js"],
        "tough_case_button": _has(html, "tough-btn", "disabled")
        and "simulate_tough" in js["app.js"]
        and '$("tough-btn").hidden = true' in js["canvas.js"]
        and "agenda_chips" in js["brief.js"]
        and http.post("/api/session/prewarm", json={"client_id": "C006"}).json().get("tough_case")
        is not None,
    }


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
        "readiness_ribbons": kinds.count("readiness_ribbon"),
        "title_roman_ascii": all(
            e["client_safe_view"].get("title_roman", "").isascii()
            and e["client_safe_view"].get("title_roman")
            for e in events
            if e["type"] == "canvas_card"
        ),
        "canvas_cards": sorted(
            (e["card_id"], e["client_view_eligible"]) for e in events if e["type"] == "canvas_card"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    with httpx.Client(base_url=base, timeout=10) as http:
        html = http.get("/").text
        asset_problems = static_assets(http)
        practitioner = practitioner_contract(html, http)
        product = product_contract(html, http)
        adoption = adoption_contract(html, http)
    missing_ids = dom_contract(html)
    canvas = canvas_contract(html)
    demo = asyncio.run(scripted_demo(base))
    cards = dict(demo["canvas_cards"])
    checks = {
        "static_assets_ok": not asset_problems,
        "dom_ids_ok": not missing_ids,
        "subtitles_have_gloss": demo["glossed_subtitles"] >= 4,
        "card_ids_visible": len(demo["prompt_card_ids"]) >= 3,
        "barge_in_flush_reported": bool(demo["barge_in_flush_ms"]),
        "whispers_rendered": demo["whispers"] >= 3,
        "escalation_rendered": demo["escalations"] == 1,
        "ribbon_rendered": demo["readiness_ribbons"] >= 1,
        "canvas_cards_rendered": {"goal_math_default", "empathy_fd"} <= set(cards),
        "private_cards_not_client_eligible": cards.get("product_branch_handoff") is False,
        "title_roman_on_cards": demo["title_roman_ascii"],
        **canvas,
        **practitioner,
        **product,
        **adoption,
    }
    report = {"checks": checks, "demo": demo, "problems": asset_problems + missing_ids}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
