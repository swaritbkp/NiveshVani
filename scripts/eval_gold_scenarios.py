"""Eval scenarios 25–30: veteran IC rules, pre-warm, fast path, what-if and the audit packet.

Same contract as 15–24: public endpoints and the WebSocket only, so the checks run
in-process (offline) and against a deployed service with ENABLE_EVAL_HOOKS=1. The one
in-process-only probe (a stale fast-path card after a barge-in) says so in its evidence.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

from backend.wealth_math import (
    _step_up_factor,
    calc_inflation_adjusted_corpus,
    future_value,
)
from scripts.eval_scenarios import Result, cue, of, params

ROOT = Path(__file__).resolve().parents[1]
GOAL = "Sat Sri Akal ji. Beti di padhai layi 5 saal baad 8 lakh chahide ne."
JARGON = ("MWP", "STP", "SWP", "NFO", "NAV myth", "IC-", "guardrail", "whisper")


def _cards(ev: list[dict[str, Any]], card_id: str) -> list[dict[str, Any]]:
    return [c for c in of(ev, "canvas_card") if c["card_id"] == card_id]


def _client_text(card: dict[str, Any]) -> str:
    return json.dumps(card["client_safe_view"], ensure_ascii=False)


def _ic_session(d: Any, client_id: str, text: str, card_id: str) -> tuple[list, dict]:
    ev = d.ws(params(client_id=client_id), [cue(text)], lambda e: bool(_cards(e, card_id)))
    cards = _cards(ev, card_id)
    return ev, (cards[-1] if cards else {})


def s25_sme_household(d: Any) -> Result:
    _, card = _ic_session(
        d, "C006", "Dukaan da working capital te ghar de goals?", "ic_sme_ringfence"
    )
    heads = [m["label"] for m in card.get("distributor_view", {}).get("metrics", [])]
    want = ("working capital", "STP over 12 months", "MWP Act")
    client = _client_text(card) if card else ""
    ok = (
        bool(card)
        and all(any(w in h for h in heads) for w in want)
        and "IC-SME-01" in card["citations"]
        and not any(j in client for j in JARGON)
        and card["client_safe_view"]["title_roman"].isascii()
    )
    return ok, f"C006 card {card.get('card_id')}; findings {heads}; client view jargon-free {ok}"


def s26_ic_myths_and_empathy(d: Any) -> Result:
    checks: dict[str, bool] = {}
    ev, nfo = _ic_session(
        d,
        "C001",
        "Beti di padhai layi NFO ch 2 lakh pa do? 10 rupaye NAV sasta hai",
        "ic_thematic_nav",
    )
    flags = {r for f in of(ev, "compliance_flag") for r in f["rules"]}
    labels = " ".join(m["label"] for m in nfo.get("distributor_view", {}).get("metrics", []))
    checks["nfo_myth+thematic_cap"] = (
        {"nfo_nav_myth", "thematic_core_goal"} <= flags
        and "of equity" in labels
        and "₹10" in labels
    )
    _, swp = _ic_session(d, "C003", "Monthly income layi SWP chahida, 40 hazaar", "ic_swp_bucket")
    bars = {
        b["label"]: b["value_text"]
        for b in swp.get("client_safe_view", {}).get("bars_or_points", [])
    }
    checks["swp_12pct_erosion"] = (
        bars.get("Yearly withdrawal") == "12% of savings"
        and "erosion" in swp["distributor_view"]["headline"]
        and swp["source"] == "tool"
    )
    _, hyg = _ic_session(
        d, "C007", "Bahut saare fund ne, savings ch vi paisa", "ic_portfolio_hygiene"
    )
    hygiene = " ".join(m["label"] for m in hyg.get("distributor_view", {}).get("metrics", []))
    checks["sprawl+idle_cash"] = "9 schemes" in hygiene and "idle" in hygiene
    ev, disp = _ic_session(
        d, "C001", "Fund loss vich hai, barabar aaye taan kadhanga", "empathy_disposition"
    )
    whisper = next((w["text"] for w in of(ev, "whisper") if w["text"]), "")
    checks["anchoring_empathy"] = (
        "Validate" in disp.get("distributor_view", {}).get("empathy_cue", "")
        and 0 < len(whisper.split()) <= 12
    )
    return all(checks.values()), " · ".join(
        f"{k} {'ok' if v else 'FAIL'}" for k, v in checks.items()
    )


def s27_prewarm_brief(d: Any) -> Result:
    names = [c["display_name"].split()[0] for c in d.get("/api/clients")]
    status, warm = d.post("/api/session/prewarm", {"client_id": "C002"})
    brief = warm.get("walk_in_brief", [])
    blob = json.dumps(warm, ensure_ascii=False)
    ev = d.ws(params(client_id="C002"), [], lambda e: bool(of(e, "session")))
    hit = (of(ev, "session") or [{}])[0].get("prewarm_hit")
    acts = [a for a in of(ev, "action") if a.get("tool") == "prewarm"]
    reset_status, _ = d.post("/api/demo/reset", {})
    after = d.ws(params(client_id="C002"), [], lambda e: bool(of(e, "session")))
    cold = (of(after, "session") or [{}])[0].get("prewarm_hit")
    ok = (
        status == 200
        and len(brief) == 3
        and not any(n in blob for n in names)
        and hit is True
        and bool(acts)
        and "prewarm_hit=true" in acts[0]["summary"]
        and (reset_status != 200 or cold is False)
    )
    return ok, (
        f"brief {len(brief)} lines in {warm.get('prewarm_ms')} ms, names in brief none; "
        f"prewarm_hit {hit}; reset {reset_status} → next session prewarm_hit {cold}"
    )


def _stale_probe() -> bool:
    """In-process only: a fast-path card from an older turn generation is dropped."""
    from backend.observability import METRICS
    from backend.prewarm_fastpath import on_interim
    from backend.tool_context import SessionContext

    ctx = SessionContext("eval28", "C001", "pa", None, None, None)  # type: ignore[arg-type]
    before = METRICS.counter_value("fastpath_dropped_total", reason="stale_generation")
    asyncio.run(on_interim(ctx, "Market gir gaya", generation=-1))
    return METRICS.counter_value("fastpath_dropped_total", reason="stale_generation") == before + 1


def s28_fastpath(d: Any) -> Result:
    d.post("/api/session/prewarm", {"client_id": "C001"})
    hits_before = d.counter("fastpath_hits_total")
    text = "9876543210 market gir gaya ji, ki karaan?"
    ev = d.ws(params(), [cue(text)], lambda e: len(_cards(e, "empathy_market_fall")) >= 2)
    kinds = [(e["type"], e.get("card_id"), e.get("source")) for e in ev]
    fast = (
        kinds.index(("canvas_card", "empathy_market_fall", "fastpath"))
        if ("canvas_card", "empathy_market_fall", "fastpath") in kinds
        else -1
    )
    whisper = next((i for i, k in enumerate(kinds) if k[0] == "whisper"), 10**6)
    cards = _cards(ev, "empathy_market_fall")
    upgraded = len(cards) >= 2 and cards[-1]["source"] == "tool"
    interim = " ".join(e["text"] for e in of(ev, "interim_input_transcription"))
    scrubbed = not re.search(r"\d{5}", interim)
    stale = _stale_probe() if d.offline else None
    ok = (
        0 <= fast < whisper
        and upgraded
        and d.counter("fastpath_hits_total") > hits_before
        and scrubbed
        and stale is not False
    )
    ms = next((a["latency_ms"] for a in of(ev, "action") if a["tool"] == "fastpath"), None)
    stale_txt = {True: "dropped", False: "NOT dropped", None: "n/a (in-process probe)"}[stale]
    return ok, (
        f"fast-path card at event {fast} before first whisper at {whisper} ({ms} ms); "
        f"upgraded in place by tool {upgraded}; interim scrubbed {scrubbed}; stale card {stale_txt}"
    )


def s29_what_if(d: Any) -> Result:
    body = {
        "goal_amount_today_inr": 800_000,
        "years": 5,
        "inflation_pct": 8,
        "monthly_sip_inr": 8_000,
        "step_up_pct": 10,
        "expected_cagr_pct": 12,
        "existing_earmarked_inr": 300_000,
    }
    clients_before = d.get("/api/clients")
    checks_before = d.counter("pii_outbound_checks_total")
    status, r = d.post("/api/wealth/what-if", body)
    expected = round(future_value(300_000, 5, 12) + 8_000 * _step_up_factor(5, 12, 10))
    target = calc_inflation_adjusted_corpus(800_000, 5, 8)
    bad_cagr, _ = d.post("/api/wealth/what-if", {**body, "expected_cagr_pct": 15})
    bad_sip, _ = d.post("/api/wealth/what-if", {**body, "monthly_sip_inr": -100})
    source = (ROOT / "backend" / "what_if.py").read_text()
    no_side_calls = not any(w in source for w in ("store", "genai", "httpx", "knowledge"))
    ok = (
        status == 200
        and r.get("projected_corpus_inr") == expected
        and r.get("target_inr") == target
        and (bad_cagr, bad_sip) == (422, 422)
        and d.get("/api/clients") == clients_before
        and d.counter("pii_outbound_checks_total") == checks_before
        and no_side_calls
    )
    return ok, (
        f"projected ₹{r.get('projected_corpus_inr')} vs wealth_math ₹{expected}, target ₹{target}; "
        f"CAGR 15 → {bad_cagr}, SIP -100 → {bad_sip}; CRM unchanged; outbound checks unchanged; "
        f"no store/LLM imports {no_side_calls}"
    )


def s30_audit_packet(d: Any) -> Result:
    ev = d.ws(params(), [cue(GOAL)], lambda e: bool(of(e, "whisper")))
    sid = (of(ev, "session") or [{}])[0].get("session_id", "")
    _, draft = d.post(
        "/api/post-meeting",
        {
            "client_id": "C001",
            "session_id": sid,
            "goal": "<script>alert(1)</script>",
            "voice_correction_text": "3000 nahi 2500 karo",
        },
    )
    _, ack = d.post("/api/post-meeting/approve", {"draft_id": draft.get("draft_id", "")})
    status, headers, page = d.fetch(f"/api/meetings/{ack.get('record_id', 'x')}/audit-packet")
    missing, _, _ = d.fetch("/api/meetings/NOPE404/audit-packet")
    checked = re.search(r"(\d+) outbound calls checked · (\d+) leaks detected", page)
    want = (
        "Granted",
        "Consent time",
        "binding_constraint",
        "3000 → 2500",
        "CFP-IPS-01",
        "ARN",
        "EUIN",
    )
    ok = (
        status == 200
        and headers.get("content-type", "").startswith("text/html; charset=utf-8")
        and headers.get("cache-control") == "no-store"
        and headers.get("x-content-type-options") == "nosniff"
        and headers.get("content-security-policy")
        == "default-src 'none'; style-src 'unsafe-inline'"
        and "<script>" not in page
        and "&lt;script&gt;alert(1)&lt;/script&gt;" in page
        and all(w in page for w in want)
        and checked is not None
        and int(checked.group(1)) > 0
        and checked.group(2) == "0"
        and missing == 404
    )
    found = checked.groups() if checked else None
    return ok, (
        f"packet HTTP {status}, CSP/no-store/nosniff set; script escaped {'<script>' not in page}; "
        "consent, risk trace, diff, doc IDs, ARN/EUIN present; "
        f"(checked, leaks) {found}; unknown → {missing}"
    )


GOLD_SCENARIOS = [
    ("SME ring-fence, STP and MWP awareness", s25_sme_household),
    ("NFO myth, thematic cap, 12% SWP, sprawl, anchoring", s26_ic_myths_and_empathy),
    ("Pre-warm brief, prewarm_hit, reset flush, zero PII", s27_prewarm_brief),
    ("Fast path before the model, in-place upgrade, stale drop", s28_fastpath),
    ("What-if matches wealth_math, bounds 422, read-only", s29_what_if),
    ("Audit packet escaped, headers, consent, Zero-PII", s30_audit_packet),
]
