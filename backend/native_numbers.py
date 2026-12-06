"""Spelled-out Punjabi (Gurmukhi) and Hindi (Devanagari) numbers → digits, for detection only.

Gemini Live sometimes transcribes amounts as words ("ਅੱਠ ਹਜ਼ਾਰ ਛੇ ਸੌ ਦਸ", "ਪੰਜਾਹ ਲੱਖ") and
sometimes as digits ("8610", "50 ਲੱਖ"). Amount and year parsers run on the normalized copy;
captions and stored transcripts keep the original words.
"""

from __future__ import annotations

import re

VALUES: dict[str, int] = {
    **dict.fromkeys(("ਇੱਕ", "ਇਕ", "एक"), 1),
    **dict.fromkeys(("ਦੋ", "दो"), 2),
    **dict.fromkeys(("ਤਿੰਨ", "तीन"), 3),
    **dict.fromkeys(("ਚਾਰ", "चार"), 4),
    **dict.fromkeys(("ਪੰਜ", "पांच", "पाँच"), 5),
    **dict.fromkeys(("ਛੇ", "छह", "छः"), 6),
    **dict.fromkeys(("ਸੱਤ", "सात"), 7),
    **dict.fromkeys(("ਅੱਠ", "आठ"), 8),
    **dict.fromkeys(("ਨੌਂ", "ਨੌ", "नौ"), 9),
    **dict.fromkeys(("ਦਸ", "दस"), 10),
    **dict.fromkeys(("ਪੰਦਰਾਂ", "पंद्रह"), 15),
    **dict.fromkeys(("ਵੀਹ", "बीस"), 20),
    **dict.fromkeys(("ਪੱਚੀ", "पच्चीस"), 25),
    **dict.fromkeys(("ਤੀਹ", "तीस"), 30),
    **dict.fromkeys(("ਚਾਲੀ", "चालीस"), 40),
    **dict.fromkeys(("ਪੰਜਾਹ", "पचास"), 50),
    **dict.fromkeys(("ਸੱਠ", "साठ"), 60),
    **dict.fromkeys(("ਸੱਤਰ", "सत्तर"), 70),
    **dict.fromkeys(("ਪੰਝੱਤਰ", "पचहत्तर"), 75),
    **dict.fromkeys(("ਅੱਸੀ", "अस्सी"), 80),
    **dict.fromkeys(("ਨੱਬੇ", "नब्बे"), 90),
}
HUNDRED = frozenset(("ਸੌ", "सौ"))
SCALES: dict[str, int] = {
    **dict.fromkeys(("ਹਜ਼ਾਰ", "ਹਜਾਰ", "हज़ार", "हजार"), 1_000),
    **dict.fromkeys(("ਲੱਖ", "ਲਖ", "लाख"), 100_000),
    **dict.fromkeys(("ਕਰੋੜ", "करोड़", "करोड़"), 10_000_000),
}
_LETTER = r"\wऀ-ॿ਀-੿"  # Indic vowel signs are not \w, so widen the edge
_WORD = "|".join(sorted((*VALUES, *HUNDRED, *SCALES), key=len, reverse=True))
_TOKEN = rf"(?:\d+|{_WORD})"
_RUN = re.compile(rf"(?<![{_LETTER}]){_TOKEN}(?:\s+{_TOKEN})*(?![{_LETTER}])")


def _value(tokens: list[str]) -> int:
    total = current = 0
    for tok in tokens:
        if tok in HUNDRED:
            current = max(current, 1) * 100
        elif tok in SCALES:
            total += max(current, 1) * SCALES[tok]
            current = 0
        else:
            current += int(tok) if tok.isdigit() else VALUES[tok]
    return total + current


def _replace(match: re.Match[str]) -> str:
    tokens = match.group(0).split()
    if all(t.isdigit() for t in tokens):
        return match.group(0)  # plain digits stay as they are ("8610", "5")
    return str(_value(tokens))


def spell_to_digits(text: str) -> str:
    """'ਅੱਠ ਹਜ਼ਾਰ ਛੇ ਸੌ ਦਸ' → '8610', '50 ਲੱਖ' → '5000000'; other text unchanged."""
    return _RUN.sub(_replace, text or "")
