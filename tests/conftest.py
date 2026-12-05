"""Shared fixtures: offline settings, app wired to its own webhook over ASGI, fake sockets."""

from __future__ import annotations

import os

os.environ.update(
    MOCK_LIVE="1",
    USE_LOCAL_STORE="1",
    MOCK_SPEED="0",
    ENABLE_EVAL_HOOKS="1",
    LOG_LEVEL="WARNING",
)
for _var in (
    "GOOGLE_CLOUD_PROJECT",
    "VERTEX_SEARCH_SERVING_CONFIG",
    "WEBHOOK_SECRET",
    "METRICS_TOKEN",
    "DEMO_RESET_TOKEN",
):
    os.environ.pop(_var, None)

from collections.abc import Iterator  # noqa: E402
from typing import Any  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketState  # noqa: E402

from backend import post_meeting  # noqa: E402
from backend.config import Settings, get_settings  # noqa: E402
from backend.crm_store import LocalJsonStore  # noqa: E402
from backend.knowledge import KnowledgeService  # noqa: E402
from backend.main import create_app  # noqa: E402
from backend.prewarm_fastpath import PREWARM  # noqa: E402
from backend.security import GLOBAL_SPEND, SessionBudget  # noqa: E402
from backend.session import SessionRuntime  # noqa: E402
from backend.tools import SessionContext  # noqa: E402

ORIGIN = {"origin": "http://testserver"}


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    get_settings.cache_clear()
    post_meeting.DRAFTS.clear()
    GLOBAL_SPEND.reset()
    PREWARM.flush()
    yield
    get_settings.cache_clear()


def make_settings(monkeypatch: pytest.MonkeyPatch, **env: str) -> Settings:
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture
def settings() -> Settings:
    return get_settings()


def build_app(settings: Settings, **kwargs: Any) -> Any:
    holder: dict[str, Any] = {}

    def factory() -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=holder["app"]), base_url="http://127.0.0.1:8080"
        )

    kwargs.setdefault("http_client_factory", factory)
    holder["app"] = create_app(settings, **kwargs)
    return holder["app"]


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(build_app(settings)) as test_client:
        yield test_client


class FakeWS:
    """Minimal stand-in for a Starlette WebSocket used by SessionRuntime."""

    def __init__(self) -> None:
        self.application_state = WebSocketState.CONNECTED
        self.events: list[dict[str, Any]] = []
        self.audio: list[bytes] = []
        self.closed_code: int | None = None

    async def send_json(self, data: dict[str, Any]) -> None:
        self.events.append(data)

    async def send_bytes(self, data: bytes) -> None:
        self.audio.append(data)

    async def close(self, code: int = 1000) -> None:
        self.closed_code = code

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e.get("type") == kind]


@pytest.fixture
def ctx(settings: Settings) -> SessionContext:
    return SessionContext(
        session_id="s1",
        client_id="C001",
        language="pa",
        store=LocalJsonStore(),
        knowledge=KnowledgeService(settings),
        settings=settings,
    )


@pytest.fixture
def runtime(ctx: SessionContext) -> tuple[SessionRuntime, FakeWS]:
    ws = FakeWS()
    rt = SessionRuntime(ws, ctx, SessionBudget(ctx.settings), consent=True)  # type: ignore[arg-type]
    return rt, ws


def next_event(ws: Any) -> dict[str, Any]:
    """Next JSON event from a TestClient WebSocket, skipping binary coach-audio frames."""
    while True:
        message = ws.receive()
        if message.get("type") == "websocket.close":
            ws._raise_on_close(message)
        if message.get("text") is not None:
            import json

            return json.loads(message["text"])
