"""Page geometry, fonts, colours and drawing helpers for the prototype deck (reportlab).

16:9 at 960 x 540 pt. A Unicode TTF (DejaVu, Noto or Liberation) is registered so that ₹
renders; with none found the deck falls back to Helvetica and writes "INR " instead.
reportlab is a dev-only dependency (requirements-dev.txt), never part of the container.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

W, H = 960.0, 540.0
MARGIN = 48.0
INK = HexColor("#1d2a24")
MUTED = HexColor("#5b6770")
FOREST = HexColor("#1f4d3a")
AMBER = HexColor("#c58a2c")
TERRACOTTA = HexColor("#a85d42")
PAPER = HexColor("#f7f4ee")
CARD = HexColor("#ffffff")
LINE = HexColor("#d9d3c7")
SOFT = HexColor("#e7efe9")
FONT_DIRS = (
    ("/usr/share/fonts/truetype/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/truetype/noto", "NotoSans-Regular.ttf", "NotoSans-Bold.ttf"),
    (
        "/usr/share/fonts/truetype/liberation",
        "LiberationSans-Regular.ttf",
        "LiberationSans-Bold.ttf",
    ),
    (r"C:\Windows\Fonts", "Nirmala.ttf", "Nirmalab.ttf"),
    (r"C:\Windows\Fonts", "segoeui.ttf", "segoeuib.ttf"),
    (r"C:\Windows\Fonts", "arial.ttf", "arialbd.ttf"),
)
FOOTER = "Synthetic data only · Illustrative, for discussion · Nivesh Vaani prototype"


def register_fonts() -> tuple[str, str, bool]:
    """(regular, bold, unicode_ok): the first TTF pair found, else Helvetica."""
    for folder, regular, bold in FONT_DIRS:
        reg, bld = Path(folder) / regular, Path(folder) / bold
        if reg.is_file() and bld.is_file():
            pdfmetrics.registerFont(TTFont("DeckSans", str(reg)))
            pdfmetrics.registerFont(TTFont("DeckSans-Bold", str(bld)))
            return "DeckSans", "DeckSans-Bold", True
    return "Helvetica", "Helvetica-Bold", False


class Deck:
    """A thin wrapper over a reportlab canvas with the deck's text and shape helpers."""

    def __init__(self, path: Path, title: str) -> None:
        self.regular, self.bold, self.unicode_ok = register_fonts()
        self.c = Canvas(str(path), pagesize=(W, H))
        self.c.setTitle(title)
        self.c.setAuthor("Nivesh Vaani")
        self.c.setSubject("Build with Gemini PS03 prototype deck")
        self.page = 0

    # ---------- text ----------
    def money(self, text: str) -> str:
        """₹ where the font has it, else 'INR '."""
        return text if self.unicode_ok else text.replace("₹", "INR ")

    def text(self, x: float, y: float, s: str, size: float = 14, bold: bool = False,
             color=INK) -> None:  # fmt: skip
        self.c.setFillColor(color)
        self.c.setFont(self.bold if bold else self.regular, size)
        self.c.drawString(x, y, self.money(s))

    def para(self, x: float, y: float, w: float, s: str, size: float = 13, bold: bool = False,
             color=INK, leading: float | None = None) -> float:  # fmt: skip
        """Wrapped text from the top line at y; returns the y below the last line."""
        lead = leading or size * 1.35
        font = self.bold if bold else self.regular
        for line in simpleSplit(self.money(s), font, size, w):
            self.text(x, y, line, size, bold, color)
            y -= lead
        return y

    def bullets(self, x: float, y: float, w: float, items: list[str], size: float = 13,
                gap: float = 6, color=INK) -> float:  # fmt: skip
        for item in items:
            self.c.setFillColor(AMBER)
            self.c.circle(x + 3, y + size * 0.32, 2.6, stroke=0, fill=1)
            y = self.para(x + 14, y, w - 14, item, size, color=color) - gap
        return y

    # ---------- shapes ----------
    def box(self, x: float, y: float, w: float, h: float, fill=CARD, stroke=LINE,
            radius: float = 10) -> None:  # fmt: skip
        self.c.setFillColor(fill)
        self.c.setStrokeColor(stroke)
        self.c.setLineWidth(0.8)
        self.c.roundRect(x, y, w, h, radius, stroke=1, fill=1)

    def card(self, x: float, y: float, w: float, h: float, title: str, lines: list[str],
             accent=FOREST, size: float = 11.5) -> None:  # fmt: skip
        self.box(x, y, w, h)
        self.c.setFillColor(accent)
        self.c.rect(x, y + h - 6, w, 6, stroke=0, fill=1)
        top = self.para(x + 14, y + h - 26, w - 28, title, 13, bold=True, color=accent)
        self.bullets(x + 14, top - 4, w - 28, lines, size, gap=3)

    def stat(self, x: float, y: float, w: float, value: str, label: str, accent=FOREST) -> None:
        self.box(x, y, w, 96, fill=SOFT, stroke=SOFT)
        self.text(x + 16, y + 52, value, 30, bold=True, color=accent)
        self.para(x + 16, y + 30, w - 32, label, 11, color=MUTED)

    def badge(self, x: float, y: float, s: str, fill=FOREST, size: float = 10.5) -> float:
        """Pill label; returns its right edge."""
        s = self.money(s)
        width = pdfmetrics.stringWidth(s, self.bold, size) + 20
        self.c.setFillColor(fill)
        self.c.roundRect(x, y - 5, width, size + 11, (size + 11) / 2, stroke=0, fill=1)
        self.text(x + 10, y, s, size, bold=True, color=CARD)
        return x + width

    def arrow(self, x1: float, y: float, x2: float, color=MUTED) -> None:
        self.c.setStrokeColor(color)
        self.c.setFillColor(color)
        self.c.setLineWidth(1.4)
        self.c.line(x1, y, x2 - 6, y)
        path = self.c.beginPath()
        path.moveTo(x2, y)
        path.lineTo(x2 - 8, y + 4)
        path.lineTo(x2 - 8, y - 4)
        path.close()
        self.c.drawPath(path, stroke=0, fill=1)

    # ---------- pages ----------
    def start(self, kicker: str, title: str) -> float:
        """New slide with kicker + title; returns the y where content starts."""
        self.page += 1
        self.c.setFillColor(PAPER)
        self.c.rect(0, 0, W, H, stroke=0, fill=1)
        self.c.setFillColor(FOREST)
        self.c.rect(0, H - 8, W, 8, stroke=0, fill=1)
        self.text(MARGIN, H - 52, kicker.upper(), 10.5, bold=True, color=AMBER)
        y = self.para(MARGIN, H - 82, W - 2 * MARGIN, title, 24, bold=True, color=INK)
        self.c.setStrokeColor(LINE)
        self.c.line(MARGIN, 34, W - MARGIN, 34)
        self.text(MARGIN, 18, FOOTER, 9, color=MUTED)
        self.text(W - MARGIN - 24, 18, f"{self.page} / 10", 9, color=MUTED)
        return y - 8

    def end(self) -> None:
        self.c.showPage()

    def save(self) -> None:
        self.c.save()
