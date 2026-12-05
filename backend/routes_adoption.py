"""Adoption routes: client-proof maths for the Client View (read-only, deterministic, no LLM)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from backend.client_proof import ClientProofRequest, client_proof
from backend.observability import METRICS

router = APIRouter(prefix="/api")


@router.post("/wealth/client-proof")
async def wealth_client_proof(req: ClientProofRequest) -> dict[str, Any]:
    """Cost of waiting and a market-dip stress test: no CRM write, no LLM, no client identity."""
    METRICS.inc("client_proof_total")
    return client_proof(req)
