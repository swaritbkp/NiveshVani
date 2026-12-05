"""Prototype deck: 10 pages, under 5 MB, text on every page, no leaks (dev-only libraries)."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("reportlab")
pytest.importorskip("pypdf")

from scripts import build_deck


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
    assert result["rupee_glyphs"] > 0


def test_missing_eval_report_and_stamps(tmp_path):
    args = build_deck.parse_args(["--eval-json", str(tmp_path / "none.json")])
    ctx = build_deck.context(args)
    assert ctx["eval"]["total"] == 0
    assert ctx["links"]["live"] == build_deck.DEFAULT_STAMP
    assert ctx["latency"] == "[Live Cloud Run Stamp Pending — Tonight]"


def test_leak_pattern_catches_bank_names():
    assert build_deck.LEAKS.search("Built at HDFC")
    assert build_deck.LEAKS.search("yes bank")
    assert not build_deck.LEAKS.search("Panj Darya synthetic fund house")
