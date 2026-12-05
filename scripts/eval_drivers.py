"""Drivers for the eval suite: the same calls in-process (offline) or against a deployed URL."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Callable
from typing import Any

Events = list[dict[str, Any]]
Done = Callable[[Events], bool]


def label_match(key: str, labels: dict[str, str]) -> bool:
    return all(f'{k}="{v}"' in key for k, v in labels.items())


def counter_from(metrics: dict[str, Any], name: str, **labels: str) -> float:
    """Sum a counter's series whose labels include every given label."""
    series = metrics.get("counters", {}).get(name, {})
    return float(sum(v for k, v in series.items() if label_match(k, labels)))


class OfflineDriver:
    """In-process app with the mock engine; no network, no cloud."""

    name = "offline"
    offline = True

    def __init__(self) -> None:
        os.environ.update(MOCK_LIVE="1", USE_LOCAL_STORE="1", MOCK_SPEED="0", ENABLE_EVAL_HOOKS="1")
        os.environ.setdefault("LOG_LEVEL", "WARNING")
        # 20 scenarios open ~25 sockets back to back in-process; the per-IP WS bucket
        # (burst 10, +12/min) is a production guard, not something this suite tests.
        os.environ.setdefault("RATE_LIMIT_BURST", "400")
        from fastapi.testclient import TestClient

        from backend.config import get_settings
        from backend.main import create_app

        get_settings.cache_clear()
        holder: dict[str, Any] = {}

        def loopback() -> Any:  # the signed CRM webhook calls back into this same app
            import httpx

            transport = httpx.ASGITransport(app=holder["app"])
            return httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8080")

        holder["app"] = create_app(get_settings(), http_client_factory=loopback)
        self.client = TestClient(holder["app"])
        self.client.__enter__()  # run lifespan startup once for the whole suite

    def ws(self, params: dict[str, str], msgs: list[Any], done: Done, end: bool = True) -> Events:
        """Send `msgs`, then collect events until `done` (end=False drops the socket abruptly)."""
        query = "&".join(f"{k}={v}" for k, v in params.items())
        events: Events = []
        headers = {"origin": "http://testserver"}
        with self.client.websocket_connect(f"/ws/live?{query}", headers=headers) as ws:
            for m in msgs:
                ws.send_bytes(m) if isinstance(m, bytes) else ws.send_json(m)
            if not end:
                while not done(events):
                    msg = ws.receive()
                    if msg.get("text") is not None:
                        events.append(json.loads(msg["text"]))
                return events
            ws.send_json({"type": "end"})
            while True:
                msg = ws.receive()
                if msg.get("text") is None:  # coach audio frames are binary: not events
                    continue
                events.append(json.loads(msg["text"]))
                if events[-1]["type"] == "session_end":
                    return events

    def get(self, path: str) -> dict[str, Any]:
        return self.client.get(path).json()

    def post(
        self, path: str, body: Any, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, Any]]:
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        hdrs = {"content-type": "application/json", **(headers or {})}
        resp = self.client.post(path, content=raw, headers=hdrs)
        return resp.status_code, resp.json()

    def counter(self, name: str, **labels: str) -> float:
        return counter_from(self.get("/metrics?format=json"), name, **labels)

    def fetch(self, path: str) -> tuple[int, dict[str, str], str]:
        """Raw GET (status, lower-cased headers, body text) for non-JSON pages."""
        resp = self.client.get(path)
        return resp.status_code, {k.lower(): v for k, v in resp.headers.items()}, resp.text


class RemoteDriver:
    """Deployed service over HTTPS/WSS (live Gemini is non-deterministic: generous timeouts)."""

    name = "remote"
    offline = False

    def __init__(self, base_url: str, timeout_s: float = 20.0) -> None:
        import httpx

        self.base = base_url.rstrip("/")
        self.http = httpx.Client(base_url=self.base, timeout=30)
        self.timeout_s = timeout_s
        token = os.getenv("METRICS_TOKEN", "")
        self.metrics_headers = {"authorization": f"Bearer {token}"} if token else {}

    def ws(self, params: dict[str, str], msgs: list[Any], done: Done, end: bool = True) -> Events:
        return asyncio.run(self._ws(params, msgs, done, end))

    async def _ws(self, params: dict[str, str], msgs: list[Any], done: Done, end: bool) -> Events:
        import websockets

        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = self.base.replace("http", "ws", 1) + "/ws/live?" + query
        events: Events = []
        async with websockets.connect(url, origin=self.base, max_size=2**22) as ws:
            for m in msgs:
                await ws.send(m if isinstance(m, bytes) else json.dumps(m))
                await asyncio.sleep(1.5)
            deadline = time.monotonic() + self.timeout_s
            while time.monotonic() < deadline and not done(events):
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=deadline - time.monotonic())
                except TimeoutError:
                    break
                if isinstance(raw, str):
                    events.append(json.loads(raw))
            if end:
                await ws.send(json.dumps({"type": "end"}))
        return events

    def get(self, path: str) -> dict[str, Any]:
        headers = self.metrics_headers if path.startswith("/metrics") else {}
        return self.http.get(path, headers=headers).json()

    def post(
        self, path: str, body: Any, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, Any]]:
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        hdrs = {"content-type": "application/json", **(headers or {})}
        resp = self.http.post(path, content=raw, headers=hdrs)
        return resp.status_code, resp.json()

    def counter(self, name: str, **labels: str) -> float:
        return counter_from(self.get("/metrics?format=json"), name, **labels)

    def fetch(self, path: str) -> tuple[int, dict[str, str], str]:
        resp = self.http.get(path)
        return resp.status_code, {k.lower(): v for k, v in resp.headers.items()}, resp.text
