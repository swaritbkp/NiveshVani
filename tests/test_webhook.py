"""CRM webhook: HMAC verification, idempotency, payload validation, retries, SSRF."""

from __future__ import annotations

import json
import time

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.mock_crm_webhook import SIG_HEADER, TS_HEADER, canonical, deliver
from backend.security import sign_payload

PAYLOAD = {
    "draft_id": "D0123456789",
    "client_id": "C001",
    "meeting": {"goal": "Child education", "sip_amount_inr": 2500},
    "follow_up": {"due": "2026-12-11"},
    "approved_by": "Distributor (ARN-XXXXXX)",
}


def _headers(secret: str, body: bytes, key: str = "k-1") -> dict[str, str]:
    ts = str(int(time.time()))
    return {SIG_HEADER: sign_payload(secret, ts, body), TS_HEADER: ts, "Idempotency-Key": key}


def test_signed_delivery_and_replay(client: TestClient, settings) -> None:  # type: ignore[no-untyped-def]
    body = canonical(PAYLOAD)
    first = client.post(
        "/api/mock-crm/webhook", content=body, headers=_headers(settings.webhook_secret, body)
    )
    assert first.status_code == 200
    assert first.json()["signature_verified"] is True
    second = client.post(
        "/api/mock-crm/webhook", content=body, headers=_headers(settings.webhook_secret, body)
    )
    assert second.json()["idempotent_replay"] is True


def test_rejections(client: TestClient, settings) -> None:  # type: ignore[no-untyped-def]
    body = canonical(PAYLOAD)
    bad_sig = _headers("wrong-secret-wrong-secret", body)
    assert client.post("/api/mock-crm/webhook", content=body, headers=bad_sig).status_code == 401
    no_key = _headers(settings.webhook_secret, body)
    no_key.pop("Idempotency-Key")
    assert client.post("/api/mock-crm/webhook", content=body, headers=no_key).status_code == 400
    junk = json.dumps({"draft_id": "x"}).encode()
    assert (
        client.post(
            "/api/mock-crm/webhook", content=junk, headers=_headers(settings.webhook_secret, junk)
        ).status_code
        == 422
    )
    huge = b"x" * 40_000
    assert (
        client.post(
            "/api/mock-crm/webhook", content=huge, headers=_headers(settings.webhook_secret, huge)
        ).status_code
        == 413
    )


def _factory(handler):  # type: ignore[no-untyped-def]
    return lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_deliver_retries_5xx_then_succeeds(settings) -> None:  # type: ignore[no-untyped-def]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if len(seen) < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"status": "synced", "record_id": "L1"})

    ack = await deliver(settings, PAYLOAD, "idem-1", _factory(handler), backoff_s=0)
    assert ack["attempts"] == 3 and ack["status"] == "synced"
    assert seen[0].headers[SIG_HEADER].startswith("sha256=")
    assert seen[0].headers["Idempotency-Key"] == "idem-1"


async def test_deliver_gives_up(settings) -> None:  # type: ignore[no-untyped-def]
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(HTTPException) as exc:
        await deliver(settings, PAYLOAD, "idem-2", _factory(down), max_retries=1, backoff_s=0)
    assert exc.value.status_code == 502

    def rejected(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401)

    with pytest.raises(HTTPException, match="rejected"):
        await deliver(settings, PAYLOAD, "idem-3", _factory(rejected), backoff_s=0)


async def test_deliver_ssrf_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import make_settings

    s = make_settings(monkeypatch, SELF_BASE_URL="http://169.254.169.254")
    with pytest.raises(ValueError, match=r"private|http"):
        await deliver(s, PAYLOAD, "idem-4", _factory(lambda r: httpx.Response(200, json={})))
