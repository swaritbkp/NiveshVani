"""Eval scenarios 31–34: client-facing fairness, closure controls, isolation and data audit.

Same contract as 15–30: public endpoints and the WebSocket, so most checks run in-process
(offline) and against a deployed service with ENABLE_EVAL_HOOKS=1. Probes that import a
backend module (the critic's gyan trim, the concurrent socket pair) say so in their evidence.
s34 (the synthetic-data audit) lives in `scripts/eval_data_audit.py`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.adk_specialists import DIRECT_NOTE, RECAP_WORDS, run_critic, verify_math
from backend.fairness_views import FAIRNESS_NOTE
from backend.pii_vault import SessionVault
from backend.wealth_math import _step_up_factor, future_value
from scripts.eval_data_audit import s34_data_audit
from scripts.eval_scenarios import Result, cue, of, params

ROOT = Path(__file__).resolve().parents[1]
GOAL = "Sat Sri Akal ji. Beti di padhai layi 5 saal baad 8 lakh chahide ne."
FD = "FD hi theek hai ji."
BUY = "Theek hai ji, 5000 ho jayega"
COACHING = ("whisper", "SPIN", "objection", "guardrail", "battlecard", "IC-", "trigger", "nudge")
PACKET = re.compile(r"(\d+) outbound calls checked · (\d+) leaks detected")
SAFE_HEADERS = {
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'",
}
SEED = {
    "goal_amount_today_inr": 800_000,
    "years": 5,
    "inflation_pct": 8,
    "monthly_sip_inr": 5_000,
    "step_up_pct": 0,
    "expected_cagr_pct": 12,
    "existing_earmarked_inr": 0,
}


def _client_views(ev: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [c["client_safe_view"] for c in of(ev, "canvas_card") if c["client_view_eligible"]]


def _approve(d: Any, body: dict[str, Any]) -> tuple[dict[str, Any], str]:
    _, draft = d.post("/api/post-meeting", body)
    _, ack = d.post("/api/post-meeting/approve", {"draft_id": draft.get("draft_id", "")})
    return draft, str(ack.get("record_id", "x"))


def s31_client_fairness(d: Any) -> Result:
    checks: dict[str, bool] = {}
    fair = d.get("/api/config").get("fairness", {})
    banner = fair.get("trust_banner", {})
    checks["trust_banner+footer"] = {"en", "pa", "hi", "roman"} <= set(banner) and fair.get(
        "fairness_note"
    ) == FAIRNESS_NOTE
    ev = d.ws(params(client_id="C001"), [cue(GOAL), cue(FD)], lambda e: False)
    views = _client_views(ev)
    traces = [v["evaluation_trace"] for v in views if v.get("evaluation_trace")]
    fd = next((t for t in traces if "tax" in t["formula"]), {})
    checks["check_the_math"] = (
        bool(views)
        and len(traces) == len(views)
        and all(
            t["ruled_out"] and t["doc_id"] and t["fairness_note"] == FAIRNESS_NOTE for t in traces
        )
    )
    checks["fd_trace_30pct"] = "4.9%" in fd.get("formula", "")
    r30 = d.post("/api/wealth/what-if", {**SEED, "tax_slab_pct": 30})[1]
    r20 = d.post("/api/wealth/what-if", {**SEED, "tax_slab_pct": 20})[1]
    up = d.post("/api/wealth/what-if", {**SEED, "step_up_pct": 10, "monthly_sip_inr": 6_000})[1]
    expected = round(6_000 * _step_up_factor(5, 12, 10) + future_value(0, 5, 12))
    checks["what_if_slab+sip"] = (
        r30["fd"]["fd_real_return_pct"],
        r20["fd"]["fd_real_return_pct"],
    ) == (-2.87, -2.22) and up["projected_corpus_inr"] == expected > r30["projected_corpus_inr"]
    blob = json.dumps(views, ensure_ascii=False)
    checks["anti_gyan_client_view"] = not [w for w in COACHING if w in blob]
    _, record = _approve(d, {"client_id": "C001", "goal": "<script>alert(1)</script>"})
    status, headers, page = d.fetch(f"/api/meetings/{record}/client-summary")
    checks["take_home_safe"] = (
        status == 200
        and all(headers.get(k) == v for k, v in SAFE_HEADERS.items())
        and "<script>" not in page
        and "&lt;script&gt;" in page
        and FAIRNESS_NOTE in page
    )
    bad = [k for k, ok in checks.items() if not ok]
    return not bad, (
        f"banner {sorted(banner)}; {len(traces)}/{len(views)} client cards carry a trace "
        f"with ruled-out option; FD real at 30% vs 20% slab {r30['fd']['fd_real_return_pct']} "
        f"vs {r20['fd']['fd_real_return_pct']}; ₹6,000 +10% step-up ₹{up['projected_corpus_inr']} "
        f"= wealth_math ₹{expected}; take-home HTTP {status}; failed {bad}"
    )


def s32_closure_controls(d: Any) -> Result:
    checks: dict[str, bool] = {}
    ev = d.ws(params(client_id="C001"), [cue(GOAL), cue(FD), cue(BUY)], lambda e: False)
    nudge = next((w["text"] for w in of(ev, "whisper") if w["trigger"] == "buying_signal"), "")
    cards = {c["card_id"]: c for c in of(ev, "canvas_card")}
    checks["starter_sip_nudge"] = (
        0 < len(nudge.split()) <= 12 and "₹5,000" in nudge and "guarant" not in nudge.lower()
    )
    plan = cards.get("closure_plan", {})
    checks["closure_plan_card"] = bool(plan.get("client_view_eligible"))
    silent = {"type": "controls", "intensity": "silent"}
    ev = d.ws(params(client_id="C001"), [silent, cue(GOAL), cue(FD), cue(BUY)], lambda e: False)
    spoken = [w for w in of(ev, "whisper") if w.get("text")]
    checks["silent_cards_only"] = not spoken and "closure_plan" in {
        c["card_id"] for c in of(ev, "canvas_card")
    }
    skip = {"type": "controls", "feedback": {"trigger": "objection_heard", "verdict": "skip"}}
    note = "Call 98765 43210, PAN ABCDE1234F"
    capture = {"type": "controls", "capture": {"chip": "flag_nominee", "note": note}}
    lock = {"type": "controls", "capture": {"chip": "ready_to_lock", "note": ""}}
    msgs = [cue(GOAL), cue(FD), skip, cue("Market da koi bharosa nahi, FD hi theek hai."), capture]
    ev = d.ws(params(client_id="C001"), [*msgs, cue(BUY), lock], lambda e: False)
    heard = [w for w in of(ev, "whisper") if w["trigger"] == "objection_heard" and w["text"]]
    muted = [c for c in of(ev, "controls") if "objection_heard" in c.get("muted", [])]
    checks["skip_mutes_next_turn"] = len(heard) == 1 and bool(muted)
    acks = {a["chip"]: a["note"] for a in of(ev, "capture_ack")}
    scrubbed = acks.get("flag_nominee", "")
    checks["capture_scrubbed"] = (
        "98765" not in scrubbed and "ABCDE1234F" not in scrubbed and "REDACTED" in scrubbed
    )
    checks["ready_to_lock"] = "ready_to_lock" in acks and bool(of(ev, "ready_to_close"))
    bad = [k for k, ok in checks.items() if not ok]
    return not bad, (
        f"nudge '{nudge}' ({len(nudge.split())} words); closure card {bool(plan)}; silent "
        f"whispers {len(spoken)} with cards kept; objection whispers after Skip {len(heard)}; "
        f"capture note '{scrubbed}'; failed {bad}"
    )


def _socket_pair(d: Any) -> tuple[str, str, str]:
    """Two sessions open at once in-process; sequential sockets against a remote URL."""
    a_msgs, b_msgs = [cue(GOAL)], [cue(GOAL), cue(FD), cue("Market gir gaya toh?")]
    if not hasattr(d, "client"):
        ids = [
            (of(d.ws(params(client_id=c), m, lambda e: False), "session") or [{}])[0]
            for c, m in (("C001", a_msgs), ("C002", b_msgs))
        ]
        return ids[0].get("session_id", ""), ids[1].get("session_id", ""), "sequential"
    query = {
        c: "&".join(f"{k}={v}" for k, v in params(client_id=c).items()) for c in ("C001", "C002")
    }
    hdr = {"origin": "http://testserver"}
    connect = d.client.websocket_connect
    with (
        connect(f"/ws/live?{query['C001']}", headers=hdr) as a,
        connect(f"/ws/live?{query['C002']}", headers=hdr) as b,
    ):
        sids = []
        for ws, msgs in ((a, a_msgs), (b, b_msgs)):
            sids.append(_first(ws, "session")["session_id"])
            for m in msgs:
                ws.send_json(m)
        for ws in (a, b):
            ws.send_json({"type": "end"})
            _first(ws, "session_end")
    return sids[0], sids[1], "concurrent"


def _first(ws: Any, kind: str) -> dict[str, Any]:
    while True:
        msg = ws.receive()
        if msg.get("text") and (ev := json.loads(msg["text"]))["type"] == kind:
            return ev


def s33_isolation_and_specialists(d: Any) -> Result:
    checks: dict[str, bool] = {}
    before = d.post("/api/branch-insights", {"question": "top objections"})[1]["coaching"]
    sa, sb, mode = _socket_pair(d)
    out = []
    for sid, cid in ((sa, "C001"), (sb, "C002")):
        draft, record = _approve(d, {"client_id": cid, "session_id": sid})
        page = d.fetch(f"/api/meetings/{record}/audit-packet")[2]
        found = PACKET.search(page)
        out.append((draft, (int(found.group(1)), int(found.group(2))) if found else (0, -1)))
    (da, (pa, la)), (db, (pb, lb)) = out
    za, zb = (x["audit"]["zero_pii"]["outbound_api_calls_checked"] for x in (da, db))
    checks["own_counts_only"] = pa != pb and pa - za == pb - zb >= 0 and la == lb == 0
    audits = [x["specialist_audit"] for x in (da, db)]
    tampered = {**da, "summary_en": da["summary_en"].replace("₹", "Rs ")}
    seed = next(
        c
        for c in json.loads((ROOT / "data" / "clients.json").read_text())
        if c["client_id"] == "C001"
    )
    checks["math_verified"] = (
        all(a["math_verified"] and a["status"] == "verified" for a in audits)
        and verify_math(tampered, seed).status == "mismatch"
    )
    gyan = " ".join(["Basically compounding is the eighth wonder of the world."] * 14)
    trimmed = run_critic({"hi_romanized": f"{GOAL} Market risk hai. {gyan}"}, SessionVault())
    recaps = [t for x in (da, db) for t in x["whatsapp_recap"].values()]
    checks["gyan_trimmed"] = (
        trimmed.concise_ok
        and "Basically" not in trimmed.texts["hi_romanized"]
        and all(len(t.split()) <= RECAP_WORDS and DIRECT_NOTE.search(t) for t in recaps)
    )
    after = d.post("/api/branch-insights", {"question": "top objections"})[1]["coaching"]
    checks["insights_updated"] = (
        after["meetings_analysed"] == before["meetings_analysed"] + 2
        and after["critic_pass_rate_pct"] is not None
    )
    bad = [k for k, ok in checks.items() if not ok]
    return not bad, (
        f"{mode} sessions; packets (checked, leaks) A ({pa}, {la}) B ({pb}, {lb}); "
        f"drafts {za}/{zb}; "
        f"specialists {[a['status'] for a in audits]}; tampered ₹ → mismatch; gyan trimmed "
        f"(in-process critic); insights meetings {before['meetings_analysed']} → "
        f"{after['meetings_analysed']}, critic pass {after['critic_pass_rate_pct']}%; failed {bad}"
    )


PRODUCT_SCENARIOS = [
    ("Trust banner, check-the-math, tax-slab what-if, safe take-home", s31_client_fairness),
    ("Starter-SIP nudge, closure card, Silent, Skip, Quick-Capture", s32_closure_controls),
    ("Per-session audit packets, math, gyan trim, insights update", s33_isolation_and_specialists),
    ("Archetypes, 26 docs, cues, insight seeds, no bank/PII strings", s34_data_audit),
]
