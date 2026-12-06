"""JSON API used by the PWA: config, clients, post-meeting draft/approve, audit packet,
what-if, pre-warm, escalation, Branch Insights (ADK), demo reset and UI telemetry."""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from backend import post_meeting as pm
from backend.audit_packet import (
    PACKET_HEADERS,
    build_audit,
    now_iso,
    render_audit_packet,
)
from backend.branch_insights_adk import answer_question
from backend.client_summary import SUMMARY_HEADERS, render_client_summary
from backend.config import Settings
from backend.draft_pipeline import make_draft
from backend.fairness_views import (
    FAIRNESS_NOTE,
    TRUST_BANNER,
    commitment_fields,
    consent_of,
    whatsapp_variants,
)
from backend.mock_crm_webhook import deliver
from backend.observability import METRICS
from backend.pii_vault import AUDIT_SCOPE, SessionVault
from backend.prewarm_fastpath import PREWARM, prewarm_client
from backend.schemas import ApproveRequest, EscalateRequest, InsightsRequest, PostMeetingRequest
from backend.session_controls import ControlsRequest, apply_controls
from backend.tough_scenarios import tough_brief
from backend.what_if import WhatIfRequest, what_if

router = APIRouter(prefix="/api")


def _settings(request: Request) -> Settings:
    return request.app.state.settings


@router.get("/config")
async def ui_config(request: Request) -> dict[str, Any]:
    s = _settings(request)
    return {
        "mock_live": s.mock_live,
        "max_session_seconds": s.max_session_seconds,
        "max_session_cost_inr": s.max_session_cost_inr,
        "languages": ["pa", "hi-en"],
        "live_model": "mock-live" if s.mock_live else s.live_model,
        "vad": {
            "tuned": s.live_enable_vad_tuning,
            "start": s.vad_start_sensitivity,
            "end": s.vad_end_sensitivity,
            "silence_ms": s.vad_silence_duration_ms,
        },
        "guardrails": ["prompt_injection", "sebi_mfd_boundary", "cross_client", "dpdp_consent"],
        "distributor": {"arn": s.distributor_arn, "euin": s.distributor_euin},
        "fairness": {"trust_banner": TRUST_BANNER, "fairness_note": FAIRNESS_NOTE},
    }


@router.get("/clients")
async def clients(request: Request) -> list[dict[str, str]]:
    rows = await request.app.state.store.list_clients()
    keys = ("client_id", "display_name", "city", "preferred_language")
    return [{k: c[k] for k in keys} for c in rows]


@router.post("/post-meeting")
async def post_meeting(req: PostMeetingRequest, request: Request) -> dict[str, Any]:
    s, state = _settings(request), request.app.state
    vault = SessionVault()
    scope = AUDIT_SCOPE.set(vault)  # this draft's outbound checks only, not other sessions'
    record = await state.store.get_client(req.client_id)
    if record:
        vault.register_client(record)
    try:  # model calls run in parallel under deadlines (backend/draft_pipeline.py)
        draft = await make_draft(req, state.store, state.knowledge, s, vault)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    finally:
        AUDIT_SCOPE.reset(scope)
    draft["audit"] = build_audit(draft, req.session_id, dict(vault.outbound))
    draft["consent_status"], draft["consent_recorded_at_utc"] = consent_of(draft["audit"])
    draft["whatsapp_variants"] = whatsapp_variants(draft)  # critic-checked, copy-ready
    return draft


@router.post("/post-meeting/approve")
async def approve(req: ApproveRequest, request: Request) -> dict[str, Any]:
    draft = pm.DRAFTS.get(req.draft_id)
    if draft is None:
        raise HTTPException(404, "draft not found or expired")
    key = req.idempotency_key or f"approve-{req.draft_id}"
    payload = pm.webhook_payload(draft, req.approved_by)
    approved_at = draft.setdefault("approved_at_utc", now_iso())  # replays keep one receipt
    payload["meeting"]["audit"] = {**draft.get("audit", {}), "approved_at": approved_at}
    client = await request.app.state.store.get_client(draft["client_id"]) or {}
    receipt = commitment_fields(draft, client, approved_at)
    payload["meeting"].update(receipt)
    payload["meeting"]["closure_plan"] = draft.get("closure_plan")
    payload["meeting"]["specialist_audit"] = draft.get("specialist_audit")
    ack = await deliver(_settings(request), payload, key, request.app.state.http_client_factory)
    rid = receipt["commitment_receipt_id"]
    return {"draft_id": req.draft_id, "idempotency_key": key, "commitment_receipt_id": rid, **ack}


