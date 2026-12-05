"""Function declarations for the five Live-session tools (Gemini OpenAPI subset)."""

from __future__ import annotations

from typing import Any

from backend.prompt_cards import STAGES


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
