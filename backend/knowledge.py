"""Product-playbook grounding: Vertex AI Search with a strict SLA and a local BM25 fallback."""

from __future__ import annotations

import asyncio
import math
import re
import time
from collections import Counter, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.config import DATA_DIR, Settings
from backend.observability import METRICS, get_logger
from backend.pii_vault import SessionVault, assert_zero_pii_outbound

log = get_logger("knowledge")
_TOKEN = re.compile(r"[a-z0-9ऀ-ॿ਀-੿]+")
_STOP = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "to",
    "in",
    "is",
    "for",
    "hai",
    "ki",
    "ka",
    "da",
    "di",
}

RemoteSearch = Callable[[str, int], Awaitable[list[dict[str, Any]]]]


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


@dataclass
class Doc:
    doc_id: str
    title: str
    category: str
    text: str
    tokens: list[str] = field(default_factory=list)


def load_docs(folder: Path | None = None) -> list[Doc]:
    """Parse the front-matter markdown factsheets and playbooks."""
    docs: list[Doc] = []
    for path in sorted((folder or DATA_DIR / "knowledge_docs").glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta: dict[str, str] = {}
        body = raw
        if raw.startswith("---"):
            _, header, body = raw.split("---", 2)
            for line in header.strip().splitlines():
                key, _, value = line.partition(":")
                meta[key.strip()] = value.strip()
        doc = Doc(
            meta.get("doc_id", path.stem),
            meta.get("title", path.stem),
            meta.get("category", "general"),
            body.strip(),
        )
        doc.tokens = tokenize(f"{doc.title} {doc.title} {doc.text}")
        docs.append(doc)
    return docs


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
        terms = tokenize(query)
        scored: list[tuple[Doc, float]] = []
        for doc, tf in zip(self.docs, self.tf, strict=True):
            if category and doc.category != category:
                continue
            norm = self.k1 * (1 - self.b + self.b * len(doc.tokens) / self.avgdl)
            score = sum(
                self.idf.get(t, 0.0) * tf[t] * (self.k1 + 1) / (tf[t] + norm)
                for t in terms
                if t in tf
            )
            if score > 0:
                scored.append((doc, score))
        return sorted(scored, key=lambda x: x[1], reverse=True)[:top_k]


def best_snippet(doc: Doc, query: str, width: int = 240) -> str:
    """Pick the sentence/line with the most query-term overlap."""
    terms = set(tokenize(query))
    lines = [ln.strip() for ln in re.split(r"\n+|(?<=[.!?])\s+", doc.text) if len(ln.strip()) > 20]
    if not lines:
        return doc.text[:width]
    best = max(lines, key=lambda ln: len(terms & set(tokenize(ln))))
    return best[:width]


class CircuitBreaker:
    """Time-windowed breaker: opens after `threshold` failures within `window_s`.

    While open, calls skip Vertex AI Search entirely (BM25 answers in milliseconds);
    after `cooldown_s` it half-opens and lets one trial call through.
    """

    def __init__(
        self, threshold: int = 3, cooldown_s: float = 30.0, window_s: float = 60.0
    ) -> None:
        self.threshold, self.cooldown_s, self.window_s = threshold, cooldown_s, window_s
        self._failures: deque[float] = deque()
        self.opened_at: float | None = None

    @property
    def failures(self) -> int:
        self._expire(time.monotonic())
        return len(self._failures)

    def _expire(self, now: float) -> None:
        while self._failures and now - self._failures[0] > self.window_s:
            self._failures.popleft()

    @property
    def is_open(self) -> bool:
        return self.opened_at is not None and time.monotonic() - self.opened_at < self.cooldown_s

    def record(self, ok: bool) -> None:
        now = time.monotonic()
        if ok:
            self._failures.clear()
            self.opened_at = None
            return
        self._failures.append(now)
        self._expire(now)
        if len(self._failures) >= self.threshold:
            if self.opened_at is None or now - self.opened_at >= self.cooldown_s:
                METRICS.inc("circuit_breaker_open_total", dependency="vertex_ai_search")
            self.opened_at = now


def vertex_remote(settings: Settings) -> RemoteSearch | None:
    """Build the Vertex AI Search caller, or None when not configured."""
    if settings.mock_live or not settings.vertex_search_serving_config:
        return None
    from google.cloud import discoveryengine_v1 as de  # pragma: no cover - needs GCP

    client = de.SearchServiceAsyncClient()  # pragma: no cover

    async def call(query: str, top_k: int) -> list[dict[str, Any]]:  # pragma: no cover
        request = de.SearchRequest(
            serving_config=settings.vertex_search_serving_config, query=query, page_size=top_k
        )
        pager = await client.search(request)
        hits: list[dict[str, Any]] = []
        for result in pager.results[:top_k]:
            data = dict(result.document.struct_data or {}) or dict(
                result.document.derived_struct_data or {}
            )
            hits.append(
                {
                    "doc_id": result.document.id,
                    "title": data.get("title", result.document.id),
                    "category": data.get("category", ""),
                    "snippet": str(data.get("text", data.get("snippets", "")))[:240],
                }
            )
        return hits

    return call  # pragma: no cover


class KnowledgeService:
    """search_product_playbook backend with SLA, circuit breaker and fallback."""

    def __init__(self, settings: Settings, remote: RemoteSearch | None = None) -> None:
        self.settings = settings
        self.docs = load_docs()
        self.index = BM25Index(self.docs)
        self.remote = remote
        self.breaker = CircuitBreaker()

    @property
    def ready(self) -> bool:
        return bool(self.docs) or self.remote is not None

    def local(self, query: str, category: str, top_k: int) -> list[dict[str, Any]]:
        hits = self.index.search(query, category, top_k) or self.index.search(query, "", top_k)
        return [
            {
                "doc_id": d.doc_id,
                "title": d.title,
                "category": d.category,
                "snippet": best_snippet(d, query),
                "score": round(s, 3),
            }
            for d, s in hits
        ]

    async def search(
        self, query: str, category: str = "", top_k: int = 3, vault: SessionVault | None = None
    ) -> dict[str, Any]:
        """Always returns {source_engine, latency_ms, citations, snippets, fallback_reason}.

        The query passes the Zero-PII firewall first, whichever engine answers it.
        """
        start = time.perf_counter_ns()
        query = assert_zero_pii_outbound(query, boundary="vertex_search", session_vault=vault)
        engine, reason, hits = "local_bm25_fallback", "vertex_not_configured", []
        if self.remote is not None and self.breaker.is_open:
            reason = "circuit_open"
        elif self.remote is not None:
            try:
                hits = await asyncio.wait_for(
                    self.remote(query, top_k), timeout=self.settings.search_remote_timeout_s
                )
                if category:
                    hits = [h for h in hits if h.get("category") in ("", category)] or hits
                self.breaker.record(ok=True)
                engine, reason = "vertex_ai_search", ""
            except TimeoutError:
                self.breaker.record(ok=False)
                reason = "vertex_timeout"
            except Exception as exc:
                self.breaker.record(ok=False)
                reason = f"vertex_error:{type(exc).__name__}"
        if engine != "vertex_ai_search":
            hits = self.local(query, category, top_k)
        latency_ms = round((time.perf_counter_ns() - start) / 1e6, 2)
        METRICS.inc("knowledge_backend_hits", engine=engine)
        if reason and reason != "vertex_not_configured":
            log.warning("knowledge fallback: %s", reason, extra={"engine": engine})
        return {
            "source_engine": engine,
            "latency_ms": latency_ms,
            "fallback_reason": reason,
            "citations": [f"{h['doc_id']}: {h['title']}" for h in hits],
            "snippets": [h["snippet"] for h in hits],
            "doc_ids": [h["doc_id"] for h in hits],
        }