@router.get("/meetings/{record_id}/audit-packet", response_class=HTMLResponse)
async def audit_packet(
    request: Request, record_id: str = Path(pattern=r"^[A-Za-z0-9_-]{1,40}$")
) -> HTMLResponse:
    """Static, escaped compliance packet for one synced meeting (no PII, no raw audio)."""
    meetings = await request.app.state.store.list_meetings()
    record = next((m for m in meetings if m.get("meeting_id") == record_id), None)
    if record is None:
        raise HTTPException(404, "meeting not found")
    return HTMLResponse(render_audit_packet(record), headers=PACKET_HEADERS)


@router.get("/meetings/{record_id}/client-summary", response_class=HTMLResponse)
async def client_summary(
    request: Request,
    record_id: str = Path(pattern=r"^[A-Za-z0-9_-]{1,40}$"),
    lang: Literal["en_roman", "pa", "hi"] = "en_roman",
) -> HTMLResponse:
    """Client Take-Home Sheet: the agreed plan, fairness note and risk line (escaped, no PII)."""
    meetings = await request.app.state.store.list_meetings()
    record = next((m for m in meetings if m.get("meeting_id") == record_id), None)
    if record is None:
        raise HTTPException(404, "meeting not found")
    return HTMLResponse(render_client_summary(record, lang), headers=SUMMARY_HEADERS)


@router.post("/session/{session_id}/controls")
async def session_controls(
    req: ControlsRequest,
    session_id: str = Path(pattern=r"^[A-Za-z0-9_-]{6,64}$"),
) -> dict[str, Any]:
    """Intensity, whisper feedback and Quick-Capture chips; chips need the live session."""
    from backend.ws_handler import ACTIVE

    rt = next((r for r in ACTIVE if r.ctx.session_id == session_id), None)
    if req.capture and rt is None:
        raise HTTPException(409, "Quick-Capture needs the live session")
    ctx = rt.ctx if rt else SimpleNamespace(session_id=session_id, transcript=[])
    return await apply_controls(rt, ctx, req)


@router.post("/wealth/what-if")
async def wealth_what_if(req: WhatIfRequest) -> dict[str, Any]:
    """Slider math for the Client View: deterministic, read-only, no LLM and no CRM."""
    METRICS.inc("what_if_total")
    return what_if(req)


@router.post("/escalate")
async def escalate(req: EscalateRequest, request: Request) -> dict[str, Any]:
    task_id = await request.app.state.store.add_task(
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


@router.post("/branch-insights")
async def branch_insights(req: InsightsRequest, request: Request) -> dict[str, Any]:
    state = request.app.state
    return await answer_question(req.question, state.store, state.knowledge, _settings(request))


@router.post("/demo/reset")
async def demo_reset(request: Request) -> dict[str, str]:
    """Clear demo writes (meetings, tasks, idempotency keys, drafts); seed data stays."""
    s = _settings(request)
    if s.demo_reset_token and request.headers.get("x-demo-token") != s.demo_reset_token:
        raise HTTPException(401, "demo reset token required")
    await request.app.state.store.reset()
    pm.DRAFTS.clear()
    PREWARM.flush()
    return {"status": "reset"}


class PrewarmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_id: str = Field(pattern=r"^C\d{3}$")


@router.post("/session/prewarm")
async def prewarm(body: PrewarmRequest, request: Request) -> dict[str, Any]:
    """Warm CRM, benchmark, IC hygiene, ribbon and the knowledge index for one client."""
    state = request.app.state
    result = await prewarm_client(body.client_id, state.store, state.knowledge)
    if result is None:
        raise HTTPException(404, "unknown client")
    return tough_brief(result)


class UiTelemetry(BaseModel):
    """PII-free UI counters: only a fixed event name and state ever arrive here."""

    model_config = ConfigDict(extra="forbid")
    event: Literal["client_view_toggle", "latency_sample"]
    state: Literal["open", "close"] | None = None
    metric: Literal["net_rtt_ms", "barge_in_flush_ms"] | None = None
    value_ms: float | None = Field(default=None, ge=0, le=60_000)


@router.post("/ui/telemetry", status_code=204)
async def ui_telemetry(body: UiTelemetry) -> None:
    if body.event == "client_view_toggle" and body.state:
        METRICS.inc("client_view_toggles_total", state=body.state)
    elif body.event == "latency_sample" and body.metric and body.value_ms is not None:
        METRICS.observe(body.metric, round(body.value_ms, 2), side="browser")
