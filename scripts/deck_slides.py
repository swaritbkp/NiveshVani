"""Slides 1-9 of the prototype deck: cover, links, problem, idea, flow, screens, architecture.

Each function takes the Deck and the context dict (links {live, repo, video, linkedin, guide}).
Words live in scripts/deck_content.py; this module only places them.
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
)

LABEL = {"size": 16, "color": INK}
VALUE = {"size": 16, "bold": True, "color": NAVY}


def cover(d: Deck, ctx: dict[str, Any]) -> None:
    s = d.blank("bg_title.jpg")
    rows = (
        ("Team Name :  ", txt.TEAM),
        ("Team Leader Name :  ", f"{txt.LEADER}  (Solo Builder)"),
        ("Problem Statement :  ", txt.PROBLEM),
    )
    for i, (label, value) in enumerate(rows):
        d.text(s, LEFT, 4.35 + i * 0.62, 7.0, 0.4, [(label, LABEL), (value, VALUE)])
    d.text(s, LEFT, 6.3, 7.0, 0.3, f"Live prototype: {ctx['links']['live']}", 12, color=MUTED)
    d.box(s, 7.8, 4.25, RIGHT - 7.8, 2.75, CREAM, LINE)
    d.box(s, 7.8, 4.25, 0.08, 2.75, AMBER, None)
    d.text(s, 8.15, 4.55, 4.4, 0.6, "Nivesh Vaani", 30, True, NAVY)
    d.text(s, 8.15, 5.3, 4.4, 1.2, txt.PITCH, 13, color=INK)
    d.text(s, 8.15, 6.5, 4.4, 0.3, "LIVE ON CLOUD RUN · GEMINI LIVE API", 10.5, True, COPPER)


def links(d: Deck, ctx: dict[str, Any]) -> None:
    s = d.content("Prototype submission", "Live, verified and ready to try in one click")
    for i, (label, key) in enumerate(txt.LINK_ROWS):
        y = 2.05 + i * 0.7
        d.text(s, LEFT, y, 6.9, 0.25, label.upper(), 10.5, True, COPPER)
        d.text(s, LEFT, y + 0.25, 6.9, 0.35, ctx["links"][key], 14.5, color=NAVY)
    note = f"Cloud Run revision {txt.REVISION} · us-central1 · 0 warnings"
    d.text(s, LEFT, 5.65, 6.9, 0.3, note, 12, color=MUTED)
    for i, (value, label) in enumerate(txt.GATES):
        x, y = 7.85 + (i % 2) * 2.59, 2.05 + (i // 2) * 2.2
        d.box(s, x, y, 2.29, 1.95, PAPER, LINE)
        d.text(s, x + 0.22, y + 0.25, 1.9, 0.6, value, 30, True, TEAL)
        d.text(s, x + 0.22, y + 0.95, 1.9, 0.9, label, 12, color=INK)


def problem(d: Deck, _: dict[str, Any]) -> None:
    s = d.content(
        "Brief about the problem",
        "B30 distributors sell in Punjabi, but they learned to sell in English",
    )
    d.bullets(s, LEFT, 2.1, 6.6, 2.8, txt.PROBLEM_POINTS[:3], 16, space=16)
    d.box(s, 7.75, 2.0, RIGHT - 7.75, 2.75, NAVY, None)
    d.text(s, 8.1, 2.3, 4.3, 0.3, "THE DESIGN CONSTRAINT", 11, True, AMBER)
    d.text(s, 8.1, 2.7, 4.3, 2.1, txt.PROBLEM_POINTS[3], 19, color=WHITE)
    for i, (value, label) in enumerate(txt.PROBLEM_STATS):
        d.stat(s, LEFT + i * 4.1, 5.25, 3.7, value, label, size=28)
    src = (
        "Users: independent distributors and sub-brokers in Punjab and North Haryana. "
        "Sources: Cafemutual on AMFI ARN data, June 2026; 5paisa on AMFI data, FY26."
    )
    d.text(s, LEFT, 6.5, INNER, 0.3, src, 10, color=MUTED)


def idea(d: Deck, _: dict[str, Any]) -> None:
    s = d.content(
        "Brief about the idea",
        "One moment, two channels: the ear coaches, the screen shows",
    )
    w = (INNER - 0.4) / 2
    d.card(s, LEFT, 2.0, w, 2.75, "During the meeting · ear", "Private to the distributor",
           txt.EAR, AMBER, 15)  # fmt: skip
    d.card(s, LEFT + w + 0.4, 2.0, w, 2.75, "Turn the laptop · screen",
           "Client View, client-safe only", txt.SCREEN, TEAL, 15)  # fmt: skip
    d.box(s, LEFT, 5.05, INNER, 1.5, NAVY, None)
    d.text(s, LEFT + 0.35, 5.25, 3.0, 0.3, "AFTER THE MEETING", 11, True, AMBER)
    after = (
        "Tab 2 drafts the read-back in the client's language. The distributor corrects it by "
        "voice and approves; only then does the CRM sync. The WhatsApp recap stays a draft the "
        "distributor sends; nothing is auto-sent."
    )
    d.text(s, LEFT + 0.35, 5.6, INNER - 0.7, 0.9, after, 14, color=WHITE)


def flow(d: Deck, _: dict[str, Any]) -> None:
    s = d.content("Process flow", "From consent to receipt, the distributor stays in control")
    gap, w, h = 0.55, (INNER - 3 * 0.55) / 4, 1.5
    for i, (title, desc) in enumerate(txt.STEPS):
        x, y = LEFT + (i % 4) * (w + gap), 2.0 + (i // 4) * 1.85
        approve = i in (4, 6)
        d.box(s, x, y, w, h, PAPER, TEAL if approve else NAVY)
        d.badge(s, x + 0.2, y + 0.2, str(i + 1), TEAL if approve else NAVY, 0.46, 12)
        d.text(s, x + 0.8, y + 0.24, w - 0.95, 0.4, title, 16, True, NAVY)
        d.text(s, x + 0.2, y + 0.78, w - 0.35, 0.68, desc, 12, color=INK)
        if i % 4 != 3:
            d.arrow(s, x + w + 0.07, y + h / 2)
    d.box(s, LEFT, 5.8, INNER, 0.9, NAVY, None)
    d.box(s, LEFT, 5.8, 0.08, 0.9, AMBER, None)
    off = [
        ("Off the happy path   ", {"bold": True, "color": AMBER}),
        ("Consent declined → quick-tap cards, server rejects audio · Lane late → "
         "deterministic fallback · ₹50L+ PMS or AIF → branch head · Budget cap → clean close",
         {}),
    ]  # fmt: skip
    d.text(s, LEFT + 0.35, 5.8, INNER - 0.6, 0.9, off, 12.5, color=WHITE, anchor="m")


def screen_c006(d: Deck, _: dict[str, Any]) -> None:
    name, tag, caption = txt.SCREENS[0]
    s = d.content("Prototype · " + tag, "A tough household, read in one glance")
    d.image(s, name, LEFT, 2.0, 7.55)
    x = LEFT + 7.95
    d.text(s, x, 2.0, RIGHT - x, 1.1, caption, 14, color=INK)
    checks = (
        "Ring-fence SME cash", "₹12L staggered STP", "MWP Act cover", "Cap thematic ≤ 10%",
        "NFO ≠ cheap (₹10 NAV myth)", "Horizon guard", "Nominee missing",
    )  # fmt: skip
    d.text(s, x, 3.2, RIGHT - x, 0.3, "CHECKS FIRED", 10.5, True, COPPER)
    d.bullets(s, x, 3.5, RIGHT - x, 2.7, checks, 13.5, dot=TEAL, space=4)


def screen_client(d: Deck, _: dict[str, Any]) -> None:
    name, tag, caption = txt.SCREENS[1]
    s = d.content("Prototype · " + tag, "Turn the laptop: the client can test every number")
    w = 4.0
    d.text(s, LEFT, 2.0, w, 1.1, caption, 14, color=INK)
    points = (
        "Check the Math opens the formula behind each figure",
        "Tax slab 0 / 10 / 20 / 30% recomputes the FD return live",
        "EN + Roman, ਪੰਜਾਬੀ or हिन्दी on one toggle",
        "Distributor disclosure and “not RIA advice” on every card",
    )
    d.bullets(s, LEFT, 2.95, w, 3.2, points, 14, dot=TEAL, space=10)
    d.image(s, name, LEFT + w + 0.4, 2.0, INNER - w - 0.4)


def screens_pair(d: Deck, _: dict[str, Any]) -> None:
    s = d.content("Prototype · after the meeting", "Draft, approve, then learn across the branch")
    w = (INNER - 0.33) / 2
    for i, (name, tag, caption) in enumerate(txt.SCREENS[2:]):
        x = LEFT + i * (w + 0.33)
        h = d.image(s, name, x, 2.0, w)
        d.text(s, x, 2.15 + h, w, 0.28, tag.upper(), 10.5, True, COPPER)
        d.text(s, x, 2.45 + h, w, 0.8, caption, 13, color=INK)


def architecture(d: Deck, _: dict[str, Any]) -> None:
    s = d.content("Google Cloud and Gemini", "Browser to Cloud Run to Gemini, through a firewall")
    gap, w = 0.45, (INNER - 3 * 0.45) / 4
    for i, (title, lines) in enumerate(txt.ARCH):
        x = LEFT + i * (w + gap)
        d.box(s, x, 2.0, w, 2.65, PAPER, NAVY if i != 2 else TEAL)
        d.text(s, x + 0.2, 2.18, w - 0.35, 0.4, title, 15, True, TEAL if i == 2 else NAVY)
        d.bullets(s, x + 0.2, 2.7, w - 0.35, 1.9, lines, 12.5, space=6)
        if i < 3:
            d.arrow(s, x + w + 0.04, 3.32, 0.37)
    d.box(s, LEFT, 4.95, INNER, 1.3, CREAM, LINE)
    notes = (
        "Split regions: Cloud Run, Firestore and gemini-3.8-live in us-central1; "
        "gemini-3.8-flash and Google ADK on Vertex AI global.",
        "Every external call has a local fallback: Firestore → local JSON store, Vertex AI "
        "Search → BM25 within its SLA, ADK → offline router, Gemini text → deterministic.",
    )
    d.bullets(s, LEFT + 0.3, 5.15, INNER - 0.6, 1.3, notes, 13.5, space=8)


SLIDES = (cover, links, problem, idea, flow, screen_c006, screen_client, screens_pair,
          architecture)  # fmt: skip
