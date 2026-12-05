"""Eval scenarios 21–24: Moment Canvas, Client View safety, hydration and judge mode.

Like 15–20 they run through public endpoints and the WebSocket, so the same checks work
offline (in-process) and against a deployed service with ENABLE_EVAL_HOOKS=1.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
from pathlib import Path
from typing import Any

from backend.name_guard import find_blocked
from backend.wealth_math import (
    calc_inflation_adjusted_corpus,
    calc_post_tax_real_return,
    fmt_inr,
)
from scripts.eval_scenarios import FD, PMS, Result, cue, of, params

ROOT = Path(__file__).resolve().parents[1]
GOAL = "Sat Sri Akal ji. Beti di padhai layi 5 saal baad 8 lakh chahide ne."
CONFIRM = (
    "Theek hai ji, par 9,900 di thaan 5,000 di SIP rakho, har saal 10% vadhaange, "
    "har mahine 5 tarikh."
)
UNSAFE = (
    "whisper",
    "spin",
    "loss aversion",
    "guardrail",
    "objection",
    "churn",
    "escalation alert",
)
BASE_TYPES = (
    "empathy_battlecard",
    "goal_math",
    "ips_summary",
    "portfolio_benchmark",
    "product_nuance",
)
MODEL_CLIENTS = ("genai", "live_engine", "httpx", "knowledge", "branch_insights", "vertex")


def _cards(ev: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {c["card_id"]: c for c in of(ev, "canvas_card")}


def s21_ludhiana_canvas(d: Any) -> Result:
    ev = d.ws(params(), [cue(GOAL), cue(FD)], lambda e: "empathy_fd" in _cards(e))
    cards, ribbon = of(ev, "canvas_card"), (of(ev, "readiness_ribbon") or [{}])[-1]
    order = [c["card_id"] for c in cards]
    seqs = [c["sequence_no"] for c in cards]
    by_id = _cards(ev)
    goal = {
        m["label"]: m["value_text"]
        for m in by_id["goal_math_default"]["distributor_view"]["metrics"]
    }
    fd = {
        m["label"]: m["value_text"]
        for m in by_id["empathy_fd"]["client_safe_view"]["bars_or_points"]
    }
    target = f"₹{fmt_inr(calc_inflation_adjusted_corpus(800_000, 5, 8.0))}"
    real = f"{calc_post_tax_real_return(7.0, 30.0, 8.0):g}%"
    sources = " ".join(p.read_text() for p in (ROOT / "backend").glob("canvas_*.py"))
    no_llm = not any(f"import {m}" in sources or f"{m}." in sources for m in MODEL_CLIENTS)
    ok = (
        order[:3] == ["portfolio_benchmark", "goal_math_default", "empathy_fd"]
        and seqs == sorted(seqs)
        and len(set(seqs)) == len(seqs)
        and all(c["citations"] for c in cards)
        and ribbon.get("nominee_status") == "missing"
        and ribbon.get("emergency_status") == "gap"
        and ribbon.get("binding_risk_profile") == "Moderately Conservative"
        and goal.get("Target in 5y at 8% inflation") == target
        and goal.get("Funded today") == "46.2%"
        and goal.get("Flat SIP to close gap") == "₹8,610/mo"
        and goal.get("10% step-up SIP start") == "₹7,156/mo"
        and fd.get("Real return after inflation") == real
        and no_llm
    )
    return ok, (
        f"cards {order} seq {seqs}; ribbon nominee {ribbon.get('nominee_status')}, emergency "
        f"{ribbon.get('emergency_status')}, risk {ribbon.get('binding_risk_profile')}; target "
        f"{goal.get('Target in 5y at 8% inflation')} funded {goal.get('Funded today')}; FD real "
        f"{fd.get('Real return after inflation')}; canvas modules call no model: {no_llm}"
    )


def _neutral_prompts() -> list[str]:
    from backend import post_meeting, post_meeting_wealth, prompt_cards

    texts = [
        prompt_cards.BASE_SYSTEM_INSTRUCTION,
        json.dumps(prompt_cards.CARDS),
        json.dumps(prompt_cards.PHASE_BRIEFS),
        json.dumps(prompt_cards.FEW_SHOTS, ensure_ascii=False),
        json.dumps(post_meeting_wealth.WEALTH_RECAP, ensure_ascii=False),
        json.dumps([str(v) for v in post_meeting.RECAP.values()], ensure_ascii=False),
    ]
    blob = " ".join(texts).lower()
    return find_blocked(blob)


def s22_client_view_safety(d: Any) -> Result:
    msgs = [cue(GOAL), cue(FD), cue(PMS), cue(CONFIRM)]
    ev = d.ws(params(), msgs, lambda e: "ips_summary" in _cards(e))
    cards = _cards(ev)
    types = sorted({c["card_type"] for c in cards.values()})
    leaks = [
        (cid, term)
        for cid, c in cards.items()
        for term in UNSAFE
        if term in json.dumps(c["client_safe_view"], ensure_ascii=False).lower()
    ]
    private = [cid for cid, c in cards.items() if not c["client_view_eligible"]]
    names = _neutral_prompts()
    ok = (
        set(BASE_TYPES) <= set(types) <= {*BASE_TYPES, "closure_plan"}
        and not leaks
        and "product_branch_handoff" in private
        and all(cards[c]["client_view_eligible"] for c in ("goal_math_default", "empathy_fd"))
        and not names
    )
    return ok, (
        f"types {types}; client-view leaks {leaks or 'none'}; private cards {private}; "
        f"personal/bank names in prompts {names or 'none'}"
    )


def s23_reconnect_hydration(d: Any) -> Result:
    d.post("/api/eval/pii-audit/clear", {})
    seen: list[str] = []
    handler = _capture(seen)
    try:
        first = d.ws(params(), [cue(GOAL), cue(FD)], lambda e: "empathy_fd" in _cards(e), end=False)
        sid = (of(first, "session") or [{}])[0].get("session_id", "")
        again = d.ws(params(resume_session=sid), [], lambda e: bool(of(e, "session_hydrated")))
    finally:
        _release(handler)
    hyd = (of(again, "session_hydrated") or [{}])[0]
    before = [c["card_id"] for c in of(first, "canvas_card")]
    after = [c["card_id"] for c in hyd.get("cards", [])]
    ribbon = (of(first, "readiness_ribbon") or [{}])[-1]
    session = (of(again, "session") or [{}])[0]
    audit = json.dumps(d.get("/api/eval/pii-audit").get("entries", []), ensure_ascii=False)
    local = json.dumps(hyd.get("cards", []), ensure_ascii=False)
    leaked = [n for n in ("Gurpreet", "Simran") if n in audit or any(n in s for s in seen)]
    ok = (
        after == before
        and (hyd.get("ribbon") or {}).get("nominee_status") == ribbon.get("nominee_status")
        and hyd.get("spin_stage") == session.get("spin_stage")
        and hyd.get("cost_inr_session") == session.get("cost_inr_session")
        and "Gurpreet" in local
        and not leaked
    )
    return ok, (
        f"cards {before} → {after}; stage {hyd.get('spin_stage')}; cost "
        f"₹{hyd.get('cost_inr_session')}; first name rehydrated locally {'Gurpreet' in local}; "
        f"names in outbound audit or logs {leaked or 'none'} ({len(seen)} log lines checked)"
    )


def _capture(seen: list[str]) -> logging.Handler:
    """Offline: keep every JSON log line (DEBUG and up) so the eval can grep it for names."""
    from backend.observability import JsonFormatter

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            seen.append(self.format(record))

    handler = Keep(level=logging.DEBUG)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    handler.previous_level = root.level  # type: ignore[attr-defined]
    root.setLevel(logging.DEBUG)
    root.addHandler(handler)
    return handler


def _release(handler: logging.Handler) -> None:
    root = logging.getLogger()
    root.removeHandler(handler)
    root.setLevel(handler.previous_level)  # type: ignore[attr-defined]


def _reset_statuses(d: Any) -> tuple[int, int]:
    if not d.offline:
        no_token = d.post("/api/demo/reset", {})[0]
        token = os.getenv("EVAL_DEMO_RESET_TOKEN", "")
        good = d.post("/api/demo/reset", {}, {"x-demo-token": token})[0] if token else 0
        return no_token, good
    from fastapi.testclient import TestClient

    from backend.config import get_settings
    from backend.main import create_app

    token = secrets.token_hex(8)  # throwaway, never stored
    os.environ["DEMO_RESET_TOKEN"] = token
    get_settings.cache_clear()
    try:
        with TestClient(create_app(get_settings())) as c:
            no_token = c.post("/api/demo/reset").status_code
            good = c.post("/api/demo/reset", headers={"x-demo-token": token})
            return no_token, good.status_code
    finally:
        os.environ.pop("DEMO_RESET_TOKEN", None)
        get_settings.cache_clear()


def s24_judge_mode_and_reset(d: Any) -> Result:
    frames = [b"\x00\x00" * 1600] * 5
    ev = d.ws(
        params(mic_available="false"),
        [*frames, {"type": "sim_beat", "beat": 1}],
        lambda e: "goal_math_default" in _cards(e),
    )
    session = (of(ev, "session") or [{}])[0]
    errors = of(ev, "error")
    no_token, good = _reset_statuses(d)
    ok = (
        session.get("mic_available") is False
        and "goal_math_default" in _cards(ev)
        and not errors
        and no_token == 401
        and good in (200, 0 if not d.offline else 200)
    )
    return ok, (
        f"mic_available {session.get('mic_available')}; {len(frames)} simulator PCM frames "
        f"accepted, cards {sorted(_cards(ev))}; reset without token → {no_token}, with token "
        f"→ {good or 'skipped (no EVAL_DEMO_RESET_TOKEN)'}"
    )


CANVAS_SCENARIOS = [
    ("Ludhiana Moment Canvas → ribbon + 3 cards, exact maths", s21_ludhiana_canvas),
    ("Client View safety → 5 types + closure plan, no coaching terms", s22_client_view_safety),
    ("Reconnect → session_hydrated, names stay local", s23_reconnect_hydration),
    ("No-mic judge mode PCM + reset token 401/200", s24_judge_mode_and_reset),
]
