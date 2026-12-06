"""Build docs/NiveshVaani_Prototype_Deck.pdf (16:9, 18 slides) from a .pptx and QA both.

    python scripts/build_deck.py                 # pptx + PDF + QA (PowerPoint or LibreOffice)
    python scripts/build_deck.py --pptx-only     # pptx + QA only (CI, no office suite)

The deck is written with python-pptx in the Build with Gemini template frame, then exported to
PDF by PowerPoint (Windows COM) or LibreOffice, both of which embed the Segoe UI subset so ₹
renders. QA re-reads the PDF with pypdf: 18 pages, under 5 MB, text on every page, embedded
fonts, no U+FFFD glyphs, no placeholders and no bank or employer names. Dev-only libraries.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_LIVE_URL = "https://nivesh-vaani-plf2vjqcfa-uc.a.run.app"
DEFAULT_VIDEO_URL = "https://www.youtube.com/watch?v=Zg141Ye9JWU"
DEFAULT_LINKEDIN_URL = "https://lnkd.in/p/g6sSNu2k"
DEFAULT_REPO = "https://github.com/swaritbkp/NiveshVani"
DEFAULT_GUIDE = "docs/USER_GUIDE.md (in the repository)"
DEFAULT_OUT = ROOT / "docs" / "NiveshVaani_Prototype_Deck.pdf"
DEFAULT_PPTX = ROOT / "build" / "NiveshVaani_Prototype_Deck.pptx"
MAX_BYTES = 5 * 1024 * 1024
PAGES = 18
PLACEHOLDER = re.compile(r"\[PENDING_|YOUR_[A-Z_]+_HERE|lorem|TODO", re.IGNORECASE)
# Real bank and employer names, kept only as SHA-256 prefixes of the lowercase phrase so
# the repo never spells one out. `leaks` hashes every 1- to 3-word run in the text.
BLOCKED = frozenset(
    {
        "06b5472c16feae4c", "1c593f87a18c840c", "3525bb5487763a8f", "3b3b91a6fc421e37",
        "4c455c64523730ab", "4d748ebd71af03a7", "5528a266f145e52b", "764cadd8dea4765e",
        "8dcd18640a0ac016", "8eb835fcc950eb2d", "a07c0b324c59328c", "aa432fad821d59a0",
        "aade2a9cc481fe0f", "ab877737b6081bd1", "b023b39c07dc15a7", "b1f7021cb83ba1b2",
        "bb8a0842c6d8e1f9", "c8827568878bf639", "d39c118729fe8767", "daf79e5161fa9c17",
        "ead741f35e73e7b0",
    }
)  # fmt: skip
_WORD = re.compile(r"[a-z]+")
_PS_EXPORT = (
    "$ErrorActionPreference='Stop';$a=New-Object -ComObject PowerPoint.Application;"
    "$p=$a.Presentations.Open($env:DECK_IN,$true,$false,$false);"
    "$p.SaveAs($env:DECK_OUT,32);$p.Close();$a.Quit()"
)


def leaks(text: str, blocked: frozenset[str] = BLOCKED) -> list[str]:
    """Phrases in the text whose hash is on the blocked list (bank or employer names)."""
    words = _WORD.findall(text.lower())
    runs = {" ".join(words[i : i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1)}
    return sorted(r for r in runs if hashlib.sha256(r.encode()).hexdigest()[:16] in blocked)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--pptx", type=Path, default=DEFAULT_PPTX)
    p.add_argument("--live-url", default=DEFAULT_LIVE_URL)
    p.add_argument("--repo-url", default=DEFAULT_REPO)
    p.add_argument("--video-url", default=DEFAULT_VIDEO_URL)
    p.add_argument("--linkedin-url", default=DEFAULT_LINKEDIN_URL)
    p.add_argument("--guide", default=DEFAULT_GUIDE)
    p.add_argument("--pptx-only", action="store_true", help="skip the PDF export and its QA")
    return p.parse_args(argv)


def context(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "links": {
            "live": args.live_url,
            "repo": args.repo_url,
            "video": args.video_url,
            "linkedin": args.linkedin_url,
            "guide": args.guide,
        }
    }


def build_pptx(path: Path, ctx: dict[str, Any]) -> int:
    """Write the .pptx; returns its slide count."""
    from scripts.deck_layout import Deck
    from scripts.deck_slides import SLIDES as FIRST
    from scripts.deck_slides_more import SLIDES as REST

    slides = FIRST + REST
    deck = Deck(len(slides))
    for make in slides:
        make(deck, ctx)
    deck.save(path)
    return len(slides)


def export_pdf(pptx: Path, pdf: Path) -> str:
    """pptx → PDF with PowerPoint (Windows) or LibreOffice; returns the engine used."""
    pdf.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32" and shutil.which("powershell"):
        env = {"DECK_IN": str(pptx.resolve()), "DECK_OUT": str(pdf.resolve())}
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_EXPORT]
        subprocess.run(cmd, check=True, timeout=300, env={**os.environ, **env})
        return "powerpoint"
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        raise RuntimeError("no PowerPoint or LibreOffice found; use --pptx-only")
    cmd = [office, "--headless", "--convert-to", "pdf", "--outdir", str(pdf.parent), str(pptx)]
    subprocess.run(cmd, check=True, timeout=300)
    pdf.parent.joinpath(pptx.stem + ".pdf").replace(pdf)
    return "libreoffice"


def pptx_text(path: Path) -> list[str]:
    """Text of each slide in the .pptx, in order."""
    from pptx import Presentation

    return [
        "\n".join(sh.text_frame.text for sh in slide.shapes if sh.has_text_frame)
        for slide in Presentation(str(path)).slides
    ]


def text_checks(pages: list[str]) -> dict[str, bool]:
    """Checks shared by the .pptx and the PDF."""
    text = "\n".join(pages)
    return {
        "pages_is_18": len(pages) == PAGES,
        "text_on_every_page": all(p.strip() for p in pages),
        "no_replacement_glyphs": "�" not in text,
        "no_bank_or_employer_names": not leaks(text),
        "no_placeholders": not PLACEHOLDER.search(text),
        "solo_builder_only": "Swarit Sharma" in text and "Pankaj" not in text,
        "team_name": "BilotaAI" in text,
        "rupee_present": "₹" in text,
    }


def embedded_fonts(path: Path) -> tuple[int, list[str]]:
    """(fonts seen, names of fonts with no embedded font file)."""
    from pypdf import PdfReader

    seen: dict[str, bool] = {}
    for page in PdfReader(str(path)).pages:
        fonts = page.get("/Resources", {}).get("/Font", {})
        for ref in fonts.values():
            font = ref.get_object()
            parts = [d.get_object() for d in font.get("/DescendantFonts", [])] or [font]
            desc = [p.get("/FontDescriptor") for p in parts]
            ok = all(d and any(k in d.get_object() for k in _FILES) for d in desc)
            seen[str(font.get("/BaseFont"))] = ok
    return len(seen), sorted(name for name, ok in seen.items() if not ok)


_FILES = ("/FontFile", "/FontFile2", "/FontFile3")


def qa_pdf(path: Path) -> dict[str, Any]:
    """Re-read the PDF and check the submission rules."""
    from pypdf import PdfReader

    pages = [page.extract_text() or "" for page in PdfReader(str(path)).pages]
    size = path.stat().st_size
    count, missing = embedded_fonts(path)
    checks = text_checks(pages) | {"under_5_mb": size < MAX_BYTES, "fonts_embedded": not missing}
    return {
        "file": str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
        "pages": len(pages),
        "kb": round(size / 1024, 1),
        "rupee_glyphs": "\n".join(pages).count("₹"),
        "fonts": count,
        "checks": checks,
        "ok": all(checks.values()),
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    slides = build_pptx(args.pptx, context(args))
    pptx_checks = text_checks(pptx_text(args.pptx))
    summary: dict[str, Any] = {"pptx": str(args.pptx), "slides": slides, "pptx_qa": pptx_checks}
    ok = all(pptx_checks.values())
    if not args.pptx_only:
        summary["engine"] = export_pdf(args.pptx, args.out)
        summary["pdf_qa"] = qa_pdf(args.out)
        ok = ok and summary["pdf_qa"]["ok"]
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
