"""Wealth-corpus grounding: Vertex AI Search with a strict SLA and a local BM25 fallback.

Queries pass the Zero-PII firewall, get a deterministic bilingual expansion, and are
answered from section-level chunks; every hit carries its exact `doc_id` and the
document's `wisdom_principles` for the Action Log.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

from backend.config import Settings
from backend.corpus import (
    BM25Index,
    Doc,
    best_snippet,
    chunk_sections,
    expand_query,
    load_docs,
    tokenize,
)
from backend.observability import METRICS, get_logger
from backend.pii_vault import SessionVault, assert_zero_pii_outbound

log = get_logger("knowledge")
__all__ = [
    "BM25Index",
    "CircuitBreaker",
    "Doc",
    "KnowledgeService",
    "RemoteSearch",
    "best_snippet",
    "chunk_sections",
    "expand_query",
    "load_docs",
    "tokenize",
    "vertex_remote",
]

RemoteSearch = Callable[[str, int], Awaitable[list[dict[str, Any]]]]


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

    # grpc.aio channels bind to the loop they are built on. `create_app()` can run outside the
    # serving loop (module import), which fails with RuntimeError, so build the client lazily.
    clients: dict[int, Any] = {}  # pragma: no cover

    async def call(query: str, top_k: int) -> list[dict[str, Any]]:  # pragma: no cover
        loop_id = id(asyncio.get_running_loop())
        if loop_id not in clients:
            clients.clear()
            clients[loop_id] = de.SearchServiceAsyncClient()
        client = clients[loop_id]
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
        self.by_id = {d.doc_id: d for d in self.docs}
        self.index = BM25Index(chunk_sections(self.docs))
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
                "section": d.section,
                "snippet": best_snippet(d, query),
                "score": round(s, 3),
            }
            for d, s in hits
        ]

    async def _remote(self, query: str, category: str, top_k: int) -> tuple[list[Any], str]:
        if self.remote is None:
            return [], "vertex_not_configured"
        if self.breaker.is_open:
            return [], "circuit_open"
        try:
            hits = await asyncio.wait_for(
                self.remote(query, top_k), timeout=self.settings.search_remote_timeout_s
            )
        except TimeoutError:
            self.breaker.record(ok=False)
            return [], "vertex_timeout"
        except Exception as exc:
            self.breaker.record(ok=False)
            return [], f"vertex_error:{type(exc).__name__}"
        self.breaker.record(ok=True)
        if category:
            hits = [h for h in hits if h.get("category") in ("", category)] or hits
        return hits, ""

    def _principles(self, hits: list[dict[str, Any]]) -> list[str]:
        seen: list[str] = []
        for h in hits:
            doc = self.by_id.get(h["doc_id"])
            for p in doc.wisdom_principles if doc else h.get("wisdom_principles", []):
                if p not in seen:
                    seen.append(p)
        return seen[:5]

    async def search(
        self, query: str, category: str = "", top_k: int = 3, vault: SessionVault | None = None
    ) -> dict[str, Any]:
        """Always returns {source_engine, latency_ms, citations, doc_ids, snippets,
        wisdom_principles, expanded_terms, fallback_reason}.

        The query passes the Zero-PII firewall first, whichever engine answers it.
        """
        start = time.perf_counter_ns()
        query = assert_zero_pii_outbound(query, boundary="vertex_search", session_vault=vault)
        expanded, added = expand_query(query)
        hits, reason = await self._remote(expanded, category, top_k)
        engine = "local_bm25_fallback" if reason else "vertex_ai_search"
        if reason:
            hits = self.local(expanded, category, top_k)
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
            "sections": [h.get("section", "") for h in hits],
            "wisdom_principles": self._principles(hits),
            "expanded_terms": added,
        }
