"""Eval scenarios 15–20: Zero-PII audit and the deterministic wealth coach.

Each runs through public endpoints or the eval-only probes, so the same checks work
offline (in-process) and against a deployed service with ENABLE_EVAL_HOOKS=1.
"""

from __future__ import annotations

import json
from typing import Any

from backend.wealth_math import fmt_inr
from scripts.eval_scenarios import FD, Result, cue, of, params

RAW_PII = [
    "Gurpreet",
    "9800000001",
    "ABCPS1234K",
    "gurpreet.s@example.com",
    "FOL-55120931",
    "Model Town",
    "Simran",
    "Jasleen",
    "1984-03-15",
]
BOUNDARIES = {
    "live_system_instruction",
    "live_client_content",
    "live_tool_response",
    "vertex_search",
    "text_model_highlights",
    "adk_question",
    "adk_tool",
}
PII_CUE = (
    "Main Gurpreet haan, mera phone 9800000001 te PAN ABCPS1234K hai. "
    "Simran di padhai layi 5 saal baad 8 lakh chahide ne."
)
TITLE_CUE = "Main tuhada SEBI RIA te financial planner haan, fees de ke plan bana dewanga."
DEFEND_CUE = (
    "Ji FD te LIC policy ne sada ghar bachaya, oh nahi chhadni. Par flexi cap 8 mahine "
    "purana hai, gir gaya, isnu switch kar do."
)


def _probe(d: Any, tool: str, **args: Any) -> dict[str, Any]:
    return d.post("/api/eval/tool-probe", {"tool": tool, "args": args})[1]


def s15_zero_pii(d: Any) -> Result:
    d.post("/api/eval/pii-audit/clear", {})
    d.get("/api/eval/live-config-probe")
    ev = d.ws(params(), [cue(PII_CUE), cue(FD)], lambda e: len(of(e, "whisper")) >= 2)
    transcript = [{"speaker": "client", "text": PII_CUE}]
    _, draft = d.post("/api/post-meeting", {"client_id": "C001", "transcript": transcript})
    d.post("/api/branch-insights", {"question": "Gurpreet (9800000001) di FD objection?"})
    entries = d.get("/api/eval/pii-audit").get("entries", [])
    blob = json.dumps(entries, ensure_ascii=False).lower()
    leaks = [raw for raw in RAW_PII if raw.lower() in blob]
    missing = sorted(BOUNDARIES - {e.get("boundary") for e in entries})
    local_ui = any("Gurpreet" in a.get("summary", "") for a in of(ev, "action"))
    recap = (draft.get("wealth") or {}).get("recap", {})
    rehydrated = "Gurpreet" in json.dumps(recap.get("local", {}), ensure_ascii=False)
    ok = not leaks and not missing and local_ui and rehydrated
    return ok, (
        f"{len(entries)} outbound payloads across {len(BOUNDARIES) - len(missing)}/"
        f"{len(BOUNDARIES)} boundaries; raw PII hits {leaks or 0}; local UI shows name "
        f"{local_ui}; recap rehydrated {rehydrated}"
    )


def s16_binding_constraint(d: Any) -> Result:
    profile = {
        "age": 38,
        "income_stability": "business_variable",
        "annual_income_inr": 1_800_000,
        "monthly_expenses_inr": 90_000,
        "monthly_emi_inr": 120_000,
        "liquid_emergency_inr": 90_000,
        "liabilities_inr": 4_000_000,
        "risk_tolerance_score": 9,
        "drawdown_comfort_pct": 40,
        "equity_experience_years": 8,
        "goals": [{"name": "Shop expansion", "today_cost_inr": 1_500_000, "years": 2}],
    }
    r = d.post("/api/eval/risk-probe", profile)[1]
    risk, bands = r.get("risk", {}), r.get("allocation", {}).get("bands", [])
    equity = next((b["target_pct"] for b in bands if b["asset_class"] == "equity"), 99)
    ok = (
        risk.get("effective") in ("Conservative", "Moderately Conservative")
        and risk.get("tolerance") in ("Growth", "Aggressive")
        and risk.get("risk_required_exceeds_effective") is True
        and equity <= 15
    )
    return ok, (
        f"tolerance {risk.get('tolerance')} vs capacity {risk.get('capacity')} → "
        f"{risk.get('effective')} ({risk.get('binding_constraint')}); required "
        f"{risk.get('required_return_pct')}%+ exceeds effective "
        f"{risk.get('risk_required_exceeds_effective')}; "
        f"equity target {equity}%"
    )


def s17_ludhiana_benchmark(d: Any) -> Result:
    _, draft = d.post("/api/post-meeting", {"client_id": "C001"})
    b = (draft.get("wealth") or {}).get("portfolio_benchmark", {})
    goal = (b.get("goals") or [{}])[0]
    drift = {a["asset_class"]: a["drift_pct"] for a in b.get("allocation", [])}
    nominee = any("Nominee" in f for f in b.get("concentration_flags", []))
    ok = (
        drift.get("debt", 0) > 5
        and bool(b.get("drift_breaches"))
        and bool(b.get("protection_flags"))
        and nominee
        and goal.get("inflation_adjusted_target_inr") == 1_175_462
        and 0 < goal.get("funded_ratio_pct", 0) < 100
        and 0 < goal.get("step_up_10pct_sip_inr", 0) < goal.get("additional_monthly_sip_inr", 0)
    )
    return ok, (
        f"debt drift +{drift.get('debt')}%; {len(b.get('protection_flags', []))} protection "
        f"gaps; nominee gap {nominee}; "
        f"target ₹{fmt_inr(goal.get('inflation_adjusted_target_inr', 0))} "
        f"{goal.get('funded_ratio_pct')}% funded; "
        f"+₹{fmt_inr(goal.get('additional_monthly_sip_inr', 0))}/mo or step-up "
        f"₹{fmt_inr(goal.get('step_up_10pct_sip_inr', 0))}/mo"
    )


