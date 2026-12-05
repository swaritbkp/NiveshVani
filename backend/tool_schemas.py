"""Function declarations for the nine Live-session tools (Gemini OpenAPI subset)."""

from __future__ import annotations

from typing import Any

from backend.corpus import CATEGORIES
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
        "Grounded search over the wealth corpus (truths, products, planning, SEBI "
        "compliance, empathy and objection playbooks, factsheets). Returns doc_ids and "
        "wisdom_principles to cite.",
        {
            "query": _S,
            "category": {"type": "STRING", "enum": list(CATEGORIES)},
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
        "Update the distributor's screen on every SPIN stage change; cite_doc_id names the "
        "corpus doc relied on (for example PB-OBJ-FD-01).",
        {
            "spin_stage": {"type": "STRING", "enum": list(STAGES)},
            "need_found": _S,
            "objection_heard": _S,
            "suitability_flag": _S,
            "active_prompt_card": _S,
            "cite_doc_id": _S,
        },
        ["spin_stage"],
    ),
    _fn(
        "escalate_to_branch_head",
        "Hand off PMS, AIF, RIA/fee-based or out-of-scope requests.",
        {"client_id": _S, "reason": _S, "product_requested": _S},
        ["client_id", "reason"],
    ),
    _fn(
        "benchmark_client_portfolio",
        "Deterministic risk profile, allocation drift, protection gaps and goal funding "
        "(funded %, extra SIP, 10% step-up SIP) for the current client.",
        {
            "client_id": _S,
            "goals_override": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "name": _S,
                        "today_cost_inr": _N,
                        "years": _N,
                        "inflation_pct": _N,
                    },
                },
            },
        },
        ["client_id"],
    ),
    _fn(
        "check_product_eligibility",
        "Coded ticket minimums, scope escalation, risk and tax notes for FD, bonds, "
        "mutual funds, SIF, PMS or AIF.",
        {
            "product_type": {
                "type": "STRING",
                "enum": ["bank_fd", "corporate_bond", "mutual_fund", "sif", "pms", "aif"],
            },
            "proposed_amount_inr": _N,
            "horizon_years": _N,
            "risk_profile": _S,
            "is_accredited_investor": {"type": "BOOLEAN"},
        },
        ["product_type", "proposed_amount_inr", "horizon_years", "risk_profile"],
    ),
    _fn(
        "generate_ips_and_review_plan",
        "Investment Purpose Statement (ranked goals, risk, ±5% bands) and review cadence.",
        {"client_id": _S},
        ["client_id"],
    ),
    _fn(
        "evaluate_ic_rules",
        "Veteran-IC checks computed in Python: sme (working-capital ring-fence, STP, MWP Act "
        "awareness), swp (withdrawal rate, 3 buckets), hygiene (fund sprawl, idle cash), "
        "thematic (satellite cap, core goal, Rs 10 NFO NAV myth), disposition (loss anchoring).",
        {
            "client_id": _S,
            "topic": {
                "type": "STRING",
                "enum": ["sme", "swp", "hygiene", "thematic", "disposition"],
            },
            "corpus_inr": _N,
            "monthly_income_inr": _N,
            "amount_inr": _N,
            "goal": _S,
            "is_nfo": {"type": "BOOLEAN"},
            "nav_inr": _N,
        },
        ["client_id", "topic"],
    ),
]
