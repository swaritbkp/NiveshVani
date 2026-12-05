"""HTTP hardening, transport controls and the GCP credit-protection layer."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.budget import GLOBAL_SPEND, IST, SessionBudget, ist_day
from backend.config import Settings

__all__ = ["GLOBAL_SPEND", "IST", "SessionBudget", "ist_day"]

PERMISSIONS_POLICY = (
    "microphone=(self), camera=(), geolocation=(), payment=(), usb=(), "
    "interest-cohort=(), display-capture=()"
)


def build_csp(host: str) -> str:
    """Strict CSP: no inline script/eval; WebSocket and AudioWorklet from self only."""
    ws_sources = f" wss://{host} ws://{host}" if host else ""
    return (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        f"media-src 'self' blob:; connect-src 'self'{ws_sources}; worker-src 'self' blob:; "
        "manifest-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; "
        "form-action 'self'; frame-ancestors 'none'"
    )


class SecurityHeadersMiddleware:
    """Pure ASGI middleware adding security headers to every HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope.get("path", "")
        host = ""
        for key, value in scope.get("headers", []):
            if key == b"host":
                host = value.decode("latin-1")

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                extra = {
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"strict-origin-when-cross-origin",
                    b"permissions-policy": PERMISSIONS_POLICY.encode(),
                    b"content-security-policy": build_csp(host).encode(),
                    b"cross-origin-opener-policy": b"same-origin",
                }
                if path.startswith("/api/") or path == "/metrics":
                    extra[b"cache-control"] = b"no-store"
                existing = {k.lower() for k, _ in headers}
                headers += [(k, v) for k, v in extra.items() if k not in existing]
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)


@dataclass
class _Bucket:
    tokens: float
    updated: float


class TokenBucketLimiter:
    """Per-key token bucket (keys are client IPs)."""

    def __init__(self, rate_per_min: int, burst: int, max_keys: int = 10_000) -> None:
        self.rate = rate_per_min / 60.0
        self.burst = float(burst)
        self.max_keys = max_keys
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, cost: float = 1.0) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                if len(self._buckets) >= self.max_keys:
                    # Evict the least recently created key, never everyone's buckets.
                    self._buckets.pop(next(iter(self._buckets)))
                bucket = self._buckets[key] = _Bucket(self.burst, now)
            bucket.tokens = min(self.burst, bucket.tokens + (now - bucket.updated) * self.rate)
            bucket.updated = now
            if bucket.tokens >= cost:
                bucket.tokens -= cost
                return True
            return False

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


def client_ip(headers: dict[str, str], fallback: str | None) -> str:
    """Client IP for rate limiting.

    Cloud Run's front end appends the caller's address as the last
    X-Forwarded-For hop, so the rightmost entry is the hardest to spoof.
    """
    forwarded = headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return fallback or "unknown"


def origin_allowed(origin: str | None, settings: Settings, host: str | None = None) -> bool:
    """WebSocket Origin allowlist; same-origin is always accepted."""
    if not origin:
        return False
    if origin.rstrip("/") in {o.rstrip("/") for o in settings.allowed_origins}:
        return True
    parsed = urlparse(origin)
    return bool(host) and parsed.netloc == host and parsed.scheme in {"http", "https"}


def sign_payload(secret: str, timestamp: str, body: bytes) -> str:
    """HMAC-SHA256 over `timestamp.body`, hex encoded with a `sha256=` prefix."""
    mac = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


MAX_FUTURE_SKEW_S = 5


def timestamp_problem(timestamp: str, tolerance_s: int = 300, now: float | None = None) -> str:
    """Replay window check: '' when fresh, else 'malformed', 'expired' or 'future'."""
    try:
        sent = int(timestamp)
    except (TypeError, ValueError):
        return "malformed"
    age = (time.time() if now is None else now) - sent
    if age > tolerance_s:
        return "expired"
    if age < -MAX_FUTURE_SKEW_S:
        return "future"
    return ""


def verify_signature(
    secret: str, timestamp: str, body: bytes, signature: str, tolerance_s: int = 300
) -> bool:
    """Constant-time HMAC check inside the replay window (future-dated stamps rejected)."""
    if timestamp_problem(timestamp, tolerance_s):
        return False
    return hmac.compare_digest(sign_payload(secret, timestamp, body), signature or "")


def validate_webhook_target(url: str, settings: Settings) -> str:
    """SSRF guard: only allowlisted hosts, no credentials, no stray private IPs."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("webhook scheme must be http(s)")
    if parsed.username or parsed.password:
        raise ValueError("webhook URL must not carry credentials")
    if parsed.netloc.lower() not in settings.webhook_hosts():
        raise ValueError(f"webhook host {parsed.netloc!r} is not allowlisted")
    host = parsed.hostname or ""
    local_names = {"localhost", "127.0.0.1", "testserver"}
    if parsed.scheme == "http" and host not in local_names:
        raise ValueError("plain http is only allowed for local development")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return url
    if (ip.is_private or ip.is_link_local or ip.is_reserved) and host not in local_names:
        raise ValueError("private network targets are blocked")
    return url
