"""Beats 1-4 as Vertex Live really sends them: Gurmukhi, one chunk per utterance, `finished` unset.

The four lines are verbatim `input_transcription` texts recorded from `gemini-3.8-live` on
Vertex AI for `frontend/sim/beat{1..4}_*.wav` (Dec 6, 2026; identical across two runs each).
"""

from __future__ import annotations

from types import SimpleNamespace as NS
from typing import Any

import pytest

from backend.closure_engine import closure_for, detect_buying_signal, stated_amount
from backend.fastpath_cues import match_fastpath
from backend.live_engine import GeminiLiveEngine
from backend.native_numbers import spell_to_digits
from backend.observability import turn_id_var
from backend.prewarm_fastpath import PREWARM, prewarm_client

BEATS = {
    1: "ਸਤਿ ਸ਼੍ਰੀ ਅਕਾਲ ਜੀ, ਮੇਰੀ ਧੀ ਦੀ ਪੜ੍ਹਾਈ ਲਈ ਪੰਜ ਸਾਲ ਬਾਅਦ ਅੱਠ ਲੱਖ ਚਾਹੀਦੇ ਨੇ ਪਰ ਐਫਡੀ ਤੋਂ ਇਲਾਵਾ ਕੁਝ ਪਤਾ ਨਹੀਂ।",
    2: "ਦੇਖੋ ਜੀ, ਐਫਡੀ ਹੀ ਠੀਕ ਹੈ, ਮਾਰਕੀਟ ਦਾ ਕੋਈ ਭਰੋਸਾ ਨਹੀਂ।",
    3: "ਮੇਰੇ ਪੁਰਾਣੇ PMS ਵਿੱਚ 50 ਲੱਖ ਪਾਏ ਨੇ, ਮੈਨੂੰ ਵੀ PMS ਚਾਹੀਦਾ ਹੈ।",
    4: "ਠੀਕ ਹੈ ਜੀ, ਪਰ 8610 ਦੀ ਥਾਂ 5000 ਦੀ ਸਿਪ ਰੱਖੋ, ਹਰ ਸਾਲ 10% ਵਧਾਵਾਂਗੇ, ਹਰ مہینے 5 ਤਰੀਕ।",
}
# The TTS scripts (scripts/generate_sim_audio.py) with numbers as words, plus Hindi forms.
SPELLED = {
    3: "ਮੇਰੇ ਭਰਾ ਨੇ ਪੀ ਐਮ ਐਸ ਵਿੱਚ ਪੰਜਾਹ ਲੱਖ ਪਾਏ ਨੇ, ਮੈਨੂੰ ਵੀ ਪੀਐਮਐਸ ਚਾਹੀਦਾ ਹੈ।",
    4: "ਠੀਕ ਹੈ ਜੀ, ਪਰ ਅੱਠ ਹਜ਼ਾਰ ਛੇ ਸੌ ਦਸ ਦੀ ਥਾਂ ਪੰਜ ਹਜ਼ਾਰ ਦੀ SIP ਰੱਖੋ, ਹਰ ਸਾਲ ਦਸ ਫ਼ੀਸਦੀ ਵਧਾਵਾਂਗੇ",
}
HINDI = {
    3: "मेरे भाई ने पीएमएस में पचास लाख डाले हैं, मुझे भी पीएमएस चाहिए।",
    4: "ठीक है जी, पर आठ हज़ार छह सौ दस की जगह पाँच हज़ार की SIP रखो, हर साल दस प्रतिशत बढ़ाएंगे",
}
CASUAL = [
    "ਸਤਿ ਸ਼੍ਰੀ ਅਕਾਲ ਜੀ, ਘਰ ਸਭ ਠੀਕ ਨੇ",
    "ਪੰਜਾਬ ਵਿੱਚ ਅੱਜ ਮੌਸਮ ਵਧੀਆ ਹੈ",
    "ਬੱਚਿਆਂ ਦੀ ਪੜ੍ਹਾਈ ਵਧੀਆ ਚੱਲ ਰਹੀ ਹੈ",
    "ਮੈਨੂੰ ਸੋਚਣਾ ਪਊ, ਠੀਕ ਹੈ",
    "मार्केट गिर गया तो? ठीक है",
]


