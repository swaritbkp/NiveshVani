"""The wealth knowledge corpus: front-matter parsing, section chunks, BM25 and query expansion.

The 26 core documents live in `data/knowledge_docs/*.md` and the synthetic factsheets and
older playbooks in `data/knowledge_docs/supplementary/`. Every document carries `doc_id`,
`category`, `sebi_mfd_scope`, `bilingual_keywords` and `wisdom_principles` (pipe-separated).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from backend.config import DATA_DIR

_TOKEN = re.compile(r"[a-z0-9ऀ-ॿ਀-੿]+")
_STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "is", "for", "hai", "ki", "ka", "da"}
_STOP |= {"di"}
CORE_CATEGORIES = ("wealth_truth", "product", "planning", "compliance", "playbook")
CATEGORIES = (*CORE_CATEGORIES, "factsheet")

# Deterministic bilingual expansion: any trigger token adds the expansion terms.
EXPANSIONS: tuple[tuple[frozenset[str], str], ...] = tuple(
    (frozenset(triggers.split()), terms)
    for triggers, terms in (
        ("padhai beti beta bachche education college school", "education goal child inflation"),
        ("fd fixed deposit byaaj", "fixed deposit dicgc slab real return liquidity"),
        ("bond ncd aaa debenture rating", "corporate bond credit rating aaa listed default"),
        ("sif long short specialised", "specialised investment fund sif 10 lakh long short"),
        ("pms portfolio management", "portfolio management service pms 50 lakh escalate"),
        ("aif accredited alternative", "alternative investment fund aif 1 crore accredited"),
        ("lic bima endowment policy surrender", "insurance endowment surrender paid up term"),
        ("switch tax kar stcg redeem", "switch stcg 20 exit load churning tax"),
        ("dar gir girna giravat crash fall darr", "market fall panic sip volatility drawdown"),
        ("nominee nomination waris", "nominee nomination folio registration"),
        ("ips review samiksha", "investment purpose statement review schedule drift bands"),
        ("benchmark portfolio", "benchmark allocation drift goals funded"),
        (
            "dukaan business karobar working capital mwp stp season",
            "business working capital ring fence stp liquid arbitrage mwp term creditors",
        ),
        ("nfo 10 rupay rupaye nav defence thematic sectoral", "nfo nav myth thematic satellite"),
        ("swp monthly income retire pension nikasi", "swp withdrawal rate buckets sequence"),
        ("loss ghaate barabar breakeven hold nikalunga", "disposition sunk cost anchoring"),
        ("bahut saare fund savings account idle", "sprawl overlap idle cash drag liquid"),
    )
)


def tokenize(text: str) -> list[str]:
    """Lower-cased Latin, Devanagari and Gurmukhi tokens without stop words."""
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def expand_query(query: str) -> tuple[str, list[str]]:
    """Append the deterministic bilingual expansions a query triggers."""
    tokens = set(tokenize(query))
    added = [terms for triggers, terms in EXPANSIONS if tokens & triggers]
    return (" ".join([query, *added]) if added else query), added


@dataclass
class Doc:
    """One document or one `## ` section chunk of a document."""

    doc_id: str
    title: str
    category: str
    text: str
    tokens: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    wisdom_principles: list[str] = field(default_factory=list)
    sebi_mfd_scope: str = ""
    section: str = ""


def _split(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---"):
        return {}, raw
    _, header, body = raw.split("---", 2)
    meta: dict[str, str] = {}
    for line in header.strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, body


def _parse(path: Path) -> Doc:
    meta, body = _split(path.read_text(encoding="utf-8"))
    doc = Doc(
        meta.get("doc_id", path.stem),
        meta.get("title", path.stem),
        meta.get("category", "general"),
        body.strip(),
        keywords=[k.strip() for k in meta.get("bilingual_keywords", "").split(",") if k.strip()],
        wisdom_principles=[
            w.strip() for w in meta.get("wisdom_principles", "").split("|") if w.strip()
        ],
        sebi_mfd_scope=meta.get("sebi_mfd_scope", ""),
    )
    doc.tokens = tokenize(f"{doc.title} {doc.title} {' '.join(doc.keywords)} {doc.text}")
    return doc


def load_docs(folder: Path | None = None, supplementary: bool = True) -> list[Doc]:
    """Whole documents: the core corpus first, then `supplementary/` (if present)."""
    root = folder or DATA_DIR / "knowledge_docs"
    paths = sorted(root.glob("*.md"))
    if supplementary:
        paths += sorted((root / "supplementary").glob("*.md"))
    return [_parse(p) for p in paths]


def chunk_sections(docs: list[Doc]) -> list[Doc]:
    """Split each document on `## ` headings; text before the first heading is "Overview"."""
    chunks: list[Doc] = []
    for doc in docs:
        parts = re.split(r"^## +(.+)$", doc.text, flags=re.MULTILINE)
        sections = [("Overview", parts[0]), *zip(parts[1::2], parts[2::2], strict=True)]
        for heading, text in sections:
            if len(text.strip()) < 20 and len(sections) > 1:
                continue
            chunk = Doc(
                doc.doc_id,
                doc.title,
                doc.category,
                text.strip(),
                keywords=doc.keywords,
                wisdom_principles=doc.wisdom_principles,
                sebi_mfd_scope=doc.sebi_mfd_scope,
                section=heading.strip(),
            )
            chunk.tokens = tokenize(
                f"{doc.title} {heading} {heading} {' '.join(doc.keywords)} {chunk.text}"
            )
            chunks.append(chunk)
    return chunks


class BM25Index:
    """Small Okapi BM25 implementation (no third-party dependency)."""

    def __init__(self, docs: list[Doc], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs = docs
        self.k1, self.b = k1, b
        self.avgdl = sum(len(d.tokens) for d in docs) / max(1, len(docs))
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d.tokens))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d.tokens) for d in docs]

    def search(self, query: str, category: str = "", top_k: int = 3) -> list[tuple[Doc, float]]:
        """Top documents (at most one chunk per doc_id) scoring above zero."""
        terms = tokenize(query)
        best: dict[str, tuple[Doc, float]] = {}
        for doc, tf in zip(self.docs, self.tf, strict=True):
            if category and doc.category != category:
                continue
            norm = self.k1 * (1 - self.b + self.b * len(doc.tokens) / self.avgdl)
            score = sum(
                self.idf.get(t, 0.0) * tf[t] * (self.k1 + 1) / (tf[t] + norm)
                for t in terms
                if t in tf
            )
            if score > 0 and score > best.get(doc.doc_id, (doc, 0.0))[1]:
                best[doc.doc_id] = (doc, score)
        return sorted(best.values(), key=lambda x: x[1], reverse=True)[:top_k]


def best_snippet(doc: Doc, query: str, width: int = 240) -> str:
    """Pick the sentence/line with the most query-term overlap."""
    terms = set(tokenize(query))
    lines = [ln.strip() for ln in re.split(r"\n+|(?<=[.!?])\s+", doc.text) if len(ln.strip()) > 20]
    if not lines:
        return doc.text[:width]
    best = max(lines, key=lambda ln: len(terms & set(tokenize(ln))))
    return best[:width]
