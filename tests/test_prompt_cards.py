"""SPIN prompt cards, whisper discipline and quick-tap cards."""

from __future__ import annotations

import pytest

from backend import prompt_cards as pc


def test_system_instruction_is_lean_and_localised() -> None:
    text = pc.system_instruction("pa")
    assert "12" in text
    assert len(text) < 4000
    assert pc.system_instruction("fr") == text  # unknown language falls back to Punjabi


def test_stage_cards_and_next_stage() -> None:
    for stage in pc.STAGES:
        card = pc.stage_card(stage, "pa", context="Gurpreet, education goal")
        assert card.startswith("[COACH CARD ") and "Context:" in card
    with pytest.raises(ValueError, match="stage"):
        pc.stage_card("X", "pa")
    assert pc.next_stage("S") == "P"
    assert pc.next_stage("READBACK") == "READBACK"
    assert pc.next_stage("OBJECTION") == "I"


def test_enforce_whisper_caps_words() -> None:
    long = " ".join(f"w{i}" for i in range(30))
    out = pc.enforce_whisper(f"[stage] {long}")
    assert len(out.split()) <= pc.WHISPER_MAX_WORDS
    assert out.endswith("…")
    assert pc.enforce_whisper("  ") == ""


def test_should_whisper_triggers() -> None:
    assert pc.should_whisper("objection_heard")
    assert not pc.should_whisper("no_trigger")


def test_quick_tap_cards() -> None:
    for card in pc.QUICK_TAP_CARDS:
        assert 0 < len(pc.quick_tap(card, "pa").split()) <= pc.WHISPER_MAX_WORDS
    assert pc.quick_tap("OBJECTION_FD", "hi") == pc.quick_tap("OBJECTION_FD", "hi-en")
    with pytest.raises(KeyError):
        pc.quick_tap("NOPE", "pa")
