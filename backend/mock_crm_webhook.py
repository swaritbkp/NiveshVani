"""Mock CRM webhook: HMAC-signed, idempotent, SSRF-guarded delivery with retries."""

from __future__ import annotations

import asyncio
import json
import random
import time
import uuid
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import ValidationError

from backend.config import Settings
from backend.observability import METRICS, get_logger
from backend.schemas import WebhookPayload
from backend.security import (
    sign_payload,
    timestamp_problem,
    validate_webhook_target,
    verify_signature,
)

log = get_logger("crm_webhook")
router = APIRouter()
SIG_HEADER = "X-NiveshVaani-Signature"
TS_HEADER = "X-NiveshVaani-Timestamp"
_idem_lock = asyncio.Lock()
ClientFactory = Callable[[], httpx.AsyncClient]


def canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


async def deliver(
    settings: Settings,
    payload: dict[str, Any],
    idempotency_key: str,
    client_factory: ClientFactory,
    max_retries: int = 2,
    backoff_s: float = 0.2,
) -> dict[str, Any]:
    """POST the signed payload to the CRM webhook; retry 5xx with exponential backoff."""
    url = validate_webhook_target(f"{settings.self_base_url}/api/mock-crm/webhook", settings)
    body = canonical(payload)
    start = time.perf_counter_ns()
    last_error = ""
    async with client_factory() as client:
        for attempt in range(max_retries + 1):
            ts = str(int(time.time()))
            headers = {
                "Content-Type": "application/json",
                SIG_HEADER: sign_payload(settings.webhook_secret, ts, body),
                TS_HEADER: ts,
                "Idempotency-Key": idempotency_key,
            }
            try:
                resp = await client.post(
                    url, content=body, headers=headers, timeout=settings.webhook_timeout_s
                )
            except httpx.HTTPError as exc:
                last_error = type(exc).__name__
            else:
                if resp.status_code < 500:
                    latency = round((time.perf_counter_ns() - start) / 1e6, 2)
                    METRICS.observe("tool_latency_ms", latency, tool="crm_webhook")
                    if resp.status_code >= 400:
                        raise HTTPException(502, f"CRM webhook rejected: {resp.status_code}")
                    return {**resp.json(), "webhook_latency_ms": latency, "attempts": attempt + 1}
                last_error = f"HTTP {resp.status_code}"
            if attempt < max_retries:  # bounded exponential backoff with full jitter
                METRICS.inc("webhook_retries_total")
                await asyncio.sleep(random.uniform(0, backoff_s * 2**attempt))  # noqa: S311
    METRICS.inc("webhook_failures_total")
    log.error(
        "dead letter: CRM webhook failed after %d attempts (%s)",
        max_retries + 1,
        last_error,
        extra={"event_type": "dead_letter", "error": last_error, "status": idempotency_key[:16]},
    )
    raise HTTPException(502, f"CRM webhook failed after retries: {last_error}")


@router.post("/api/mock-crm/webhook")
async def receive_webhook(
    request: Request,
    x_niveshvaani_signature: str = Header(default=""),
    x_niveshvaani_timestamp: str = Header(default=""),
    idempotency_key: str = Header(default=""),
) -> dict[str, Any]:
    """Verify the HMAC, then write the meeting and follow-up exactly once."""
    settings: Settings = request.app.state.settings
    body = await request.body()
    if len(body) > 32_768:
        raise HTTPException(413, "payload too large")
    stale = timestamp_problem(x_niveshvaani_timestamp)
    if stale:
        METRICS.inc("webhook_replay_rejected_total", reason=stale)
        raise HTTPException(401, f"timestamp {stale}: outside the 300 s replay window")
    if not verify_signature(
        settings.webhook_secret, x_niveshvaani_timestamp, body, x_niveshvaani_signature
    ):
        METRICS.inc("guardrail_triggers_total", rule="webhook_bad_signature")
        raise HTTPException(401, "invalid signature")
    if not idempotency_key or len(idempotency_key) > 64:
        raise HTTPException(400, "Idempotency-Key header required")
    try:
        payload = WebhookPayload.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(422, "invalid payload") from exc
    store = request.app.state.store
    async with _idem_lock:
        previous = await store.get_idempotent(idempotency_key, settings.idempotency_ttl_s)
        if previous is not None:
            METRICS.inc("webhook_idempotent_replays_total")
            return {**previous, "idempotent_replay": True}
        record_id = await store.add_meeting(
            {
                **payload.meeting,
                "client_id": payload.client_id,
                "draft_id": payload.draft_id,
                "approved_by": payload.approved_by,
                "source": "nivesh_vaani_live",
            }
        )
        task_id = await store.add_task(
            {
                **payload.follow_up,
                "client_id": payload.client_id,
                "type": "follow_up",
                "meeting_id": record_id,
            }
        )
        response = {
            "status": "synced",
            "record_id": record_id,
            "follow_up_task_id": task_id,
            "idempotent_replay": False,
            "signature_verified": True,
            "crm_backend": store.backend_name,
            "ack_id": uuid.uuid4().hex[:10],
        }
        await store.put_idempotent(idempotency_key, response)
    log.info("crm record synced", extra={"event_type": "crm_sync"})
    return response
