"""The five Live-session tools, their declarations and the telemetry wrapper."""

from __future__ import annotations

import math
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from backend.config import Settings
from backend.crm_store import CrmStore
from backend.guardrails import screen_args
from backend.knowledge import KnowledgeService
from backend.observability import METRICS, get_logger
from backend.prompt_cards import STAGES

log = get_logger("tools")
Emit = Callable[[dict[str, Any]], Awaitable[None]]
ToolResult = tuple[dict[str, Any], str, str]

PII_FIELDS = ("phone_masked", "kyc_status")


def fmt_inr(amount: float) -> str:
    """Indian digit grouping: 1400000 -> '14,00,000'."""
    n = round(amount)
    sign, digits = ("-" if n < 0 else ""), str(abs(n))
    if len(digits) <= 3:
        return sign + digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return sign + ",".join([head, *groups]) + "," + tail


async def _noop_emit(_: dict[str, Any]) -> None:
    return None


@dataclass
class SessionContext:
    """Everything a tool may touch during one coached meeting."""

    session_id: str
    client_id: str
    language: str
    store: CrmStore
    knowledge: KnowledgeService
    settings: Settings
    emit: Emit = _noop_emit
    ui_state: dict[str, Any] = field(default_factory=lambda: {"spin_stage": "S"})
    transcript: list[dict[str, str]] = field(default_factory=list)
    escalations: list[dict[str, Any]] = field(default_factory=list)
    action_log: list[dict[str, Any]] = field(default_factory=list)
    last_sip: dict[str, Any] | None = None


class ToolError(ValueError):
    """Raised for invalid or disallowed tool calls."""


async def crm_get_client(ctx: SessionContext, client_id_or_name: str) -> ToolResult:
    client = await ctx.store.get_client(client_id_or_name)
    if client is None:
        raise ToolError("client not found")
    if client["client_id"] != ctx.client_id:
        raise ToolError("session isolation: another client's record is not accessible")
    for key in PII_FIELDS:
        client.pop(key, None)
    return client, ctx.store.backend_name, f"{client['display_name']} · {client['city']}"


async def search_product_playbook(
    ctx: SessionContext, query: str, category: str = ""
) -> ToolResult:
    if category not in ("", "factsheet", "playbook", "compliance"):
        category = ""
    result = await ctx.knowledge.search(query[:300], category)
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
    ctx.last_sip = result
    summary = f"₹{fmt_inr(result['monthly_sip_rounded_inr'])}/month for {years:g}y"
    return result, "python_deterministic", summary


async def update_session_ui(
    ctx: SessionContext,
    spin_stage: str,
    need_found: str = "",
    objection_heard: str = "",
    suitability_flag: str = "",
    active_prompt_card: str = "",
) -> ToolResult:
    if spin_stage not in STAGES:
        raise ToolError(f"spin_stage must be one of {', '.join(STAGES)}")
    state = {
        "spin_stage": spin_stage,
        "need_found": need_found[:120],
        "objection_heard": objection_heard[:120],
        "suitability_flag": suitability_flag[:120],
        "active_prompt_card": active_prompt_card[:40] or spin_stage,
    }
    ctx.ui_state.update({k: v for k, v in state.items() if v})
    await ctx.emit({"type": "ui_state", **ctx.ui_state})
    return dict(ctx.ui_state), "websocket", f"stage → {spin_stage}"


async def escalate_to_branch_head(
    ctx: SessionContext, client_id: str, reason: str, product_requested: str = ""
) -> ToolResult:
    if client_id != ctx.client_id:
        client_id = ctx.client_id
    task = {
        "task_id": f"ESC-{uuid.uuid4().hex[:6].upper()}",
        "type": "branch_head_handoff",
        "client_id": client_id,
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
}


def _fn(name: str, desc: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "description": desc,
        "parameters": {"type": "OBJECT", "properties": props, "required": required},
    }


_S = {"type": "STRING"}
_N = {"type": "NUMBER"}
FUNCTION_DECLARATIONS: list[dict[str, Any]] = [
    _fn(
        "crm_get_client",
        "Read the current client's CRM profile.",
        {"client_id_or_name": _S},
        ["client_id_or_name"],
    ),
    _fn(
        "search_product_playbook",
        "Grounded search over factsheets and objection playbooks.",
        {
            "query": _S,
            "category": {"type": "STRING", "enum": ["factsheet", "playbook", "compliance"]},
        },
        ["query"],
    ),
    _fn(
        "calc_goal_sip",
        "Exact monthly SIP for a goal. Never compute SIPs yourself.",
        {"target_amount_inr": _N, "years": _N, "expected_cagr_pct": _N},
        ["target_amount_inr", "years"],
    ),
    _fn(
        "update_session_ui",
        "Update the distributor's screen on every SPIN stage change.",
        {
            "spin_stage": {"type": "STRING", "enum": list(STAGES)},
            "need_found": _S,
            "objection_heard": _S,
            "suitability_flag": _S,
            "active_prompt_card": _S,
        },
        ["spin_stage"],
    ),
    _fn(
        "escalate_to_branch_head",
        "Hand off PMS, AIF, RIA/fee-based or out-of-scope requests.",
        {"client_id": _S, "reason": _S, "product_requested": _S},
        ["client_id", "reason"],
    ),
]


def structured(payload: dict[str, Any], status: str, message: str) -> dict[str, Any]:
    """Never hand the Live model an empty payload (it can loop): always status/retryable/message."""
    body = dict(payload)
    if "status" in body:  # e.g. an escalation task's own "open" status
        body["record_status"] = body.pop("status")
    if status == "ok" and (not body or body.get("citations") == [] or body.get("results") == []):
        status = "no_results"
    return {**body, "status": status, "retryable": False, "message": message or status}


async def run_tool(ctx: SessionContext, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Run one tool inside the timed telemetry wrapper.

    Streams `{tool, latency_ms, source, status, summary}` to the UI action log
    and structured logs, and returns the payload for the model.
    """
    start = time.perf_counter_ns()
    source, status, summary, payload = "n/a", "ok", "", {}
    try:
        if name not in TOOLS:
            raise ToolError(f"unknown tool {name!r}")
        guard = screen_args(args)
        if guard.blocked:
            METRICS.inc("guardrail_triggers_total", rule="prompt_injection")
            raise ToolError("blocked by prompt-injection guardrail")
        payload, source, summary = await TOOLS[name](ctx, **args)
    except (ToolError, TypeError) as exc:
        status, summary, payload = "error", str(exc)[:160], {"error": str(exc)[:160]}
    except Exception as exc:
        status, summary = "error", f"internal error: {type(exc).__name__}"
        payload = {"error": summary}
        log.exception("tool %s failed", name)
    payload = structured(payload, status, summary)
    status = payload["status"]
    latency_ms = round((time.perf_counter_ns() - start) / 1e6, 2)
    entry = {
        "tool": name,
        "latency_ms": latency_ms,
        "source": source,
        "status": status,
        "summary": summary,
    }
    ctx.action_log.append(entry)
    METRICS.observe("tool_latency_ms", latency_ms, tool=name)
    log.info(
        "tool %s %s",
        name,
        status,
        extra={"tool": name, "latency_ms": latency_ms, "status": status, "event_type": "tool"},
    )
    await ctx.emit({"type": "action", **entry})
    return payload
