"""Regex cues for the visual fast path, in Roman, Gurmukhi and Devanagari script.

Gemini Live transcribes Punjabi audio in Gurmukhi with spelled-out numbers (for example
"ਮੇਰੀ ਧੀ ਦੀ ਪੜ੍ਹਾਈ ਲਈ … ਅੱਠ ਲੱਖ"), so Roman-only cues never fire on live input.
The goal and FD cues carry native-script forms; the rest are product words said in English.
"""

from __future__ import annotations

import re

_GOAL = (
    r"(?:beti|dhee?|dhi)\s+d[ie]\s+padhai|\d+\s*lakh\b.{0,25}padhai"
    r"|(?:ਧੀ|ਬੇਟੀ)\s+ਦੀ\s+ਪੜ੍?ਹ?ਾਈ|ਪੜ੍?ਹ?ਾਈ.{0,40}ਲੱਖ|ਲੱਖ.{0,40}ਪੜ੍?ਹ?ਾਈ"
    r"|(?:बेटी|धी)\s+(?:की|दी)\s+पढ़ाई|पढ़ाई.{0,40}लाख|लाख.{0,40}पढ़ाई"
)
_FD = (
    r"(?:\bfd\b|ਐੱ?ਫ\.?\s?ਡੀ\.?|एफ\.?\s?डी\.?)[^.?!।]{0,15}"
    r"(?:\b(?:theek|thik|sahi|safe)\b|ਠੀਕ|ਸੁਰੱਖਿਅਤ|ठीक|सुरक्षित)"
)
# Beat 3 keeps "PMS" in Latin on Vertex ("ਮੇਰੇ ਪੁਰਾਣੇ PMS ਵਿੱਚ 50 ਲੱਖ"); letter-by-letter forms too.
_PMS = r"\bpms\b|ਪੀ\.?\s?ਐੱ?ਮ\.?\s?ਐੱ?ਸ|पी\.?\s?एम\.?\s?एस"

FAST_CUES: tuple[tuple[str, str, re.Pattern[str]], ...] = tuple(
    (key, card_id, re.compile(pattern, re.I))
    for key, card_id, pattern in (
        ("nfo", "ic_thematic_nav", r"\bnfo\b|\b10\s*(?:rupaye|rupay|rs|₹)?\s*(?:wala|di)?\s*nav\b"),
        ("swp", "ic_swp_bucket", r"monthly income|\bswp\b"),
        ("disposition", "empathy_disposition", r"loss\s+(?:mein|vich|ch)\b.{0,30}barabar"),
        ("sif", "product_sif", r"\bsif\b"),
        ("pms", "product_pms", _PMS),
        ("aif", "product_aif", r"\baif\b"),
        ("switch", "product_switch", r"fund\s+switch|switch\s+kar"),
        ("lic", "empathy_lic", r"\blic\b.{0,15}(?:band|surrender)|\bsurrender\b"),
        ("market_fall", "empathy_market_fall", r"market\s+(?:gir|crash|down|doob)"),
        ("fd", "empathy_fd", _FD),
        ("goal", "goal_math_default", _GOAL),
    )
)
CARD_IDS = {key: card_id for key, card_id, _ in FAST_CUES}


def match_fastpath(text: str) -> str | None:
    """First fast-path cue in a transcript, else None (pure regex, microseconds)."""
    return next((key for key, _, cue in FAST_CUES if cue.search(text or "")), None)
