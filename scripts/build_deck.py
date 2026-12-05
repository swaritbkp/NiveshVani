"""Build docs/NiveshVaani_Prototype_Deck.pdf (16:9, 10 slides) and QA it.

    python scripts/build_deck.py                                   # offline baseline
    python scripts/build_deck.py --live-url https://… --video-url https://… \
        --linkedin-url https://… --live-latency-summary "p50 … ms"  # tonight, after deploy

Numbers come from eval_report.json (run `scripts/run_eval_suite.py --offline` first). The
QA step re-reads the PDF with pypdf: exactly 10 pages, under 5 MB, text on every page, no
U+FFFD replacement glyphs and no bank or employer names. Both libraries are dev-only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_STAMP = "[Live Cloud Run Stamp Pending — Tonight]"
DEFAULT_OUT = ROOT / "docs" / "NiveshVaani_Prototype_Deck.pdf"
DEFAULT_REPO = "https://github.com/swaritbkp/NiveshVani"
DEFAULT_TESTS = "271 tests · 99% backend coverage"
MAX_BYTES = 5 * 1024 * 1024
PAGES = 10
LEAKS = re.compile(
    r"\b(axis|centricity|hdfc|icici|kotak|yes bank|sbi|state bank|bank of baroda|pnb)\b", re.I
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--eval-json", type=Path, default=ROOT / "eval_report.json")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--live-url", default=DEFAULT_STAMP)
    p.add_argument("--repo-url", default=DEFAULT_REPO)
    p.add_argument("--video-url", default=DEFAULT_STAMP)
    p.add_argument("--linkedin-url", default=DEFAULT_STAMP)
    p.add_argument("--live-latency-summary", default=DEFAULT_STAMP)
    p.add_argument("--live-cost-summary", default=DEFAULT_STAMP)
    p.add_argument("--tests-summary", default=DEFAULT_TESTS)
    p.add_argument("--skip-qa", action="store_true", help="write the PDF without the QA pass")
    return p.parse_args(argv)


def load_eval(path: Path) -> dict[str, Any]:
    """The eval report, or a clearly empty one when it has not been run."""
    if not path.is_file():
        return {"mode": "not run", "passed": 0, "total": 0, "scenarios": []}
    report = json.loads(path.read_text(encoding="utf-8"))
    report.setdefault("mode", "offline")
    report.setdefault("scenarios", [])
    return report


def context(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "eval": load_eval(args.eval_json),
        "tests": args.tests_summary,
        "latency": args.live_latency_summary,
        "cost_stamp": args.live_cost_summary,
        "links": {
            "live": args.live_url,
            "repo": args.repo_url,
            "video": args.video_url,
            "linkedin": args.linkedin_url,
        },
    }


def build(out: Path, ctx: dict[str, Any]) -> bool:
    """Write the PDF; returns whether a Unicode font (and so ₹) was available."""
    from scripts.deck_layout import Deck
    from scripts.deck_slides import build_slides

    out.parent.mkdir(parents=True, exist_ok=True)
    deck = Deck(out, "Nivesh Vaani · Prototype deck")
    build_slides(deck, ctx)
    deck.save()
    return deck.unicode_ok


def qa(path: Path) -> dict[str, Any]:
    """Re-read the PDF and check the submission rules."""
    from pypdf import PdfReader

    pages = [page.extract_text() or "" for page in PdfReader(str(path)).pages]
    text = "\n".join(pages)
    size = path.stat().st_size
    checks = {
        "pages_is_10": len(pages) == PAGES,
        "under_5_mb": size < MAX_BYTES,
        "text_on_every_page": all(p.strip() for p in pages),
        "no_replacement_glyphs": "�" not in text,
        "no_bank_or_employer_names": LEAKS.search(text) is None,
        "author_line_present": "Swarit Sharma (Solo)" in text,
    }
    return {
        "file": str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
        "pages": len(pages),
        "bytes": size,
        "kb": round(size / 1024, 1),
        "rupee_glyphs": text.count("₹"),
        "checks": checks,
        "ok": all(checks.values()),
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    ctx = context(args)
    unicode_ok = build(args.out, ctx)
    summary: dict[str, Any] = {"out": str(args.out), "unicode_font": unicode_ok}
    if not args.skip_qa:
        summary["qa"] = qa(args.out)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if args.skip_qa or summary["qa"]["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
