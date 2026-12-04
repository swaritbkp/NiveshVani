"""Headers, rate limiting, origin allowlist, HMAC signing, SSRF guard and budgets."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.security import (
    GLOBAL_SPEND,
    SessionBudget,
    TokenBucketLimiter,
    build_csp,
    client_ip,
    origin_allowed,
    sign_payload,
    validate_webhook_target,
    verify_signature,
)
from tests.conftest import make_settings


def test_security_headers(client: TestClient) -> None:
    resp = client.get("/api/clients")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["cache-control"] == "no-store"
    assert "microphone=(self)" in resp.headers["permissions-policy"]
    assert "script-src 'self'" in resp.headers["content-security-policy"]
    assert "unsafe-inline" not in resp.headers["content-security-policy"]
    assert "x-request-id" in resp.headers
    page = client.get("/")
    assert page.status_code == 200
    assert "cache-control" not in page.headers or page.headers["cache-control"] != "no-store"


def test_csp_allows_same_host_websocket() -> None:
    csp = build_csp("demo.example.run.app")
    assert "wss://demo.example.run.app" in csp
    assert "frame-ancestors 'none'" in csp
    assert "wss://" not in build_csp("")


def test_token_bucket() -> None:
    limiter = TokenBucketLimiter(rate_per_min=60, burst=2, max_keys=2)
    assert limiter.allow("a") and limiter.allow("a")
    assert not limiter.allow("a")
    assert limiter.allow("b")
    assert limiter.allow("c")  # exceeding max_keys clears the table instead of growing forever
    limiter.reset()
    assert limiter.allow("a")


def test_api_rate_limit_returns_429(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import build_app

    settings = make_settings(monkeypatch, RATE_LIMIT_PER_MIN="1", RATE_LIMIT_BURST="2")
    with TestClient(build_app(settings)) as c:
        codes = [c.get("/api/config").status_code for _ in range(4)]
    assert codes[:2] == [200, 200]
    assert codes[-1] == 429


def test_client_ip_uses_rightmost_forwarded_hop() -> None:
    assert client_ip({"x-forwarded-for": "1.1.1.1, 2.2.2.2"}, "9.9.9.9") == "2.2.2.2"
    assert client_ip({}, "9.9.9.9") == "9.9.9.9"
    assert client_ip({}, None) == "unknown"


def test_origin_allowlist(settings) -> None:  # type: ignore[no-untyped-def]
    assert origin_allowed("http://localhost:8080", settings)
    assert origin_allowed("https://svc.run.app", settings, host="svc.run.app")
    assert not origin_allowed("https://evil.example", settings, host="svc.run.app")
    assert not origin_allowed(None, settings)


def test_hmac_sign_and_verify() -> None:
    ts = str(int(time.time()))
    sig = sign_payload("s3cret-s3cret-s3cret", ts, b"{}")
    assert sig.startswith("sha256=")
    assert verify_signature("s3cret-s3cret-s3cret", ts, b"{}", sig)
    assert not verify_signature("s3cret-s3cret-s3cret", ts, b"{ }", sig)
    assert not verify_signature("other-secret-value!!", ts, b"{}", sig)
    old = str(int(time.time()) - 3600)
    assert not verify_signature(
        "s3cret-s3cret-s3cret", old, b"{}", sign_payload("s3cret-s3cret-s3cret", old, b"{}")
    )
    assert not verify_signature("s3cret-s3cret-s3cret", "nan", b"{}", sig)


def test_ssrf_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    s = make_settings(monkeypatch, WEBHOOK_ALLOWED_HOSTS="crm.example.com,10.0.0.5")
    assert validate_webhook_target("http://127.0.0.1:8080/api/mock-crm/webhook", s)
    assert validate_webhook_target("https://crm.example.com/hook", s)
    for bad in (
        "ftp://crm.example.com/x",
        "https://user:pw@crm.example.com/x",
        "https://attacker.example/x",
        "http://crm.example.com/x",
        "https://10.0.0.5/x",
    ):
        with pytest.raises(ValueError):
            validate_webhook_target(bad, s)


def test_session_budget_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    s = make_settings(monkeypatch, MAX_SESSION_COST_INR="0.5", MAX_GLOBAL_COST_INR="1.0")
    budget = SessionBudget(s)
    assert budget.exceeded() is None
    delta = budget.add_usage(1000, 1000)
    assert delta == pytest.approx((1000 * 255 + 1000 * 1020) / 1e6)
    assert budget.exceeded() == "max_session_cost_inr"
    GLOBAL_SPEND.reset()
    GLOBAL_SPEND.add(2.0)
    fresh = SessionBudget(s)
    assert fresh.exceeded() == "max_global_cost_inr"
    budget.started -= 10_000
    assert budget.exceeded() == "max_session_seconds"


def test_settings_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    s = make_settings(monkeypatch, MOCK_LIVE="0", MAX_SESSION_SECONDS="0", SELF_BASE_URL="ftp://x")
    problems = " ".join(s.validate())
    assert "GOOGLE_CLOUD_PROJECT" in problems
    assert "WEBHOOK_SECRET" in problems
    assert "budget" in problems
    assert "SELF_BASE_URL" in problems
    assert (
        make_settings(
            monkeypatch,
            MOCK_LIVE="1",
            MAX_SESSION_SECONDS="720",
            SELF_BASE_URL="http://127.0.0.1:8080",
        ).validate()
        == []
    )


def test_bad_numeric_env_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    s = make_settings(
        monkeypatch, MAX_SESSION_COST_INR="lots", MAX_SESSION_SECONDS="soon", MOCK_LIVE="maybe"
    )
    assert s.max_session_cost_inr == 60.0
    assert s.max_session_seconds == 720
    assert s.search_remote_timeout_s == pytest.approx(1.25)
