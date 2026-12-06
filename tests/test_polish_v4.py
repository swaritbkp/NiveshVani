"""Final polish pass: Tab 2 draft budget, rail banner, TTFA anchor, C006 tags, FD tax slab."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend import draft_pipeline as dp
from backend import post_meeting as pm
from backend.fairness_views import fd_real_line
from backend.observability import METRICS
from backend.tools import clip_words, update_session_ui
from backend.wealth_math import calc_post_tax_real_return

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "frontend" / "js"
BODY = {"client_id": "C001", "sip_amount_inr": 5000, "goal": "Education"}
NODE = shutil.which("node")


def _node(module: str, expr: str) -> Any:
    """Evaluate `expr` against an ES module (`m`) under node and return its JSON result."""
    uri = (JS / module).as_uri()
    code = f'import("{uri}").then((m) => console.log(JSON.stringify({expr})));'
    out = subprocess.run(
        [NODE or "node", "--input-type=module", "-e", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=True,
    )
    return json.loads(out.stdout)


# ---------- P0: Tab 2 draft budget ----------
async def test_bounded_times_out_and_counts() -> None:
    before = METRICS.counter_value("draft_stage_timeouts_total", stage="probe")
    started = time.perf_counter()
    assert await dp.bounded(asyncio.sleep(5, result=["late"]), 0.05, "probe") is None
    assert time.perf_counter() - started < 1.0
    assert METRICS.counter_value("draft_stage_timeouts_total", stage="probe") == before + 1
    assert await dp.bounded(asyncio.sleep(0, result=["ok"]), 1.0, "probe") == ["ok"]


def test_slow_model_calls_fall_back_within_budget(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def slow(*_: Any, **__: Any) -> Any:
        await asyncio.sleep(30)

    monkeypatch.setattr(dp, "llm_highlights", slow)
    monkeypatch.setattr(dp, "adk_critic", slow)
    monkeypatch.setattr(dp, "HIGHLIGHTS_TIMEOUT_S", 0.2)
    monkeypatch.setattr(dp, "ADK_TIMEOUT_S", 0.3)
    started = time.perf_counter()
    draft = client.post("/api/post-meeting", json=BODY).json()
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0  # parallel: max(0.2, 0.3) s, not their sum and never 30 s
    assert draft["generator"] == "deterministic_template"
    assert draft["specialist_audit"]["engine"] == "deterministic"
    assert draft["draft_id"] in pm.DRAFTS  # still approvable
    assert METRICS.counter_value("draft_stage_timeouts_total", stage="adk_critic") >= 1


def test_model_results_are_merged(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def highlights(*_: Any, **__: Any) -> list[str]:
        return ["Client wants the education fund to stay safe"]

    async def critic(*_: Any, **__: Any) -> tuple[list[str], str]:
        return [], "google_adk"

    monkeypatch.setattr(dp, "llm_highlights", highlights)
    monkeypatch.setattr(dp, "adk_critic", critic)
    draft = client.post("/api/post-meeting", json=BODY).json()
    assert draft["generator"] == "gemini"
    assert "Meeting highlights: Client wants the education fund to stay safe" in draft["summary_en"]
    assert draft["specialist_audit"]["engine"] == "google_adk"
    assert draft["fields"]["sip_amount_inr"] == 5000


def test_use_highlights_swaps_only_that_line() -> None:
    draft = {"summary_en": "A\nMeeting highlights: old | lines\nDisclosure: x", "generator": "t"}
    pm.use_highlights(draft, ["one", "two \\1 $x"])
    assert draft["summary_en"] == "A\nMeeting highlights: one | two \\1 $x\nDisclosure: x"
    assert draft["generator"] == "gemini"


def test_frontend_draft_timeout_and_agreed_sip() -> None:
    readback = (JS / "readback.js").read_text(encoding="utf-8")
    assert "DRAFT_TIMEOUT_MS = 15000" in readback and "AbortController" in readback
    assert "to retry" in readback and '$("draft-btn").disabled = false' in readback
    app = (JS / "app.js").read_text(encoding="utf-8")
    assert "function adoptAgreedSip" in app and '"closure_plan"' in app
    assert "adoptAgreedSip(ev)" in app and "meeting.sipAmount = DEFAULT_SIP" in app


# ---------- P1: rail banner and TTFA ----------
def test_clip_words_never_cuts_mid_word() -> None:
    text = "FD safety is vital; compared with education inflation it shrinks"
    clipped = clip_words(text, 40)
    assert clipped == "FD safety is vital; compared with…"
    assert len(clipped) <= 40 and "educat" not in clipped
    assert clip_words("Card S", 40) == "Card S"


async def test_free_text_card_is_not_shown_twice(ctx) -> None:  # type: ignore[no-untyped-def]
    text = "FD safety is vital; compared with education inflation"
    await update_session_ui(ctx, "OBJECTION", active_prompt_card=text, cite_doc_id="WM-TRUTH-01")
    assert ctx.ui_state["active_prompt_card"] == "FD safety is vital; compared with…"
    assert "prompt_card_id" not in ctx.ui_state  # no duplicate of the free text
    await update_session_ui(ctx, "N", active_prompt_card="N")
    assert "cite_doc_id" not in ctx.ui_state  # the last card's citation does not linger


def test_rail_shows_one_whisper_and_latest_client_line() -> None:
    app = (JS / "app.js").read_text(encoding="utf-8")
    assert 'if (speaker === "client") subtitle(' in app
    assert "x !== card" in app  # pill never repeats the card text as its ID
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    for dom_id in ("whisper-text", "whisper-meta", "prompt-pill", "sub-who", "sub-text", "wf-ttfa"):
        assert f'id="{dom_id}"' in html


def test_ttfa_anchors_on_latest_client_speech(runtime) -> None:  # type: ignore[no-untyped-def]
    from backend.live_engine import GeminiLiveEngine

    engine = GeminiLiveEngine(runtime[0], client=None)
    engine._turn_started_ns = time.perf_counter_ns() - 20_000_000_000  # first mic chunk, 20 s ago
    engine._heard_at_ns = time.perf_counter_ns()  # client's last words just now
    ttfa = engine._ttft()
    assert ttfa is not None and 0 <= ttfa < 1000
    assert engine._ttft() is None  # once per turn
    engine._first_output_seen, engine._heard_at_ns = False, None
    assert (engine._ttft() or 0) >= 20_000  # honest fallback, never capped


# ---------- P1: C006 tags and FD tax slab ----------
@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_c006_rule_tags_are_readable() -> None:
    ids = [
        "sme-ringfence",
        "sme_stp",
        "mwp-awareness",
        "thematic-satellite",
        "cap-nfo-nav",
        "myth-equity-horizon",
        "mismatch-100pct-equity",
        "nominee_missing",
    ]
    labels = _node("rule-tags.js", f"{json.dumps(ids)}.map(m.ruleLabel)")
    assert labels == [
        "Ring-fence SME Cash",
        "₹12L Staggered STP",
        "MWP Act Cover",
        "Cap Thematic ≤10%",
        "NFO ≠ Cheap",
        "Horizon Guard",
        "Balanced Allocation",
        "Nominee Missing",
    ]
    expr = '[m.ruleTokens("sme_ringfence · sme_stp"), m.ruleTokens("A note")]'
    tokens = _node("rule-tags.js", expr)
    assert tokens == [["sme_ringfence", "sme_stp"], None]


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_fd_slab_math_matches_wealth_math() -> None:
    got = _node("fd-slab.js", "m.SLABS.map((s) => [m.fdReal(s), m.fdTrace({}, s).formula])")
    expected = {0: -0.93, 10: -1.57, 20: -2.22, 30: -2.87}
    for slab, (calc, formula) in zip((0, 10, 20, 30), got, strict=True):
        assert calc["real"] == calc_post_tax_real_return(7.0, slab, 8.0) == expected[slab]
        line, post, _ = fd_real_line(slab, 8.0)
        assert calc["post"] == post and formula == line


def test_client_view_slab_selector_has_no_coaching_words() -> None:
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    start = html.index('id="client-view-overlay"')
    overlay = html[start:]  # the overlay runs to the end of the page body
    assert 'id="cv-fd-slab"' in overlay
    for slab in (0, 10, 20, 30):
        assert f'data-slab="{slab}"' in overlay
    assert not re.search(r"\b(SPIN|escalat\w*|whisper\w*)\b", overlay, re.I)
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert '"nivesh-vaani-v15"' in sw and "/js/fd-slab.js" in sw and "/js/rule-tags.js" in sw