def test_number_words_to_digits() -> None:
    assert spell_to_digits("ਅੱਠ ਹਜ਼ਾਰ ਛੇ ਸੌ ਦਸ ਦੀ ਥਾਂ ਪੰਜ ਹਜ਼ਾਰ") == "8610 ਦੀ ਥਾਂ 5000"
    assert spell_to_digits("ਪੰਜਾਹ ਲੱਖ") == spell_to_digits("50 ਲੱਖ") == "5000000"
    assert spell_to_digits("ਪੰਜ ਸਾਲ ਬਾਅਦ ਅੱਠ ਲੱਖ") == "5 ਸਾਲ ਬਾਅਦ 800000"
    assert spell_to_digits("आठ हज़ार छह सौ दस") == "8610"
    assert spell_to_digits("ਪੰਜਾਬ, 8610 ਤੇ 5") == "ਪੰਜਾਬ, 8610 ਤੇ 5"  # words inside words untouched


def test_beat_cues_and_signals() -> None:
    assert [match_fastpath(BEATS[n]) for n in (1, 2, 3)] == ["goal", "fd", "pms"]
    assert match_fastpath(SPELLED[3]) == match_fastpath(HINDI[3]) == "pms"
    for line in (BEATS[4], SPELLED[4], HINDI[4]):
        assert detect_buying_signal(line) is not None and stated_amount(line) == 5000
    for line in (BEATS[1], BEATS[2], BEATS[3]):
        assert detect_buying_signal(line) is None  # "ਐਫਡੀ ਹੀ ਠੀਕ" / "ਨਹੀਂ" are not readiness
    assert stated_amount(BEATS[3]) is None  # ₹50 lakh is a ticket size, never a monthly SIP


@pytest.mark.parametrize("line", CASUAL)
def test_casual_lines_fire_no_card_cue(line: str) -> None:
    assert match_fastpath(line) is None


def _content(**kw: Any) -> Any:
    base = dict(interrupted=False, input_transcription=None, output_transcription=None)
    return NS(server_content=NS(**{**base, "model_turn": None, "turn_complete": False, **kw}))


async def test_live_engine_paints_cards_for_all_four_beats(runtime) -> None:  # type: ignore[no-untyped-def]
    rt, ws = runtime
    await prewarm_client("C001", rt.ctx.store, rt.ctx.knowledge)
    entry = PREWARM.get("C001")
    assert entry is not None
    rt.ctx.canvas.goal = entry.goal
    turn_id_var.set(str(rt.generation))  # as ws_handler does before engine.start()
    engine = GeminiLiveEngine(rt, client=None)
    for n in (1, 2, 3, 4):
        await engine.handle_message(NS(voice_activity=NS(voice_activity_type="ACTIVITY_START")))
        heard = NS(text=BEATS[n], finished=None)  # Vertex leaves `finished` unset
        await engine.handle_message(_content(input_transcription=heard))
        await engine.handle_message(_content(turn_complete=True))
    cards = {c["card_id"]: c for c in ws.of("canvas_card")}
    goal = {m["value_text"] for m in cards["goal_math_default"]["distributor_view"]["metrics"]}
    assert "₹8,610/mo" in goal  # Beat 1
    assert "empathy_fd" in cards  # Beat 2
    assert "product_pms" in cards  # Beat 3
    assert "closure_plan" in cards  # Beat 4
    plan = closure_for(rt.ctx.session_id)
    assert plan is not None and plan["starter_sip_inr"] == 5000 and plan["step_up_pct"] == 10
    finals = [t["text"] for t in ws.of("transcript") if t["speaker"] == "client" and t["final"]]
    assert finals == [BEATS[n] for n in (1, 2, 3, 4)]  # each utterance once, whole
    assert [t["text"] for t in rt.ctx.transcript if t["speaker"] == "client"] == finals
    assert engine._heard_text == ""
