"""Prototype deck: 18 slides, final links, verified facts, no placeholders or leaks (dev-only)."""

from __future__ import annotations

import hashlib
import json

import pytest

pytest.importorskip("pptx")
pytest.importorskip("pypdf")

from scripts import build_deck, deck_content

FACTS = (
    "373/373", "47/47", "40/40", "98%", "nivesh-vaani-00009-7g2", "113", "2.3–6.6", "58",
    "NV-88113C69", "₹0.80", "₹1,020", "₹4,000", "BigQuery intentionally dropped",
    "Memory Bank", "Model Armor", "C002–C006",
)  # fmt: skip


def _flat(pages: list[str]) -> str:
    return "\n".join(pages).replace(" ", " ")


def test_pptx_builds_with_18_slides_and_passes_qa(tmp_path):
    out = tmp_path / "deck.pptx"
    code = build_deck.main(["--pptx", str(out), "--pptx-only"])
    pages = build_deck.pptx_text(out)
    checks = build_deck.text_checks(pages)
    assert code == 0 and all(checks.values()), checks
    assert len(pages) == build_deck.PAGES == 18
    text = _flat(pages)
    assert all(fact in text for fact in FACTS), [f for f in FACTS if f not in text]
    assert "Pankaj" not in text and "Cloud TTS" not in text
    assert build_deck.DEFAULT_VIDEO_URL in text and build_deck.DEFAULT_LIVE_URL in text


def test_committed_pdf_passes_qa():
    pdf = build_deck.DEFAULT_OUT
    if not pdf.is_file():
        pytest.skip("deck PDF not built")
    result = build_deck.qa_pdf(pdf)
    assert result["ok"], result["checks"]
    assert result["pages"] == 18 and result["rupee_glyphs"] > 10 and result["kb"] < 5 * 1024


def test_final_links_and_qa_guards():
    ctx = build_deck.context(build_deck.parse_args([]))
    assert ctx["links"]["live"] == "https://nivesh-vaani-plf2vjqcfa-uc.a.run.app"
    assert ctx["links"]["video"] == "https://www.youtube.com/watch?v=Zg141Ye9JWU"
    assert ctx["links"]["linkedin"] == "https://lnkd.in/p/g6sSNu2k"
    assert ctx["links"]["repo"] == "https://github.com/swaritbkp/NiveshVani"
    assert not build_deck.PLACEHOLDER.search(json.dumps(ctx))
    bad = build_deck.text_checks(["[PENDING_VIDEO_URL] Pankaj"] * 18)
    assert not bad["no_placeholders"] and not bad["solo_builder_only"]
    fake = frozenset({hashlib.sha256(b"panj darya").hexdigest()[:16]})
    assert build_deck.leaks("Built at Panj  Darya, Ludhiana", fake) == ["panj darya"]
    assert build_deck.leaks("Panj Darya synthetic fund house") == []
    assert len(build_deck.BLOCKED) >= 20


def test_deck_words_are_on_message():
    words = json.dumps([vars(deck_content)[k] for k in dir(deck_content) if k.isupper()])
    assert "Cloud TTS" not in words and "Pankaj" not in words
    assert all(x in words for x in ("11,75,462", "8,610", "5,000", "10%", "Despina"))
    assert "Enterprise pilot roadmap" in words and "Phase 2 white-label" in words
    assert build_deck.leaks(words) == []