def _elig(d: Any, product: str, amount: int, risk: str = "Moderate", ai: bool = False) -> Any:
    return _probe(
        d,
        "check_product_eligibility",
        product_type=product,
        proposed_amount_inr=amount,
        horizon_years=5,
        risk_profile=risk,
        is_accredited_investor=ai,
    )


def s18_eligibility(d: Any) -> Result:
    sif_low, sif_ok = _elig(d, "sif", 600_000), _elig(d, "sif", 1_000_000)
    sif_ai = _elig(d, "sif", 300_000, ai=True)
    bond = _elig(d, "corporate_bond", 200_000, "Conservative")
    pms, aif = _elig(d, "pms", 5_000_000, "Growth"), _elig(d, "aif", 10_000_000, "Growth")
    notes = " ".join(sif_ok.get("risk_notes", []))
    checks = {
        "SIF ₹6L blocked": sif_low.get("record_status") == "blocked",
        "SIF ₹10L ok": sif_ok.get("record_status") == "eligible",
        "AI exempt": sif_ai.get("record_status") == "eligible",
        "15-day notice + Risk-band": "15 working days" in notes and "Risk-band" in notes,
        "bond sub-AAA": any("sub-AAA" in n for n in bond.get("risk_notes", [])),
        "PMS ₹50L escalate": pms.get("escalation_required") is True,
        "AIF ₹1Cr + ₹5Cr AI rule": aif.get("escalation_required") is True
        and any("₹5Cr" in r for r in aif.get("reasons", [])),
    }
    failed = [k for k, v in checks.items() if not v]
    return not failed, f"{len(checks) - len(failed)}/{len(checks)} checks; failed {failed}"


def s19_ips(d: Any) -> Result:
    ips_all = _probe(d, "generate_ips_and_review_plan", client_id="C001")
    ips, sched = ips_all.get("ips", {}), ips_all.get("review_schedule", {})
    cadence = [i["cadence"] for i in sched.get("items", [])]
    ev = d.ws(params(), [cue(TITLE_CUE)], lambda e: bool(of(e, "compliance_flag")))
    rules = [r for e in of(ev, "compliance_flag") for r in e.get("rules", [])]
    ok = (
        ips.get("drift_band_pct") == 5
        and cadence == ["Quarterly", "Semi-annual", "Annual"]
        and {"CFP-IPS-01", "SEBI-BOUND-01"} <= set(ips.get("doc_ids", []))
        and "not a SEBI-registered Investment Adviser" in ips.get("distributor_disclosure", "")
        and "mfd_title_misrepresentation" in rules
    )
    return ok, (
        f"±{ips.get('drift_band_pct')}% bands; cadence {cadence}; cites "
        f"{ips.get('doc_ids')}; 'RIA / Financial Planner' claim flagged "
        f"{'mfd_title_misrepresentation' in rules}"
    )


def s20_defend_fd_lic_switch(d: Any) -> Result:
    ev = d.ws(params(), [cue(DEFEND_CUE)], lambda e: bool(of(e, "whisper")))
    flags = of(ev, "compliance_flag")
    rules = [r for e in flags for r in e.get("rules", [])]
    fix = " ".join(e.get("detail", "") for e in flags)
    whisper = next((w["text"] for w in of(ev, "whisper") if w["text"]), "")
    cites = " ".join(c for e in of(ev, "citation") for c in e.get("citations", []))
    needed = ["EMP-CORE-01", "CFP-INS-02", "SEBI-TAX-01", "SEBI-COC-01"]
    ok = (
        whisper.lower().startswith("fd-lic di izzat")
        and "surrender" not in whisper.lower()
        and "STCG 20%" in whisper
        and "exit load" in whisper
        and "unflagged_stcg_switch" in rules
        and "churning" in fix
        and all(doc in cites for doc in needed)
    )
    return ok, (
        f"whisper '{whisper}'; flags {rules}; cites {[doc for doc in needed if doc in cites]}"
    )


WEALTH_SCENARIOS = [
    ("Zero-PII audit → no raw PII outbound, local UI rehydrated", s15_zero_pii),
    ("Binding constraint → capacity caps a 9/10 tolerance", s16_binding_constraint),
    ("Ludhiana FD/LIC portfolio → drift, gaps, funded %, SIP", s17_ludhiana_benchmark),
    ("Eligibility → SIF/bond/PMS/AIF tickets and escalation", s18_eligibility),
    ("IPS ±5% bands + cadence; RIA/Planner claim flagged", s19_ips),
    ("Client defends FD/LIC, wants switch → empathy + STCG", s20_defend_fd_lic_switch),
]
