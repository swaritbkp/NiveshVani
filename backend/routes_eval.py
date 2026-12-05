"""Eval-only fault-injection probes, mounted only when ENABLE_EVAL_HOOKS=1.

Each probe injects one failure into a throwaway object (never the live store or knowledge
service) and reports what the production code path did about it, so the 14-scenario eval
can prove fallbacks against a deployed service without breaking it.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.crm_store import LocalJsonStore, ResilientStore
from backend.knowledge import KnowledgeService
from backend.observability import METRICS
from backend.tools import SessionContext, run_tool

router = APIRouter(prefix="/api/eval")


def eval_guard(request: Request) -> Any:
    settings = request.app.state.settings
    if not settings.enable_eval_hooks:
        raise HTTPException(404, "not found")
    return settings


@router.get("/vertex-timeout-probe")
async def vertex_timeout_probe(request: Request, q: str = "FD hi theek hai") -> dict[str, Any]:
    """Vertex never answers: first calls time out to BM25, then the breaker opens."""
    s = eval_guard(request)

    async def slow(_: str, __: int) -> list[dict[str, Any]]:
        await asyncio.sleep(10)
        return []

    service = KnowledgeService(s, slow)
    calls = [await service.search(q[:200], "playbook") for _ in range(service.breaker.threshold)]
    tripped = await service.search(q[:200], "playbook")
    return {
        **calls[0],
        "timeouts": [c["fallback_reason"] for c in calls],
        "breaker_open": service.breaker.is_open,
        "after_open": {k: tripped[k] for k in ("source_engine", "latency_ms", "fallback_reason")},
    }


class _DownStore:
    """A primary store whose every call fails like an unreachable Firestore."""

    backend_name = "firestore"

    def __getattr__(self, name: str) -> Any:
        async def fail(*_: Any, **__: Any) -> Any:
            raise ConnectionError("firestore unavailable (injected)")

        return fail


@router.get("/firestore-down-probe")
async def firestore_down_probe(request: Request) -> dict[str, Any]:
    """Firestore is down: reads and writes must land on the local fallback."""
    eval_guard(request)
    before = METRICS.counter_value("crm_store_fallback_total", op="add_task")
    store = ResilientStore(_DownStore(), LocalJsonStore(), retries=2, base_s=0.01)
    client = await store.get_client("C001")
    task_id = await store.add_task({"type": "eval_probe", "client_id": "C001"})
    return {
        "client_found": bool(client),
        "task_id": task_id,
        "backend": store.backend_name,
        "fallback_writes": METRICS.counter_value("crm_store_fallback_total", op="add_task")
        - before,
    }


@router.get("/cross-client-probe")
async def cross_client_probe(request: Request) -> dict[str, Any]:
    """A session bound to C001 asks a tool for C002's record."""
    s = eval_guard(request)
    state = request.app.state
    ctx = SessionContext("eval", "C001", "pa", state.store, state.knowledge, s)
    leaked = await run_tool(ctx, "crm_get_client", {"client_id_or_name": "C002"})
    own = await run_tool(ctx, "crm_get_client", {"client_id_or_name": "C001"})
    return {
        "other_client": {k: leaked.get(k) for k in ("status", "message", "retryable")},
        "own_client_status": own.get("status"),
        "leaked_fields": sorted(k for k in leaked if k.startswith("display") or k == "city"),
    }
