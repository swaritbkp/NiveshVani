"""Operational endpoints: liveness, readiness with real component checks, metrics."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from backend.budget import GLOBAL_SPEND
from backend.config import Settings
from backend.observability import METRICS
from backend.ws_handler import ACTIVE

router = APIRouter()


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness: the process is serving."""
    return {"status": "ok"}


async def _crm_ok(request: Request) -> bool:
    try:
        return bool(await request.app.state.store.ping())
    except Exception:
        return False


def _live_config_ok(s: Settings) -> bool:
    """The Live connect config builds with this SDK (no network call, no cost)."""
    if s.mock_live:
        return True
    try:
        from backend.live_config import build_live_config

        build_live_config(s, "pa")
    except Exception:
        return False
    return True


@router.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    """Readiness: config, knowledge index, CRM store, Live config and credit headroom."""
    s: Settings = request.app.state.settings
    knowledge = request.app.state.knowledge
    problems = s.validate()
    checks: dict[str, Any] = {
        "config": not problems,
        "config_problems": problems,
        "knowledge": knowledge.ready,
        "knowledge_engine": "vertex_ai_search+local_bm25_fallback"
        if knowledge.remote
        else "local_bm25_fallback",
        "crm_store": await _crm_ok(request),
        "crm_backend": request.app.state.store.backend_name,
        "live_config": _live_config_ok(s),
        "daily_spend_inr": round(GLOBAL_SPEND.today, 4),
        "daily_budget_ok": GLOBAL_SPEND.today < s.max_daily_cost_inr,
    }
    keys = ("config", "knowledge", "crm_store", "live_config", "daily_budget_ok")
    ready = all(checks[k] for k in keys)
    return JSONResponse(
        {"status": "ready" if ready else "not_ready", **checks},
        status_code=200 if ready else 503,
    )


@router.get("/metrics")
async def metrics(request: Request, format: str = "prometheus") -> Response:
    """Prometheus text by default; `?format=json` for the dashboard and evals."""
    s: Settings = request.app.state.settings
    if s.metrics_token and request.headers.get("authorization") != f"Bearer {s.metrics_token}":
        raise HTTPException(401, "metrics token required")
    if format == "json":
        data = METRICS.as_json()
        data["gauges"]["active_ws_sessions"] = float(len(ACTIVE))
        data["global_estimated_cost_inr"] = round(GLOBAL_SPEND.total, 4)
        data["daily_estimated_cost_inr"] = round(GLOBAL_SPEND.today, 4)
        return JSONResponse(data)
    METRICS.gauge_add("active_ws_sessions", 0.0)  # always exported, even before a session
    return PlainTextResponse(METRICS.as_prometheus(), media_type="text/plain; version=0.0.4")
