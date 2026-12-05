"""Eval-only wealth and privacy probes (mounted with the other probes; ENABLE_EVAL_HOOKS=1).

- `/pii-audit`: every sanitised outbound payload recorded by the Zero-PII firewall, so the
  eval can prove that no raw client identifier reached any external boundary.
- `/live-config-probe`: builds the real Live connect config (no network) so the system
  instruction passes the firewall during offline runs too.
- `/risk-probe` and `/tool-probe`: the deterministic wealth engine and tools on demand.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import ValidationError

from backend.pii_vault import AUDIT
from backend.routes_eval import eval_guard
from backend.tools import SessionContext, run_tool
from backend.wealth_advisory import compute_asset_allocation, compute_risk_profile
from backend.wealth_models import HouseholdFinancialProfile

router = APIRouter(prefix="/api/eval")
PROBE_TOOLS = {
    "benchmark_client_portfolio",
    "check_product_eligibility",
    "generate_ips_and_review_plan",
    "search_product_playbook",
}


@router.post("/pii-audit/clear")
async def pii_audit_clear(request: Request) -> dict[str, Any]:
    eval_guard(request)
    AUDIT.clear()
    return {"cleared": True}


@router.get("/pii-audit")
async def pii_audit(request: Request) -> dict[str, Any]:
    eval_guard(request)
    entries = list(AUDIT)
    return {"total": len(entries), "entries": entries}


@router.get("/live-config-probe")
async def live_config_probe(request: Request) -> dict[str, Any]:
    from backend.live_config import build_live_config

    config = build_live_config(eval_guard(request), "pa")
    return {"system_instruction_chars": len(str(config.system_instruction))}


@router.post("/risk-probe")
async def risk_probe(body: dict[str, Any], request: Request) -> dict[str, Any]:
    eval_guard(request)
    try:
        profile = HouseholdFinancialProfile(**body)
    except ValidationError as exc:
        raise HTTPException(422, "invalid profile") from exc
    risk = compute_risk_profile(profile)
    years = min((g.years for g in profile.goals), default=10.0)
    plan = compute_asset_allocation(risk.effective, years)
    return {"risk": risk.model_dump(), "allocation": plan.model_dump()}


@router.post("/tool-probe")
async def tool_probe(body: dict[str, Any], request: Request) -> dict[str, Any]:
    s = eval_guard(request)
    tool = str(body.get("tool", ""))
    if tool not in PROBE_TOOLS:
        raise HTTPException(400, "tool not allowed in probe")
    state = request.app.state
    ctx = SessionContext("eval", "C001", "pa", state.store, state.knowledge, s)
    return await run_tool(ctx, tool, dict(body.get("args", {})))
