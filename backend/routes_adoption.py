"""Adoption routes: client-proof maths and the zero-PII walk-in intake (no LLM on either)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.client_proof import ClientProofRequest, client_proof
from backend.observability import METRICS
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
