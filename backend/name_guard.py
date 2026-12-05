"""Hashed blocklist for real-world names that must never appear in prompts, cards or data.

The list is stored as truncated SHA-256 digests of lower-case words and word pairs, so the
repository itself never spells out a real bank, employer or person. `find_blocked` returns
the digests it matched (never the words), which is enough for a test or eval to fail.
"""

from __future__ import annotations

import hashlib
import itertools
import re

# sha256(word)[:16] for real banks, employers and people kept out of the product.
BLOCKED_DIGESTS = frozenset(
    {
        "d39c118729fe8767",
        "28bcb0f156653ecd",
        "764cadd8dea4765e",
        "b023b39c07dc15a7",
        "b1f7021cb83ba1b2",
        "8dcd18640a0ac016",
        "1c593f87a18c840c",
        "ead741f35e73e7b0",
        "3525bb5487763a8f",
        "aa432fad821d59a0",
        "8eb835fcc950eb2d",
        "4c455c64523730ab",
        "a07c0b324c59328c",
        "bb8a0842c6d8e1f9",
        "1244b3bff02ad090",
        "ab877737b6081bd1",
        "5528a266f145e52b",
        "4d748ebd71af03a7",
    }
)
_WORD = re.compile(r"[a-z]+")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:16]


def find_blocked(text: str) -> list[str]:
    """Digests of blocked words or word pairs found in `text` (empty when clean)."""
    words = _WORD.findall(text.lower())
    grams = {*words, *(f"{a} {b}" for a, b in itertools.pairwise(words))}
    return sorted({d for d in map(_digest, grams) if d in BLOCKED_DIGESTS})


def is_clean(text: str) -> bool:
    return not find_blocked(text)
