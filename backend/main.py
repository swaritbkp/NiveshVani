"""FastAPI application: one hardened Cloud Run service (`nivesh-vaani`)."""

from __future__ import annotations

import mimetypes
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import routes_adoption, routes_api, routes_eval, routes_eval_wealth, routes_ops
from backend.config import FRONTEND_DIR, Settings, get_settings
from backend.crm_store import build_store
from backend.knowledge import KnowledgeService, RemoteSearch, vertex_remote
from backend.mock_crm_webhook import router as webhook_router
from backend.observability import (
    METRICS,
    configure_logging,
    flush_logs,
    get_logger,
    request_id_var,
    trace_id_var,
)
from backend.security import SecurityHeadersMiddleware, TokenBucketLimiter, client_ip
from backend.walkin_intake import WalkInOverlayStore
from backend.ws_handler import (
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
    app.state.store = WalkInOverlayStore(build_store(settings))  # walk-ins: memory only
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
        trace = request.headers.get("x-cloud-trace-context", "").split("/")[0][:64]
        trace_id_var.set(trace)
        rid = uuid.uuid4().hex[:16]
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
    app.include_router(routes_ops.router)
    app.include_router(routes_api.router)
    app.include_router(routes_adoption.router)
    app.include_router(routes_eval.router)
    app.include_router(routes_eval_wealth.router)

    @app.websocket("/ws/live")
    async def ws_live(ws: WebSocket) -> None:
        await live_endpoint(ws)


app = create_app()
