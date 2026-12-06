"""The five Live-session tools, their declarations and the telemetry wrapper."""

from __future__ import annotations

import asyncio
import math
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from backend.canvas_session import on_tool
from backend.corpus import CATEGORIES
from backend.guardrails import sanitize_args, screen_tool_call
from backend.observability import METRICS, get_logger
from backend.pii_vault import PiiLeakError, assert_zero_pii_outbound, sanitize_for_external_api
from backend.prompt_cards import STAGES, card_id, register_hint
from backend.tool_context import (
    PII_FIELDS,
    SessionContext,
    ToolError,
    ToolResult,
    fmt_inr,
)
from backend.tool_schemas import FUNCTION_DECLARATIONS
from backend.wealth_ic_rules import archetype_of
from backend.wealth_tools import WEALTH_TOOLS

_DOC_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,39}")
log = get_logger("tools")
__all__ = [
    "FUNCTION_DECLARATIONS",
    "TOOLS",
    "SessionContext",
    "ToolError",
    "fmt_inr",
    "run_tool",
    "structured",
]


async def crm_get_client(ctx: SessionContext, client_id_or_name: str) -> ToolResult:
    client = await ctx.store.get_client(client_id_or_name)
    if client is None:
        raise ToolError("client not found")
    if client["client_id"] != ctx.client_id:
        raise ToolError("session isolation: another client's record is not accessible")
    ctx.vault.register_client(client)
    for key in PII_FIELDS:
        client.pop(key, None)
    client["register_hint"] = register_hint(archetype_of(client))  # how to speak, no PII
    summary = f"{client['display_name']} · {client['city']}"  # local action log only
    return sanitize_for_external_api(client, ctx.vault), ctx.store.backend_name, summary


async def search_product_playbook(
    ctx: SessionContext, query: str, category: str = ""
) -> ToolResult:
    if category and category not in CATEGORIES:
        category = ""
    result = await ctx.knowledge.search(query[:300], category, vault=ctx.vault)
    top = result["citations"][0] if result["citations"] else "no match"
    return result, result["source_engine"], top


def goal_sip(target_amount_inr: float, years: float, expected_cagr_pct: float) -> dict[str, Any]:
    """Monthly SIP (paid at the start of each month) needed to reach a target corpus."""
    if not 10_000 <= target_amount_inr <= 1_000_000_000:
        raise ToolError("target_amount_inr must be between ₹10,000 and ₹100 crore")
    if not 1 <= years <= 40:
        raise ToolError("years must be between 1 and 40")
    if not 1 <= expected_cagr_pct <= 18:
        raise ToolError("expected_cagr_pct must be between 1 and 18 (illustrative assumption)")
    months = round(years * 12)
    r = (1 + expected_cagr_pct / 100) ** (1 / 12) - 1
    factor = ((1 + r) ** months - 1) / r * (1 + r)
    monthly = target_amount_inr / factor
    return {
        "target_amount_inr": round(target_amount_inr),
        "years": years,
        "expected_cagr_pct": expected_cagr_pct,
        "monthly_sip_inr": round(monthly),
        "monthly_sip_rounded_inr": int(math.ceil(monthly / 100.0) * 100),
        "total_invested_inr": round(monthly * months),
        "note": "Illustrative calculation at an assumed return; returns are not guaranteed.",
    }


async def calc_goal_sip(
    ctx: SessionContext, target_amount_inr: float, years: float, expected_cagr_pct: float = 12.0
) -> ToolResult:
    result = goal_sip(float(target_amount_inr), float(years), float(expected_cagr_pct))
    goal = getattr(getattr(ctx, "canvas", None), "goal", None) or {}
    if _same_goal(goal, float(target_amount_inr), float(years)):
        # One number path: the benchmarked net gap after earmarked savings and running SIPs.
        result["net_gap_monthly_sip_inr"] = int(goal["additional_monthly_sip_inr"])
        result["funded_ratio_pct"] = goal.get("funded_ratio_pct")
    ctx.last_sip = result
    gap = result.get("net_gap_monthly_sip_inr")
    summary = (
        f"+₹{fmt_inr(gap)}/month net gap for {years:g}y ({result['funded_ratio_pct']:g}% funded)"
        if gap is not None
        else f"₹{fmt_inr(result['monthly_sip_rounded_inr'])}/month for {years:g}y"
    )
    return result, "python_deterministic", summary


def _same_goal(goal: dict[str, Any], target: float, years: float) -> bool:
    """The spoken goal is the benchmarked CRM goal (same today's cost, same horizon)."""
    if not goal or goal.get("additional_monthly_sip_inr") is None:
        return False
    cost = float(goal.get("today_cost_inr", 0) or 0)
    return abs(cost - target) <= 0.01 * cost and abs(float(goal.get("years", 0)) - years) < 0.5


