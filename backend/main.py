"""FastAPI application: one hardened Cloud Run service (`nivesh-vaani`)."""

from __future__ import annotations

import mimetypes
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from backend import post_meeting as pm
from backend.branch_insights_adk import answer_question
from backend.config import FRONTEND_DIR, Settings, get_settings
from backend.crm_store import build_store
from backend.knowledge import KnowledgeService, RemoteSearch, vertex_remote
from backend.mock_crm_webhook import deliver
from backend.mock_crm_webhook import router as webhook_router
from backend.observability import METRICS, configure_logging, flush_logs, get_logger, request_id_var
from backend.schemas import ApproveRequest, EscalateRequest, InsightsRequest, PostMeetingRequest
from backend.security import GLOBAL_SPEND, SecurityHeadersMiddleware, TokenBucketLimiter, client_ip
from backend.ws_handler import (
    ACTIVE,
    EngineFactory,
    close_all,
    default_engine_factory,
    live_endpoint,
)

log = get_logger("main")


# Windows registries can map .js to text/plain, which module scripts reject under nosniff.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")


def create_app(
    settings: Settings | None = None,
    engine_factory: EngineFactory | None = None,
    http_client_factory: Callable[[], httpx.AsyncClient] | None = None,
    knowledge_remote: RemoteSearch | None = None,
) -> FastAPI:
    """Application factory (tests inject fakes; production uses env settings)."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging(settings.log_level)
        problems = settings.validate()
        log.info(
            "starting nivesh-vaani mock_live=%s store=%s problems=%s",
            settings.mock_live,
            app.state.store.backend_name,
            problems,
            extra={"event_type": "startup"},
        )
        yield
        closed = await close_all("server_shutdown")
        log.info("shutdown: closed %d live sessions", closed, extra={"event_type": "shutdown"})
        flush_logs()

    app = FastAPI(
        title="Nivesh Vaani",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
    app.state.store = build_store(settings)
    app.state.knowledge = KnowledgeService(
        settings, knowledge_remote if knowledge_remote is not None else vertex_remote(settings)
    )
    app.state.api_limiter = TokenBucketLimiter(
        settings.rate_limit_per_min, settings.rate_limit_burst
    )
    app.state.ws_limiter = TokenBucketLimiter(
        max(6, settings.rate_limit_per_min // 10), max(6, settings.rate_limit_burst // 4)
    )
    app.state.engine_factory = engine_factory or default_engine_factory(settings)
    app.state.http_client_factory = http_client_factory or (
        lambda: httpx.AsyncClient(follow_redirects=False)
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        trace = request.headers.get("x-cloud-trace-context", "").split("/")[0]
        rid = trace or uuid.uuid4().hex[:16]
        request_id_var.set(rid)
        if request.url.path.startswith("/api/"):
            ip = client_ip(
                {k.lower(): v for k, v in request.headers.items()},
                request.client.host if request.client else None,
            )
            if not app.state.api_limiter.allow(ip):
                METRICS.inc("rate_limited_total")
                return JSONResponse(
                    {"detail": "rate limit exceeded"}, status_code=429, headers={"Retry-After": "5"}
                )
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        METRICS.inc("http_requests_total", code=str(response.status_code))
        if request.url.path.startswith("/api/"):
            log.info(
                "%s %s %s",
                request.method,
                request.url.path,
                response.status_code,
                extra={
                    "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                    "event_type": "http",
                },
            )
        return response

    app.add_middleware(SecurityHeadersMiddleware)
    app.include_router(webhook_router)
    _register_routes(app)
    if FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app


def _register_routes(app: FastAPI) -> None:
    s: Settings = app.state.settings

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        checks: dict[str, Any] = {"config": not s.validate(), "config_problems": s.validate()}
        checks["knowledge"] = app.state.knowledge.ready
        checks["knowledge_engine"] = (
            "vertex_ai_search+local_bm25_fallback"
            if app.state.knowledge.remote
            else "local_bm25_fallback"
        )
        try:
            checks["crm_store"] = await app.state.store.ping()
        except Exception:
            checks["crm_store"] = False
        checks["crm_backend"] = app.state.store.backend_name
        ready = checks["config"] and checks["knowledge"] and checks["crm_store"]
        return JSONResponse(
            {"status": "ready" if ready else "not_ready", **checks},
            status_code=200 if ready else 503,
        )

    @app.get("/metrics")
    async def metrics(request: Request, format: str = "prometheus") -> Response:
        if s.metrics_token and request.headers.get("authorization") != f"Bearer {s.metrics_token}":
            raise HTTPException(401, "metrics token required")
        if format == "json":
            data = METRICS.as_json()
            data["gauges"]["active_ws_sessions"] = float(len(ACTIVE))
            data["global_estimated_cost_inr"] = round(GLOBAL_SPEND.total, 4)
            return JSONResponse(data)
        return PlainTextResponse(METRICS.as_prometheus(), media_type="text/plain; version=0.0.4")

    @app.websocket("/ws/live")
    async def ws_live(ws: WebSocket) -> None:
        await live_endpoint(ws)

    @app.get("/api/config")
    async def ui_config() -> dict[str, Any]:
        return {
            "mock_live": s.mock_live,
            "max_session_seconds": s.max_session_seconds,
            "max_session_cost_inr": s.max_session_cost_inr,
            "languages": ["pa", "hi-en"],
            "live_model": "mock-live" if s.mock_live else s.live_model,
        }

    @app.get("/api/clients")
    async def clients() -> list[dict[str, str]]:
        rows = await app.state.store.list_clients()
        return [
            {
                "client_id": c["client_id"],
                "display_name": c["display_name"],
                "city": c["city"],
                "preferred_language": c["preferred_language"],
            }
            for c in rows
        ]

    @app.post("/api/post-meeting")
    async def post_meeting(req: PostMeetingRequest) -> dict[str, Any]:
        highlights = await pm.llm_highlights(req, s)
        try:
            return await pm.build_draft(req, app.state.store, app.state.knowledge, s, highlights)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/post-meeting/approve")
    async def approve(req: ApproveRequest) -> dict[str, Any]:
        draft = pm.DRAFTS.get(req.draft_id)
        if draft is None:
            raise HTTPException(404, "draft not found or expired")
        key = req.idempotency_key or f"approve-{req.draft_id}"
        ack = await deliver(
            s, pm.webhook_payload(draft, req.approved_by), key, app.state.http_client_factory
        )
        return {"draft_id": req.draft_id, "idempotency_key": key, **ack}

    @app.post("/api/escalate")
    async def escalate(req: EscalateRequest) -> dict[str, Any]:
        task_id = await app.state.store.add_task(
            {
                "type": "branch_head_handoff",
                "client_id": req.client_id,
                "reason": req.reason,
                "product_requested": req.product_requested,
                "status": "open",
                "created_at": time.time(),
            }
        )
        return {"status": "escalated", "task_id": task_id}

    @app.post("/api/branch-insights")
    async def branch_insights(req: InsightsRequest) -> dict[str, Any]:
        return await answer_question(req.question, app.state.store, app.state.knowledge, s)

    @app.post("/api/demo/reset")
    async def demo_reset(request: Request) -> dict[str, str]:
        if s.demo_reset_token and request.headers.get("x-demo-token") != s.demo_reset_token:
            raise HTTPException(403, "demo reset token required")
        await app.state.store.reset()
        pm.DRAFTS.clear()
        return {"status": "reset"}

    @app.get("/api/eval/vertex-timeout-probe")
    async def vertex_timeout_probe(q: str = "FD hi theek hai") -> dict[str, Any]:
        if not s.enable_eval_hooks:
            raise HTTPException(404, "not found")
        import asyncio

        async def slow(_: str, __: int) -> list[dict[str, Any]]:
            await asyncio.sleep(10)
            return []

        probe = KnowledgeService(s, slow)
        return await probe.search(q[:200], "playbook")


app = create_app()
