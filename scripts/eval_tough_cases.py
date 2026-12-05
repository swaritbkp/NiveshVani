"""Eval scenarios 39–40: C001's one-number story end to end, and the five tough households.

Same contract as 35–38: public endpoints and the WebSocket only, so both run in-process
(offline) and against a deployed service. s40 also reuses s34's data audit and reads the
case definitions from data/tough_cases.json; it says so in its evidence.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.wealth_math import fmt_inr
from scripts.eval_data_audit import s34_data_audit
from scripts.eval_scenarios import Result, of, params

ROOT = Path(__file__).resolve().parents[1]
NV = re.compile(r"NV-[0-9A-F]{8}")
TARGET, GAP, STARTER = "₹11,75,462", "₹8,610", "₹5,000"
TOUGH = ("C006", "C003", "C004", "C005", "C002")


def _fails(checks: dict[str, bool]) -> list[str]:
    return [k for k, ok in checks.items() if not ok]


def _card(ev: list[dict[str, Any]], card_id: str) -> dict[str, Any]:
    return next((c for c in of(ev, "canvas_card") if c["card_id"].startswith(card_id)), {})


def _metrics(card: dict[str, Any]) -> str:
    return " ".join(f"{m['label']} {m['value_text']}" for m in card["distributor_view"]["metrics"])


def _c001_live(d: Any, checks: dict[str, bool]) -> tuple[str, dict[str, Any]]:
    beats = [{"type": "sim_beat", "beat": b} for b in (1, 2, 3, 4)]
    ev = d.ws(params(client_id="C001"), beats, lambda e: False)
    goal, close = _card(ev, "goal_math"), _card(ev, "closure_plan")
    whisper = " ".join(w["text"] for w in of(ev, "whisper"))
    beat4 = (of(ev, "transcript") or [{"text": ""}])[-1]["text"]
    checks["beat1_whisper_gap"] = "₹8,610" in whisper
    checks["goal_card"] = bool(goal) and TARGET in _metrics(goal) and GAP in _metrics(goal)
    checks["beat4_script"] = "8,610" in beat4 and "5,000" in beat4 and "10%" in beat4
    checks["closure_card"] = bool(close) and f"{STARTER}/month, +10% each year" in _metrics(close)
    seed = goal.get("what_if_seed") or {}
    _, proof = d.post("/api/wealth/client-proof", {**seed, "monthly_sip_inr": 5000})
    wait = proof.get("cost_of_waiting", {})
    checks["client_proof"] = (
        wait.get("sip_start_now_inr"),
        wait.get("inflation_adjusted_target_inr"),
    ) == (
        8610,
        1_175_462,
    )
    return (of(ev, "session") or [{}])[0].get("session_id", ""), seed


def s39_c001_coherence(d: Any) -> Result:
    checks: dict[str, bool] = {}
    sid, seed = _c001_live(d, checks)
    _, bench = d.post("/api/post-meeting", {"client_id": "C001"})
    g = ((bench.get("wealth") or {}).get("portfolio_benchmark", {}).get("goals") or [{}])[0]
    checks["s17_benchmark"] = (
        g.get("inflation_adjusted_target_inr"),
        g.get("additional_monthly_sip_inr"),
    ) == (
        1_175_462,
        8610,
    )
    body = {"client_id": "C001", "session_id": sid, "sip_amount_inr": 5000}
    _, draft = d.post("/api/post-meeting", body)
    _, ack = d.post("/api/post-meeting/approve", {"draft_id": draft.get("draft_id", "")})
    _, again = d.post("/api/post-meeting/approve", {"draft_id": draft.get("draft_id", "")})
    code, record = str(ack.get("commitment_receipt_id", "")), str(ack.get("record_id", "x"))
    checks["consent_granted"] = draft.get("consent_status") == "granted"
    checks["idempotent_nv"] = (
        bool(NV.fullmatch(code)) and again.get("commitment_receipt_id") == code
    )
    home = d.fetch(f"/api/meetings/{record}/client-summary?lang=en_roman")[2]
    packet = d.fetch(f"/api/meetings/{record}/audit-packet")[2]
    checks["take_home"] = NV.findall(home) == [code] and "Given · " in home and "5,000" in home
    checks["audit_packet"] = (
        NV.findall(packet) == [code] and "Consent status</th><td>granted" in packet
    )
    return not _fails(checks), (
        f"Beat [1] whisper {GAP}, goal card {TARGET} / +{GAP}/mo, s17 benchmark "
        f"₹{fmt_inr(g.get('additional_monthly_sip_inr', 0))}/mo, client-proof start-now from "
        f"seed {seed.get('expected_cagr_pct')}% + earmarked "
        f"₹{fmt_inr(seed.get('existing_earmarked_inr', 0))}, "
        f"Beat [4] 8,610 → 5,000 +10%, closure {STARTER} +10%; receipt {code} granted, replay "
        f"same code {again.get('commitment_receipt_id') == code}; failed {_fails(checks)}"
    )


def _tough_one(d: Any, cid: str, case: dict[str, Any]) -> tuple[bool, str]:
    status, warm = d.post("/api/session/prewarm", {"client_id": cid})
    ev = d.ws(params(client_id=cid), [{"type": "simulate_tough"}], lambda e: False)
    result = (of(ev, "tough_case") or [{}])[0]
    fired = {t["trap"] for t in result.get("traps", [])}
    card = _card(ev, "tough_case")
    names = {c["name"].split()[0] for c in json.loads((ROOT / "data/clients.json").read_text())}
    leaked = [n for n in names if n in json.dumps(ev, ensure_ascii=False)]
    _, ic = d.post("/api/post-meeting", {"client_id": cid})
    ok = (
        status == 200
        and warm.get("agenda_chips") == case["chips"]
        and set(case["expected"]) <= fired
        and result.get("pii_leaks") == 0
        and not leaked
        and bool(card.get("citations"))
        and bool((ic.get("wealth") or {}).get("portfolio_benchmark"))
    )
    docs = sorted({x for t in result.get("traps", []) for x in t["doc_ids"]})
    return ok, f"{cid} {len(fired)} traps {'/'.join(docs)}{'' if ok else ' FAIL'}"


def s40_tough_households(d: Any) -> Result:
    cases = json.loads((ROOT / "data" / "tough_cases.json").read_text(encoding="utf-8"))
    rows = [_tough_one(d, cid, cases[cid]) for cid in TOUGH]
    audit_ok, audit = s34_data_audit(d)
    ok = all(r[0] for r in rows) and audit_ok and "inconsistent []" in audit
    return ok, (
        "pre-warm brief + chips, benchmark, live tough line (scrub → fast path → IC/eligibility/"
        f"guardrails → card + whisper): {'; '.join(r[1] for r in rows)}; 0 names outbound; "
        f"data audit {'clean' if audit_ok else 'FAIL'} (s34 reused)"
    )


TOUGH_SCENARIOS = [
    ("C001 one number: ₹11,75,462 / +₹8,610 → ₹5,000 +10%, consented NV", s39_c001_coherence),
    ("Five tough households fire every trap live, zero PII", s40_tough_households),
]
