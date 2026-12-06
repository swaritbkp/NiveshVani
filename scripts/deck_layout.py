"""Frame, palette and drawing helpers for the prototype deck (python-pptx, 13.33 x 7.5 in).

The three full-bleed backgrounds in docs/deck_assets/ come from the Build with Gemini idea-deck
template (title, content, closing). Text is Segoe UI, which carries the ₹ glyph and is embedded
by PowerPoint when the deck is exported to PDF. python-pptx is a dev-only dependency.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.slide import Slide
from pptx.util import Emu, Inches, Pt

ASSETS = Path(__file__).resolve().parents[1] / "docs" / "deck_assets"
FONT = "Segoe UI"
W, H = 13.333, 7.5
LEFT = 0.6
RIGHT = W - LEFT
INNER = RIGHT - LEFT
TOP = 1.95  # first content line under the kicker and title
BOTTOM = 6.8  # last content line above the footer
NAVY = RGBColor(0x16, 0x21, 0x3E)
INK = RGBColor(0x2B, 0x31, 0x3B)
MUTED = RGBColor(0x5A, 0x62, 0x6E)
AMBER = RGBColor(0xE0, 0xA0, 0x40)
COPPER = RGBColor(0xA8, 0x5A, 0x14)
TEAL = RGBColor(0x1F, 0x6B, 0x60)
CREAM = RGBColor(0xF6, 0xF0, 0xE6)
PAPER = RGBColor(0xFD, 0xFB, 0xF6)
LINE = RGBColor(0xE2, 0xD4, 0xBC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK = RGBColor(0x16, 0x21, 0x3E)
FOOTER = "Nivesh Vaani · BilotaAI · PS03 · Synthetic data only, not investment advice"

Run = tuple[str, dict]
# Keep a figure on the same line as its unit ("30 ms", "1 Cr") when text wraps.
_UNIT = re.compile(r"(\d) (ms|s|kHz|Hz|lakh|Cr|yr|docs)\b")
NBSP = "\u00a0"
Para = str | Sequence[Run]


def _style(run, size: float, bold: bool, color: RGBColor, italic: bool = False) -> None:
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color


class Deck:
    """A python-pptx presentation with the deck's frame and shape helpers."""

    def __init__(self, total: int) -> None:
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(W), Inches(H)
        self.prs.core_properties.title = "Nivesh Vaani · Prototype deck"
        self.prs.core_properties.author = "Swarit Sharma (BilotaAI)"
        self.prs.core_properties.subject = "Build with Gemini · PS03 prototype submission"
        self.total = total
        self.page = 0

    # ---------- frames ----------
    def blank(self, bg: str) -> Slide:
        """New slide with a full-bleed background image."""
        self.page += 1
        slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        slide.shapes.add_picture(str(ASSETS / bg), 0, 0, Inches(W), Inches(H))
        return slide

    def content(self, kicker: str, title: str) -> Slide:
        """Content slide in the template frame: kicker, title and footer."""
        slide = self.blank("bg_content.jpg")
        self.text(slide, LEFT, 0.98, INNER, 0.32, kicker, 13, color=INK)
        self.text(slide, LEFT, 1.25, INNER, 0.55, title, 23, bold=True, color=NAVY)
        self.text(slide, LEFT, 6.92, 9.0, 0.26, FOOTER, 9, color=MUTED)
        page = f"{self.page} / {self.total}"
        self.text(slide, RIGHT - 1.2, 6.92, 1.2, 0.26, page, 9, color=MUTED, align="r")
        return slide

    # ---------- text ----------
    def text(
        self,
        slide: Slide,
        x: float,
        y: float,
        w: float,
        h: float,
        paras: Para | Sequence[Para],
        size: float = 14,
        bold: bool = False,
        color: RGBColor = INK,
        align: str = "l",
        anchor: str = "t",
        space: float = 0,
    ):
        """A text box; paras is one paragraph or a list (str, or a list of (text, opts) runs)."""
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = box.text_frame
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE}[anchor]
        items = [paras] if isinstance(paras, str) or _is_runs(paras) else list(paras)
        for i, item in enumerate(items):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
            if i:
                p.space_before = Pt(space)
            runs = [(item, {})] if isinstance(item, str) else item
            for words, opts in runs:
                run = p.add_run()
                run.text = _UNIT.sub(lambda m: m[1] + NBSP + m[2], words)
                _style(
                    run,
                    opts.get("size", size),
                    opts.get("bold", bold),
                    opts.get("color", color),
                    opts.get("italic", False),
                )
        return box

    def bullets(self, slide: Slide, x: float, y: float, w: float, h: float,
                items: Sequence[str], size: float = 14, color: RGBColor = INK,
                dot: RGBColor = AMBER, space: float = 7) -> None:  # fmt: skip
        """Square bullets with a hanging indent, so wrapped lines align with the text."""
        box = self.text(slide, x, y, w, h, list(items), size, color=color, space=space)
        indent = Emu(Pt(size * 1.15))
        for para in box.text_frame.paragraphs:
            ppr = para._p.get_or_add_pPr()
            ppr.set("marL", str(indent))
            ppr.set("indent", str(-indent))
            clr = ppr.makeelement(qn("a:buClr"), {})
            clr.append(clr.makeelement(qn("a:srgbClr"), {"val": str(dot)}))
            size_pct = ppr.makeelement(qn("a:buSzPct"), {"val": "70000"})
            font = ppr.makeelement(qn("a:buFont"), {"typeface": "Arial"})
            char = ppr.makeelement(qn("a:buChar"), {"char": "■"})
            for child in (clr, size_pct, font, char):
                ppr.append(child)

    # ---------- shapes ----------
    def box(self, slide: Slide, x: float, y: float, w: float, h: float, fill: RGBColor = PAPER,
            line: RGBColor | None = LINE, shape=MSO_SHAPE.RECTANGLE):  # fmt: skip
        shp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
        shp.shadow.inherit = False
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
        if line is None:
            shp.line.fill.background()
        else:
            shp.line.color.rgb = line
            shp.line.width = Pt(0.9)
        if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            shp.adjustments[0] = min(0.5, 0.12 / max(min(w, h), 0.01))
        return shp

    def card(self, slide: Slide, x: float, y: float, w: float, h: float, kicker: str,
             title: str, body: str | Sequence[str], accent: RGBColor = AMBER,
             size: float = 13.5) -> None:  # fmt: skip
        """Template card: cream panel, accent edge, kicker, title, body or bullets."""
        self.box(slide, x, y, w, h, PAPER, LINE)
        self.box(slide, x, y, 0.08, h, accent, None)
        self.text(slide, x + 0.28, y + 0.18, w - 0.45, 0.3, kicker.upper(), 10.5, True, COPPER)
        self.text(slide, x + 0.28, y + 0.46, w - 0.45, 0.45, title, 17, True, NAVY)
        if isinstance(body, str):
            self.text(slide, x + 0.28, y + 0.98, w - 0.45, h - 1.1, body, size, color=INK)
        else:
            self.bullets(slide, x + 0.28, y + 0.98, w - 0.45, h - 1.1, body, size, space=5)

    def stat(self, slide: Slide, x: float, y: float, w: float, value: str, label: str,
             color: RGBColor = COPPER, size: float = 30,
             label_size: float = 12) -> None:  # fmt: skip
        """Big number with a short label under it (the template's stat callout)."""
        self.text(slide, x, y, w, 0.62, value, size, True, color)
        self.text(slide, x, y + size / 60 + 0.12, w, 0.6, label, label_size, color=MUTED)

    def badge(self, slide: Slide, x: float, y: float, num: str, fill: RGBColor = NAVY,
              d: float = 0.5, size: float = 13) -> None:  # fmt: skip
        """Numbered circle, as in the template's process flow."""
        self.box(slide, x, y, d, d, fill, None, MSO_SHAPE.OVAL)
        self.text(slide, x, y, d, d, num, size, True, WHITE, align="c", anchor="m")

    def arrow(self, slide: Slide, x: float, y: float, w: float = 0.42,
              color: RGBColor = COPPER) -> None:  # fmt: skip
        self.box(slide, x, y - 0.09, w, 0.18, color, None, MSO_SHAPE.RIGHT_ARROW)

    def image(self, slide: Slide, name: str, x: float, y: float, w: float) -> float:
        """A screenshot with a thin frame; returns its height in inches (16:9 source)."""
        pic = slide.shapes.add_picture(str(ASSETS / name), Inches(x), Inches(y), Inches(w))
        pic.line.color.rgb = LINE
        pic.line.width = Pt(1)
        return Emu(pic.height).inches

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(str(path))


def _is_runs(item: object) -> bool:
    return isinstance(item, list | tuple) and bool(item) and isinstance(item[0], tuple)
