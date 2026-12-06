"""Slides 10-18 of the prototype deck: Live engineering, Tab 2, IC engine, privacy, cost,
quality gates, onboarding value, roadmap and the closing page.

Same contract as scripts/deck_slides.py: each function takes the Deck and the context dict.
"""

from __future__ import annotations

from typing import Any

from scripts import deck_content as txt
from scripts.deck_layout import (
    AMBER,
    COPPER,
    CREAM,
    INK,
    INNER,
    LEFT,
    LINE,
    MUTED,
    NAVY,
    PAPER,
    RIGHT,
    TEAL,
    WHITE,
    Deck,
    W,
)


def _note(d: Deck, s, y: float, kicker: str, body: str, h: float = 0.95) -> None:
    """Navy call-out band across the content width."""
    d.box(s, LEFT, y, INNER, h, NAVY, None)
    d.box(s, LEFT, y, 0.08, h, AMBER, None)
    runs = [(kicker + "   ", {"bold": True, "color": AMBER}), (body, {})]
    d.text(s, LEFT + 0.35, y, INNER - 0.6, h, runs, 13, color=WHITE, anchor="m")


def live(d: Deck, _: dict[str, Any]) -> None:
    s = d.content(
        "Gemini Live engineering", "gemini-3.8-live with Despina, tuned for a shop counter"
    )
    for i, (value, label) in enumerate(txt.LIVE_STATS):
        d.stat(s, LEFT + i * 4.1, 1.95, 3.8, value, label, TEAL, 36, 13)
    w = (INNER - 2 * 0.3) / 3
    for i, (label, body) in enumerate(txt.LIVE_SPECS):
        x, y = LEFT + (i % 3) * (w + 0.3), 3.45 + (i // 3) * 1.65
        d.box(s, x, y, w, 1.4, PAPER, LINE)
        d.text(s, x + 0.22, y + 0.16, w - 0.4, 0.28, label.upper(), 10.5, True, COPPER)
        d.text(s, x + 0.22, y + 0.46, w - 0.4, 0.9, body, 13, color=INK)


def draft(d: Deck, _: dict[str, Any]) -> None:
    s = d.content(
        "Parallel Tab 2 · draft_pipeline.py", "The post-meeting draft went from 58 s to seconds"
    )
    d.box(s, LEFT, 2.0, 4.6, 3.45, CREAM, LINE)
    d.text(s, LEFT + 0.35, 2.2, 4.0, 0.3, "BEFORE", 10.5, True, MUTED)
    d.text(s, LEFT + 0.35, 2.45, 4.0, 0.7, txt.DRAFT_BEFORE[0], 34, True, MUTED)
    d.text(s, LEFT + 0.35, 3.2, 4.0, 0.3, txt.DRAFT_BEFORE[1], 12.5, color=MUTED)
    d.text(s, LEFT + 0.35, 3.75, 4.0, 0.3, "NOW", 10.5, True, TEAL)
    d.text(s, LEFT + 0.35, 4.0, 4.0, 0.7, txt.DRAFT_AFTER[0], 40, True, TEAL)
    d.text(s, LEFT + 0.35, 4.85, 4.0, 0.3, txt.DRAFT_AFTER[1], 12.5, color=INK)
    x = LEFT + 5.0
    for i, (title, body) in enumerate(txt.DRAFT_LANES):
        y = 2.0 + i * 1.17
        d.box(s, x, y, RIGHT - x, 0.98, PAPER, TEAL if i == 1 else LINE)
        d.badge(s, x + 0.22, y + 0.24, str(i + 1), TEAL if i == 1 else NAVY, 0.5, 13)
        d.text(s, x + 0.95, y + 0.14, RIGHT - x - 1.1, 0.35, title, 15, True, NAVY)
        d.text(s, x + 0.95, y + 0.5, RIGHT - x - 1.1, 0.4, body, 13, color=INK)
    d.text(s, LEFT, 5.7, INNER, 0.6, txt.DRAFT_NOTE, 13, color=INK)
    receipt = "Receipt NV-88113C69 · HMAC-verified · demo sample, consent granted"
    d.text(s, LEFT, 6.35, INNER, 0.3, receipt, 12, True, COPPER)


def ic_engine(d: Deck, _: dict[str, Any]) -> None:
    s = d.content("Deterministic IC engine", "Five tough households to rehearse before a real one")
    w = 7.9
    for i, (cid, who, traps) in enumerate(txt.TOUGH):
        y = 2.0 + i * 0.9
        d.box(s, LEFT, y, w, 0.76, PAPER, LINE)
        d.badge(s, LEFT + 0.18, y + 0.13, cid, NAVY if cid != "C006" else TEAL, 0.5, 9)
        d.text(s, LEFT + 0.85, y + 0.08, 2.5, 0.6, who, 13.5, True, NAVY, anchor="m")
        d.text(s, LEFT + 3.4, y + 0.08, w - 3.55, 0.6, traps, 12.5, color=INK, anchor="m")
    x = LEFT + w + 0.35
    d.card(s, x, 2.0, RIGHT - x, 4.36, "No maths in the model", "Rules in code",
           txt.IC_POINTS, TEAL, 14.5)  # fmt: skip


def privacy(d: Deck, _: dict[str, Any]) -> None:
    s = d.content("Privacy by design", "Client details never reach any AI service")
    w = (INNER - 0.35) / 2
    for i, (title, body) in enumerate(txt.PRIVACY):
        x, y = LEFT + (i % 2) * (w + 0.35), 2.0 + (i // 2) * 1.95
        accent = TEAL if "BigQuery" in title else AMBER
        d.box(s, x, y, w, 1.75, PAPER, LINE)
        d.box(s, x, y, 0.08, 1.75, accent, None)
        d.text(s, x + 0.3, y + 0.17, w - 0.5, 0.35, title, 16, True, NAVY)
        d.text(s, x + 0.3, y + 0.6, w - 0.5, 1.1, body, 14, color=INK)
    _note(d, s, 5.95, "Enterprise pilot roadmap",
          "Memory Bank and Model Armor are planned for the pilot, not part of today's runtime.",
          0.75)  # fmt: skip


def cost(d: Deck, _: dict[str, Any]) -> None:
    s = d.content("Cost and FinOps", "About eighty paise a session, with four hard caps")
    for i, (value, label) in enumerate(txt.COST_STATS):
        d.stat(s, LEFT, 2.0 + i * 1.45, 5.4, value, label, TEAL, 40, 13)
    x = LEFT + 6.0
    d.text(s, x, 2.0, RIGHT - x, 0.3, "HARD CAPS · backend/config.py", 10.5, True, COPPER)
    w = (RIGHT - x - 0.3) / 2
    for i, (value, label) in enumerate(txt.CAPS):
        cx, cy = x + (i % 2) * (w + 0.3), 2.4 + (i // 2) * 1.45
        d.box(s, cx, cy, w, 1.2, PAPER, LINE)
        d.text(s, cx + 0.25, cy + 0.15, w - 0.4, 0.55, value, 26, True, NAVY)
        d.text(s, cx + 0.25, cy + 0.75, w - 0.4, 0.35, label, 12.5, color=MUTED)
    _note(d, s, 5.55, "Watchdog", txt.COST_NOTE)


def gates(d: Deck, _: dict[str, Any]) -> None:
    s = d.content("Quality gates", "Every claim in this deck is backed by a passing gate")
    w = (INNER - 3 * 0.3) / 4
    for i, (value, label) in enumerate(txt.GATES):
        x = LEFT + i * (w + 0.3)
        d.box(s, x, 2.0, w, 1.9, PAPER, TEAL if i == 2 else LINE)
        d.text(s, x + 0.25, 2.2, w - 0.4, 0.7, value, 36, True, TEAL)
        d.text(s, x + 0.25, 3.0, w - 0.4, 0.8, label, 12.5, color=INK)
    how = (
        "Lint: ruff check and ruff format clean; Python modules ≤ 280 lines, complexity ≤ 10.",
        "Tests run offline with MOCK_LIVE=1 and a local store; coverage gate 85%, achieved 98%.",
        "Evals include prompt injection, SEBI scope, cross-client leakage and five live tough "
        "households on Cloud Run.",
        "Every rupee shown to a client comes from structured fields, never from model text.",
    )
    d.bullets(s, LEFT, 4.35, INNER, 2.4, how, 15, dot=TEAL, space=13)


def onboarding(d: Deck, _: dict[str, Any]) -> None:
    s = d.content(
        "Pilot value · MFD and wealth-desk onboarding", "A senior RM in every new hire's ear"
    )
    w = (INNER - 3 * 0.3) / 4
    for i, (title, body) in enumerate(txt.ONBOARD):
        x = LEFT + i * (w + 0.3)
        d.box(s, x, 2.0, w, 3.05, PAPER, LINE)
        d.badge(s, x + 0.25, 2.22, str(i + 1), TEAL if i % 2 else NAVY, 0.5, 13)
        d.text(s, x + 0.25, 2.9, w - 0.45, 0.4, title, 15.5, True, NAVY)
        d.text(s, x + 0.25, 3.35, w - 0.45, 1.65, body, 13, color=INK)
    _note(d, s, 5.4, "Pilot value", txt.ONBOARD_NOTE, 1.15)


def roadmap(d: Deck, _: dict[str, Any]) -> None:
    s = d.content("Roadmap", "From a live prototype to an enterprise pilot")
    w = (INNER - 2 * 0.4) / 3
    accents = (TEAL, AMBER, NAVY)
    for i, (title, items) in enumerate(txt.ROADMAP):
        x = LEFT + i * (w + 0.4)
        d.box(s, x, 2.0, w, 3.6, PAPER, LINE)
        d.box(s, x, 2.0, w, 0.62, accents[i], None)
        d.text(s, x + 0.25, 2.0, w - 0.4, 0.62, title, 15, True, WHITE, anchor="m")
        d.bullets(s, x + 0.25, 2.85, w - 0.45, 2.6, items, 13.5, dot=accents[i], space=9)
        if i < 2:
            d.arrow(s, x + w + 0.05, 3.8, 0.3)
    d.text(s, LEFT, 5.9, INNER, 0.6, txt.DISCLAIMER, 11, color=MUTED)


def closing(d: Deck, ctx: dict[str, Any]) -> None:
    s = d.blank("bg_close.jpg")
    team = f"{txt.TEAM}  ·  {txt.LEADER} (Solo Builder)  ·  {txt.PROBLEM}"
    d.text(s, 0.5, 6.62, W - 1.0, 0.35, team, 15, color=WHITE, align="c")
    links = ctx["links"]
    line = f"{links['live']}   ·   {links['video']}   ·   {links['repo']}"
    d.text(s, 0.5, 7.02, W - 1.0, 0.3, line, 11, color=LINE, align="c")


SLIDES = (live, draft, ic_engine, privacy, cost, gates, onboarding, roadmap, closing)
