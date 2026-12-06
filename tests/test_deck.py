"""Prototype deck: 10 pages, under 5 MB, text on every page, no leaks (dev-only libraries)."""

from __future__ import annotations

import hashlib
import json

import pytest

pytest.importorskip("reportlab")
pytest.importorskip("pypdf")

from scripts import build_deck, deck_content


def test_deck_builds_and_passes_qa(tmp_path):
    report = {
        "mode": "offline",
        "passed": 30,
        "total": 30,
        "scenarios": [{"id": 1, "passed": True}],
    }
    ev = tmp_path / "eval_report.json"
    ev.write_text(json.dumps(report))
    out = tmp_path / "deck.pdf"
    code = build_deck.main(["--eval-json", str(ev), "--out", str(out)])
    result = build_deck.qa(out)
    assert code == 0
    assert result["ok"], result["checks"]
    assert result["pages"] == 10
    assert result["rupee_glyphs"] > 0 and result["bytes"] < 5 * 1024 * 1024
    text = "\n".join(p.extract_text() for p in __import__("pypdf").PdfReader(str(out)).pages)
    assert "never leave" not in text and "never reach any AI service" in text


def test_missing_eval_report_and_stamps(tmp_path):
    args = build_deck.parse_args(["--eval-json", str(tmp_path / "none.json")])
    ctx = build_deck.context(args)
    assert ctx["eval"]["total"] == 0
    assert ctx["links"]["live"] == build_deck.DEFAULT_LIVE_URL
    assert ctx["links"]["video"] == "[PENDING_VIDEO_URL]"
    assert ctx["links"]["linkedin"] == "https://lnkd.in/p/g6sSNu2k"
    assert ctx["latency"] == build_deck.DEFAULT_LATENCY
    assert ctx["cost_stamp"] == build_deck.DEFAULT_COST


def test_leak_check_matches_hashed_phrases_only():
    fake = frozenset({hashlib.sha256(b"panj darya").hexdigest()[:16]})
    assert build_deck.leaks("Built at Panj  Darya, Ludhiana", fake) == ["panj darya"]
    assert build_deck.leaks("Panj Darya synthetic fund house") == []
    assert len(build_deck.BLOCKED) >= 20


def test_deck_words_are_on_message():
    words = json.dumps([vars(deck_content)[k] for k in dir(deck_content) if k.isupper()])
    assert "never leave" not in words and "never reach any AI service" in words
    assert all(x in words for x in ("11,75,462", "8,610", "5,000", "10%", "NV-XXXXXXXX"))
    assert "2,500" not in words and "Phase 2 White-Label" in words
    assert build_deck.leaks(words) == []
