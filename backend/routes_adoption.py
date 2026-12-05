"""Adoption routes: client-proof maths and the zero-PII walk-in intake (no LLM on either)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Path, Request

from backend.client_proof import ClientProofRequest, client_proof
from backend.observability import METRICS
from backend.session_xray import session_xray
from backend.tough_live import run_tough
from backend.walkin_intake import SAMPLE_SME, WalkInRequest, register_walkin

router = APIRouter(prefix="/api")


@router.post("/wealth/client-proof")
async def wealth_client_proof(req: ClientProofRequest) -> dict[str, Any]:
    """Cost of waiting and a market-dip stress test: no CRM write, no LLM, no client identity."""
    METRICS.inc("client_proof_total")
    return client_proof(req)


@router.get("/clients/walkin/sample")
async def walkin_sample() -> dict[str, Any]:
    """Synthetic SME prospect for the form's helper button (a label, never a real name)."""
    return dict(SAMPLE_SME)


@router.post("/clients/walkin")
async def walkin(req: WalkInRequest, request: Request) -> dict[str, Any]:
    """Register a walk-in in server memory, benchmark it, run the IC rules and pre-warm it."""
    state = request.app.state
    if not hasattr(state.store, "add_walkin"):
        raise HTTPException(503, "walk-in intake unavailable")
    result = await register_walkin(req, state.store, state.knowledge)
    if result is None:
        raise HTTPException(409, "walk-in list is full; reset the demo")
    METRICS.inc("walkin_total")
    return result


@router.get("/session/{session_id}/xray")
async def xray(
    request: Request, session_id: str = Path(pattern=r"^[A-Za-z0-9_-]{1,64}$")
) -> dict[str, Any]:
    """Counts-only telemetry for the Agent Loop drawer (no transcript, no names)."""
    from backend.ws_handler import ACTIVE  # live runtimes; imported late to keep startup light

    result = session_xray(session_id, ACTIVE, request.app.state.knowledge)
    if result is None:
        raise HTTPException(404, "session not found")
    return result


@router.post("/session/{session_id}/simulate-tough-utterance")
async def simulate_tough_utterance(
    session_id: str = Path(pattern=r"^[A-Za-z0-9_-]{1,64}$"),
) -> dict[str, Any]:
    """Fire the live session client's tough objection: cards, flags and a whisper, no audio."""
    from backend.ws_handler import ACTIVE  # live runtimes; imported late to keep startup light

    rt = next((r for r in ACTIVE if r.ctx.session_id == session_id), None)
    if rt is None:
        raise HTTPException(404, "no live session with that id")
    result = await run_tough(rt)
    if result.get("reason") == "no_tough_case":
        raise HTTPException(409, "the session client has no tough case (pick C002-C006)")
    return result
