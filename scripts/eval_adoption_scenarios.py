"""Eval scenarios 35–38: one goal everywhere, client proof, walk-ins, the NV commitment receipt.

Same contract as 31–34: public endpoints and the WebSocket. Probes that import a backend module
(the walk-in alias vault check, the critic over the WhatsApp variants) say so in their evidence.
s37 resets the demo, so it needs the reset token against a deployed service; it runs last but one.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from backend.adk_specialists import run_critic
from backend.pii_vault import SessionVault, sanitize_for_external_api
from backend.walkin_intake import WalkInRequest, build_walkin_record
from scripts.eval_data_audit import beat1_alignment
from scripts.eval_scenarios import Result, cue, of, params

GOAL = "Sat Sri Akal ji. Beti di padhai layi 5 saal baad 8 lakh chahide ne."
FD = "FD hi theek hai ji."
NV = re.compile(r"NV-[0-9A-F]{8}")
PACKET = re.compile(r"(\d+) outbound calls checked · (\d+) leaks detected")
PROOF = {
    "goal_amount_today_inr": 800_000,
    "years": 5,
    "inflation_pct": 8,
    "expected_cagr_pct": 12,
    "monthly_sip_inr": 5_000,
    "step_up_pct": 10,
}
XRAY_KEYS = {
    "turn_generation_id",
    "prewarm_hit",
    "fastpath_hits",
    "knowledge_engine",
    "outbound_api_calls_checked",
    "outbound_pii_leaks_detected",
    "copilot_mode",
    "estimated_cost_inr",
}
IDENTIFIERS = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b|\b[6-9]\d{9}\b|@[a-z]+\.")


def _fails(checks: dict[str, bool]) -> list[str]:
    return [k for k, ok in checks.items() if not ok]


def s35_one_goal_everywhere(d: Any) -> Result:
    checks: dict[str, bool] = {}
    align = beat1_alignment()
    checks["beat1_tts_label_crm"] = set(align.values()) == {(8.0, 5.0)}
    ev = d.ws(params(client_id="C001"), [cue(GOAL), cue(FD)], lambda e: False)
    cards = {c["card_type"]: c["client_safe_view"] for c in of(ev, "canvas_card")}
    bench = (cards.get("portfolio_benchmark") or {}).get("evaluation_trace") or {}
    drift = f"{bench.get('formula', '')} {bench.get('result', '')}"
    checks["drift_trace_no_fd"] = "Drift" in drift and "±5%" in drift and "FD" not in drift
    goal = cards.get("goal_math") or {}
    result = (goal.get("evaluation_trace") or {}).get("result", "")
    checks["goal_card_8L_5y"] = "₹11,75,462" in result and "5 years" in result
    wait = goal.get("cost_of_waiting") or {}
    checks["goal_card_waiting"] = wait.get("extra_monthly_sip_inr", 0) > 0
    return not _fails(checks), (
        f"beat [1] {align}; drift trace '{bench.get('result', '')[:60]}…'; goal card '{result}'; "
        f"waiting +₹{wait.get('extra_monthly_sip_inr')}/mo; failed {_fails(checks)}"
    )


def s36_client_proof(d: Any) -> Result:
    checks: dict[str, bool] = {}
    before = (d.counter("pii_outbound_checks_total"), d.counter("estimated_cost_inr_total"))
    code, out = d.post("/api/wealth/client-proof", PROOF)
    wait, dip = out.get("cost_of_waiting", {}), out.get("market_dip_stress_test", {})
    checks["waiting_delta"] = (
        code == 200
        and wait.get("inflation_adjusted_target_inr") == 1_175_462
        and wait.get("sip_after_delay_inr", 0) - wait.get("sip_start_now_inr", 0)
        == wait.get("extra_monthly_sip_inr", -1)
        > 0
    )
    checks["dip_glide_units"] = (
        dip.get("dip_trough_drawdown_pct", 0) < -15
        and dip.get("stress_corpus_inr", 0) < dip.get("steady_corpus_inr", 0)
        and dip.get("extra_units_bought_in_dip_pct", 0) > 0
        and dip.get("glide_path_protected_months") == 18
    )
    bad = [{"expected_cagr_pct": 14.5}, {"dip_pct": 50}, {"years": 0}, {"pan": "X"}]
    checks["422_bounds"] = all(
        d.post("/api/wealth/client-proof", {**PROOF, **b})[0] == 422 for b in bad
    )
    after = (d.counter("pii_outbound_checks_total"), d.counter("estimated_cost_inr_total"))
    text = json.dumps(out, ensure_ascii=False)
    checks["zero_llm_zero_pii"] = before == after and "Gurpreet" not in text
    checks["no_promise"] = "guarant" not in wait.get("line", "").lower()
    return not _fails(checks), (
        f"8L/5y: start now ₹{wait.get('sip_start_now_inr')} vs wait ₹"
        f"{wait.get('sip_after_delay_inr')} (+₹{wait.get('extra_monthly_sip_inr')}/mo); dip "
        f"steady ₹{dip.get('steady_corpus_inr')} vs stress ₹{dip.get('stress_corpus_inr')}, "
        f"trough {dip.get('dip_trough_drawdown_pct')}%, +{dip.get('extra_units_bought_in_dip_pct')}"
        f"% units, {dip.get('glide_path_protected_months')}-month glide; 4 bad bodies → 422; "
        f"outbound/cost counters unchanged {before == after}; failed {_fails(checks)}"
    )


def _packet(d: Any, record: str) -> tuple[int, int]:
    found = PACKET.search(d.fetch(f"/api/meetings/{record}/audit-packet")[2])
    return (int(found.group(1)), int(found.group(2))) if found else (0, -1)


def s37_walkin_round_trip(d: Any) -> Result:
    checks: dict[str, bool] = {}
    sample = d.get("/api/clients/walkin/sample")
    code, made = d.post("/api/clients/walkin", sample)
    cid = str(made.get("client_id", ""))
    checks["walkin_created"] = code == 200 and re.fullmatch(r"C9\d\d", cid) is not None
    refused = [d.post("/api/clients/walkin", {**sample, k: "x"})[0] for k in ("pan", "phone")]
    checks["identity_fields_422"] = refused == [422, 422]
    warm = d.post("/api/session/prewarm", {"client_id": cid})[1]
    bench = made.get("benchmark_summary") or {}
    checks["prewarm_benchmark"] = bool(warm.get("cached")) and bool(
        bench.get("additional_monthly_sip_inr")
    )
    ev = d.ws(params(client_id=cid), [cue(GOAL), cue(FD)], lambda e: False)
    sid = (of(ev, "session") or [{}])[0].get("session_id", "")
    _, draft = d.post("/api/post-meeting", {"client_id": cid, "session_id": sid})
    _, ack = d.post("/api/post-meeting/approve", {"draft_id": draft.get("draft_id", "")})
    checked, leaks = _packet(d, str(ack.get("record_id", "x")))
    vault = SessionVault()
    vault.register_client(build_walkin_record(WalkInRequest(**sample), cid))
    alias = sample["display_alias"]
    out = json.dumps(sanitize_for_external_api({"note": f"{alias} wants a plan"}, vault))
    checks["zero_alias_pii_leaks"] = (
        bool(of(ev, "canvas_card")) and checked > 0 and leaks == 0 and alias not in out
    )
    token = os.getenv("EVAL_DEMO_RESET_TOKEN", "")
    reset = d.post("/api/demo/reset", {}, {"x-demo-token": token} if token else None)[0]
    listed = [c.get("client_id") for c in d.get("/api/clients")]
    checks["reset_clears_walkin"] = reset == 200 and cid not in listed
    return not _fails(checks), (
        f"walk-in {cid} '{alias}' brief {made.get('walk_in_brief')}; pan/phone {refused}; "
        f"pre-warm cached {warm.get('cached')}; benchmark +₹"
        f"{bench.get('additional_monthly_sip_inr')}/mo; live mock run {len(of(ev, 'canvas_card'))}"
        f" cards; packet {checked} checked / {leaks} leaks; alias → CLIENT_REF (in-process vault);"
        f" reset {reset}; failed {_fails(checks)}"
    )


def s38_receipt_and_xray(d: Any) -> Result:
    checks: dict[str, bool] = {}
    ev = d.ws(params(client_id="C001"), [cue(GOAL), cue(FD)], lambda e: False)
    sid = (of(ev, "session") or [{}])[0].get("session_id", "")
    body = {"client_id": "C001", "session_id": sid, "sip_amount_inr": 5000}
    _, draft = d.post("/api/post-meeting", {**body, "goal": "Daughter's <b>education</b>"})
    _, ack = d.post("/api/post-meeting/approve", {"draft_id": draft.get("draft_id", "")})
    code, record = str(ack.get("commitment_receipt_id", "")), str(ack.get("record_id", "x"))
    paths = [f"/api/meetings/{record}/client-summary?lang={x}" for x in ("en_roman", "pa", "hi")]
    pages = [d.fetch(p) for p in [*paths, f"/api/meetings/{record}/audit-packet"]]
    checks["receipt_matches_4_pages"] = bool(NV.fullmatch(code)) and all(
        s == 200 and NV.findall(t) == [code] for s, _, t in pages
    )
    checks["csp_no_store_escaped"] = all(
        h.get("cache-control") == "no-store"
        and "default-src 'none'" in h.get("content-security-policy", "")
        and "<b>education" not in t
        and "<script" not in t
        for _, h, t in pages
    )
    variants = draft.get("whatsapp_variants") or {}
    verdicts = [run_critic({k: v}, SessionVault()) for k, v in variants.items()]
    checks["whatsapp_variants_critic"] = len(verdicts) == 3 and all(
        v.fairness_passed and v.revisions_made == 0 for v in verdicts
    )
    xray = d.get(f"/api/session/{sid}/xray")
    checked, leaks = _packet(d, record)
    xray_text = json.dumps(xray, ensure_ascii=False)
    checks["xray_accurate_non_pii"] = (
        set(xray) >= XRAY_KEYS
        and 0 < xray.get("outbound_api_calls_checked", 0) <= checked
        and checked - xray.get("outbound_api_calls_checked", 0) <= 4  # + drafting boundaries
        and xray.get("outbound_pii_leaks_detected") == leaks == 0
        and "Gurpreet" not in xray_text
        and not IDENTIFIERS.search(xray_text)
    )
    return not _fails(checks), (
        f"receipt {code} on take-home en_roman/pa/hi and audit packet; CSP none, no-store, "
        f"markup escaped; WhatsApp variants {sorted(variants)} pass the critic with 0 revisions "
        f"(in-process); X-ray {xray.get('outbound_api_calls_checked')} checked / "
        f"{xray.get('outbound_pii_leaks_detected')} leaks live; packet {checked}/{leaks} adds "
        f"post-meeting drafting checks; engine "
        f"{xray.get('knowledge_engine')}, mode {xray.get('copilot_mode')}; failed {_fails(checks)}"
    )


ADOPTION_SCENARIOS = [
    ("Beat [1], CRM and cue label agree on 8L/5y; drift trace", s35_one_goal_everywhere),
    ("Client proof: cost of waiting, 20% dip test, bounds, no LLM", s36_client_proof),
    ("Walk-in intake: zero PII, pre-warm, live run, reset", s37_walkin_round_trip),
    ("NV receipt on take-home and audit packet; recap; X-ray", s38_receipt_and_xray),
]
