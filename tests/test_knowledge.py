"""BM25 index, Vertex AI Search SLA, circuit breaker and local fallback."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from backend.knowledge import (
    BM25Index,
    CircuitBreaker,
    KnowledgeService,
    best_snippet,
    load_docs,
    tokenize,
    vertex_remote,
)


def test_docs_and_bm25() -> None:
    docs = load_docs()
    assert len(docs) == 13
    assert {d.category for d in docs} == {"factsheet", "playbook", "compliance"}
    index = BM25Index(docs)
    top = index.search("FD hi theek hai bharosa", "playbook", 1)
    assert top[0][0].doc_id == "pb_objection_fd"
    assert index.search("zzzz qqqq") == []
    assert "fd" in tokenize("FD hi theek hai!")
    assert best_snippet(top[0][0], "FD")


def test_circuit_breaker() -> None:
    cb = CircuitBreaker(threshold=2, cooldown_s=60)
    cb.record(ok=False)
    assert not cb.is_open
    cb.record(ok=False)
    assert cb.is_open
    cb.record(ok=True)
    assert not cb.is_open
    half = CircuitBreaker(threshold=1, cooldown_s=0)
    half.record(ok=False)
    assert not half.is_open  # cooldown elapsed: half-open, trial call allowed


async def test_local_when_not_configured(settings) -> None:  # type: ignore[no-untyped-def]
    svc = KnowledgeService(settings)
    assert vertex_remote(settings) is None
    assert svc.ready
    r = await svc.search("ELSS lock in")
    assert r["source_engine"] == "local_bm25_fallback"
    assert r["fallback_reason"] == "vertex_not_configured"


async def test_remote_success_and_category_filter(settings) -> None:  # type: ignore[no-untyped-def]
    async def remote(q: str, k: int) -> list[dict[str, Any]]:
        return [
            {"doc_id": "a", "title": "A", "category": "factsheet", "snippet": "x"},
            {"doc_id": "b", "title": "B", "category": "playbook", "snippet": "y"},
        ]

    r = await KnowledgeService(settings, remote).search("fd", "playbook")
    assert r["source_engine"] == "vertex_ai_search"
    assert r["doc_ids"] == ["b"]


async def test_timeout_falls_back_within_sla(settings) -> None:  # type: ignore[no-untyped-def]
    async def slow(q: str, k: int) -> list[dict[str, Any]]:
        await asyncio.sleep(5)
        return []

    r = await KnowledgeService(settings, slow).search("FD hi theek hai", "playbook")
    assert r["source_engine"] == "local_bm25_fallback"
    assert r["fallback_reason"] == "vertex_timeout"
    assert r["latency_ms"] < 1500
    assert r["citations"]


async def test_errors_open_the_breaker(settings) -> None:  # type: ignore[no-untyped-def]
    calls = 0

    async def broken(q: str, k: int) -> list[dict[str, Any]]:
        nonlocal calls
        calls += 1
        raise ConnectionError("vertex down")

    svc = KnowledgeService(settings, broken)
    reasons = [(await svc.search("sip"))["fallback_reason"] for _ in range(4)]
    assert reasons[:3] == ["vertex_error:ConnectionError"] * 3
    assert reasons[3] == "circuit_open"
    assert calls == 3


@pytest.mark.parametrize("category", ["", "compliance"])
async def test_local_category_fallback(settings, category: str) -> None:  # type: ignore[no-untyped-def]
    r = await KnowledgeService(settings).search("PMS escalation boundary", category)
    assert r["citations"]