def clip_words(text: str, limit: int) -> str:
    """`text` cut at a word boundary within `limit` chars, with "…" when cut (never mid-word)."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    head = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{head}…"


async def update_session_ui(
    ctx: SessionContext,
    spin_stage: str,
    need_found: str = "",
    objection_heard: str = "",
    suitability_flag: str = "",
    active_prompt_card: str = "",
    cite_doc_id: str = "",
) -> ToolResult:
    if spin_stage not in STAGES:
        raise ToolError(f"spin_stage must be one of {', '.join(STAGES)}")
    if cite_doc_id and not _DOC_ID.fullmatch(cite_doc_id):
        raise ToolError("cite_doc_id must be a corpus doc_id such as PB-OBJ-FD-01")
    state = {
        "spin_stage": spin_stage,
        "need_found": need_found[:120],
        "objection_heard": objection_heard[:120],
        "suitability_flag": suitability_flag[:120],
        "active_prompt_card": clip_words(active_prompt_card, 40) or spin_stage,
        "cite_doc_id": cite_doc_id,
    }
    pid = card_id(state["active_prompt_card"])  # free text maps to itself: never show it twice
    state["prompt_card_id"] = "" if pid == state["active_prompt_card"] else pid
    for stale in ("prompt_card_id", "cite_doc_id"):  # a new card never keeps the last card's IDs
        ctx.ui_state.pop(stale, None)
    ctx.ui_state.update({k: v for k, v in state.items() if v})
    await ctx.emit({"type": "ui_state", **ctx.ui_state})
    label = state["prompt_card_id"] or state["active_prompt_card"]
    return dict(ctx.ui_state), "websocket", f"stage → {spin_stage} · {label}"


async def escalate_to_branch_head(
    ctx: SessionContext, client_id: str, reason: str, product_requested: str = ""
) -> ToolResult:
    task = {
        "task_id": f"ESC-{uuid.uuid4().hex[:6].upper()}",
        "type": "branch_head_handoff",
        "client_id": ctx.client_id,
        "reason": reason[:300],
        "product_requested": product_requested[:120],
        "session_id": ctx.session_id,
        "created_at": time.time(),
        "status": "open",
    }
    await ctx.store.add_task(task)
    ctx.escalations.append(task)
    ctx.ui_state["suitability_flag"] = "Escalated to branch head"
    await ctx.emit({"type": "escalation", "task_id": task["task_id"], "reason": task["reason"]})
    return task, ctx.store.backend_name, f"hand-off {task['task_id']}"


TOOLS: dict[str, Callable[..., Awaitable[ToolResult]]] = {
    "crm_get_client": crm_get_client,
    "search_product_playbook": search_product_playbook,
    "calc_goal_sip": calc_goal_sip,
    "update_session_ui": update_session_ui,
    "escalate_to_branch_head": escalate_to_branch_head,
    **WEALTH_TOOLS,
}


def structured(
    payload: dict[str, Any], status: str, message: str, retryable: bool = False
) -> dict[str, Any]:
    """Never hand the Live model an empty payload (it can loop): always status/retryable/message."""
    body = dict(payload)
    if "status" in body:  # e.g. an escalation task's own "open" status
        body["record_status"] = body.pop("status")
    if status == "ok" and (not body or body.get("citations") == [] or body.get("results") == []):
        status = "no_results"
    return {**body, "status": status, "retryable": retryable, "message": message or status}


async def _invoke(ctx: SessionContext, name: str, args: dict[str, Any]) -> ToolResult:
    if name not in TOOLS:
        raise ToolError(f"unknown tool {name!r}")
    guard = screen_tool_call(args, ctx.client_id)
    if guard.blocked:
        rule = guard.rules[-1]
        METRICS.inc("guardrail_triggers_total", rule=rule)
        await ctx.emit({"type": "guardrail", "rule": rule, "blocked": True, "detail": guard.detail})
        raise ToolError(f"blocked by {rule} guardrail")
    return await asyncio.wait_for(TOOLS[name](ctx, **args), ctx.settings.tool_timeout_s)


def _to_model(ctx: SessionContext, payload: dict[str, Any]) -> dict[str, Any]:
    """Zero-PII firewall on the tool response the Live model will receive."""
    try:
        return assert_zero_pii_outbound(
            payload, boundary="live_tool_response", session_vault=ctx.vault
        )
    except PiiLeakError:
        return structured({}, "error", "response withheld by Zero-PII firewall")


async def run_tool(ctx: SessionContext, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Run one tool with sanitised args, guardrails and a hard timeout.

    Streams `{tool, latency_ms, source, status, summary}` to the UI action log and
    structured logs, and returns a structured payload for the model.
    """
    start = time.perf_counter_ns()
    source, status, summary, payload, retryable = "n/a", "ok", "", {}, False
    try:
        payload, source, summary = await _invoke(ctx, name, sanitize_args(args))
    except TimeoutError:
        status, retryable = "timeout", True
        summary = f"{name} exceeded {ctx.settings.tool_timeout_s:g}s"
        METRICS.inc("tool_errors_total", tool=name, kind="timeout")
    except (ToolError, TypeError) as exc:
        status, summary, payload = "error", str(exc)[:160], {"error": str(exc)[:160]}
        METRICS.inc("tool_errors_total", tool=name, kind="invalid")
    except Exception as exc:
        status, summary, retryable = "error", f"internal error: {type(exc).__name__}", True
        payload = {"error": summary}
        METRICS.inc("tool_errors_total", tool=name, kind="internal")
        log.exception("tool %s failed", name)
    payload = _to_model(ctx, structured(payload, status, summary, retryable))
    latency_ms = round((time.perf_counter_ns() - start) / 1e6, 2)
    entry = {
        "tool": name,
        "latency_ms": latency_ms,
        "source": source,
        "status": payload["status"],
        "summary": summary,
    }
    ctx.action_log.append(entry)
    METRICS.observe("tool_latency_ms", latency_ms, tool=name)
    log.info(
        "tool %s %s",
        name,
        entry["status"],
        extra={
            "tool": name,
            "latency_ms": latency_ms,
            "status": entry["status"],
            "event_type": "tool",
        },
    )
    await ctx.emit({"type": "action", **entry})
    await on_tool(ctx, name, args, payload)  # Moment Canvas: local UI only, no LLM call
    return payload
