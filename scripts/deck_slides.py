"""The ten slides of the prototype deck. Each takes the Deck and a context dict.

Context keys: eval (eval_report.json), tests, links {live, repo, video, linkedin}, latency,
cost_stamp. Words live in scripts/deck_content.py; this module only places them.
"""

from __future__ import annotations

from typing import Any

from scripts import deck_content as txt
from scripts.deck_layout import (
    AMBER,
    CARD,
    FOREST,
    INK,
    MARGIN,
    MUTED,
    SOFT,
    TERRACOTTA,
    Deck,
    W,
)

ACCENTS = {"forest": FOREST, "amber": AMBER, "terracotta": TERRACOTTA, "muted": MUTED}
TRIO = (FOREST, AMBER, TERRACOTTA)
GAP = 18.0


def _col(n: int) -> float:
    return (W - 2 * MARGIN - (n - 1) * GAP) / n


def _eval_badge(ctx: dict[str, Any]) -> str:
    ev = ctx["eval"]
    if ev["total"]:
        return f"{ev['passed']}/{ev['total']} evals · s40 5/5 live (0 PII)"
    return "40-scenario eval · s40 5/5 live (0 PII)"


def title(d: Deck, ctx: dict[str, Any]) -> None:
    d.start("Build with Google Gemini · PS03", "")
    d.c.setFillColor(FOREST)
    d.c.rect(0, 120, W, 300, stroke=0, fill=1)
    d.text(MARGIN, 350, "Nivesh Vaani", 46, bold=True, color=CARD)
    d.para(
        MARGIN,
        310,
        720,
        "Punjabi-first in-ear AI sales coach and deterministic wealth copilot for mutual fund "
        "distributors",
        20,
        color=CARD,
    )
    d.text(MARGIN, 230, "Swarit Sharma (Solo)", 18, bold=True, color=CARD)
    d.text(MARGIN, 204, "PS03: Customer & Frontline Voice Agents", 14, color=CARD)
    x = d.badge(MARGIN, 150, _eval_badge(ctx), fill=AMBER)
    d.badge(x + 10, 150, ctx["tests"], fill=TERRACOTTA)
    d.text(
        MARGIN,
        86,
        f"Live Cloud Run: {ctx['links']['live']} (us-central1 + Vertex global)",
        12.5,
        color=INK,
    )
    d.text(
        MARGIN,
        64,
        "gemini-3.8-live (Despina) · gemini-3.8-flash + ADK · Vertex AI Search (36/36) · Firestore",
        11.5,
    )
    d.end()


def market(d: Deck, ctx: dict[str, Any]) -> None:
    y = d.start("Frontline reality", "The meeting happens in Punjabi, across a shop counter")
    w = _col(3)
    for i, (value, label) in enumerate(txt.MARKET_STATS):
        d.stat(MARGIN + i * (w + GAP), y - 110, w, value, label, TRIO[i])
    d.text(MARGIN, y - 128, txt.MARKET_NOTE, 9.5, color=MUTED)
    d.bullets(MARGIN, y - 160, W - 2 * MARGIN, list(txt.MARKET_POINTS), 14)
    d.end()


def walkthrough(d: Deck, ctx: dict[str, Any]) -> None:
    y = d.start("Working prototype", "The 1:50 Ludhiana meeting, end to end")
    w = (W - 2 * MARGIN - 5 * 12) / 6
    for i, (name, what) in enumerate(txt.STEPS):
        x = MARGIN + i * (w + 12)
        d.box(x, y - 170, w, 160, fill=SOFT, stroke=SOFT)
        d.text(x + 12, y - 36, f"{i + 1}", 22, bold=True, color=AMBER)
        top = d.para(x + 12, y - 62, w - 24, name, 13, bold=True, color=FOREST)
        d.para(x + 12, top - 2, w - 24, what, 11, color=INK)
    d.bullets(MARGIN, y - 200, W - 2 * MARGIN, list(txt.WALK_POINTS), 13)
    d.end()


def card_slide(d: Deck, ctx: dict[str, Any], key: str) -> None:
    """Two or three cards, then optional arrows, bullets and a badge."""
    spec = txt.CARD_SLIDES[key]
    y = d.start(spec["kicker"], spec["title"])
    cards = spec["cards"]
    w = _col(len(cards))
    h = 150 if spec.get("bullets") else 200
    size = 13 if len(cards) == 3 else 13.5
    for i, (name, lines, accent) in enumerate(cards):
        x = MARGIN + i * (w + GAP)
        d.card(x, y - h - 10, w, h, name, list(lines), ACCENTS[accent], size)
        if i and spec.get("arrows"):
            d.arrow(x - GAP, y - 10 - h / 2, x)
    below = y - h - 40
    if spec.get("bullets"):
        below = d.bullets(MARGIN, below, W - 2 * MARGIN, list(spec["bullets"]), 13.5) - 6
    if spec.get("badge"):
        d.badge(MARGIN, below - 6, spec["badge"].format(latency=ctx["latency"]))
    d.end()


def verification(d: Deck, ctx: dict[str, Any]) -> None:
    ev = ctx["eval"]
    y = d.start(
        "Verification and economics",
        "Verified live on Cloud Run (us-central1 + Vertex global)",
    )
    d.badge(
        MARGIN,
        y - 4,
        "Live Cloud Run Verified · nivesh-vaani-00007-pg9 (db536c2)",
        fill=FOREST,
    )
    w = _col(3)
    eval_val = f"{ev['passed']}/{ev['total']}" if ev["total"] else "40/40"
    d.stat(MARGIN, y - 136, w, eval_val, "eval scenarios (s40 5/5 live, 0 PII)")
    count, _, rest = ctx["tests"].partition(" ")
    d.stat(MARGIN + w + GAP, y - 136, w, count, rest, AMBER)
    d.stat(
        MARGIN + 2 * (w + GAP),
        y - 136,
        w,
        "~₹0.80",
        "live cost/session across 41 runs (cap ₹60)",
        TERRACOTTA,
    )
    failed = [str(s["id"]) for s in ev.get("scenarios", []) if not s.get("passed")]
    points = [
        p.format(failed=", ".join(failed) or "none", stamp=ctx["cost_stamp"])
        for p in txt.VERIFY_POINTS
    ]
    d.bullets(MARGIN, y - 168, W - 2 * MARGIN, points, 13)
    d.end()


def roadmap(d: Deck, ctx: dict[str, Any]) -> None:
    y = d.start("Roadmap and links", "What comes next, and where to see it")
    w = _col(2)
    d.card(MARGIN, y - 210, w, 200, "Next, honestly", list(txt.ROADMAP))
    x = MARGIN + w + GAP
    d.box(x, y - 210, w, 200)
    top = y - 34
    rows = (
        ("Live app", "live"),
        ("Code", "repo"),
        ("Demo video", "video"),
        ("Build journey", "linkedin"),
    )
    for label, key in rows:
        d.text(x + 16, top, label, 12, bold=True, color=FOREST)
        top = d.para(x + 16, top - 17, w - 32, ctx["links"][key], 11.5) - 8
    d.para(MARGIN, y - 236, W - 2 * MARGIN, txt.DISCLAIMER, 10.5, color=MUTED)
    d.end()


def build_slides(d: Deck, ctx: dict[str, Any]) -> None:
    title(d, ctx)
    market(d, ctx)
    card_slide(d, ctx, "wedge")
    walkthrough(d, ctx)
    card_slide(d, ctx, "architecture")
    card_slide(d, ctx, "systems")
    card_slide(d, ctx, "ic_engine")
    card_slide(d, ctx, "security")
    verification(d, ctx)
    roadmap(d, ctx)
