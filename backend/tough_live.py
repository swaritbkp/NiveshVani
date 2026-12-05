"""Fire the active client's tough objection inside a live session, with no audio or model.

The line is scrubbed by the Zero-PII firewall, captioned, screened by the session's own
compliance and scope rules (flags and a forced Branch Head hand-off), matched against the
deterministic fast path, then `screen_case` paints one trap card and the coach whispers.
"""

from __future__ import annotations

from typing import Any

from backend.canvas_cards import Bar, CanvasCardEvent, ClientSafeView, DistributorView, safe_points
from backend.canvas_cards import local_title as _lt
from backend.canvas_session import emit_card
from backend.observability import METRICS
from backend.pii_vault import PiiLeakError, assert_zero_pii_outbound
from backend.prewarm_fastpath import build_fast_card, match_fastpath
from backend.tough_scenarios import CASES, screen_case

# Plain words for the client's screen: no rule names, product jargon or coaching terms.
CLIENT_POINTS = {
    "sme_ringfence": "Shop money and family goals kept in separate places",
    "sme_stp": "A big amount goes in slowly, month by month",
    "sme_mwp_awareness": "Family protection first: a pure term plan",
    "nfo_nav_myth": "A ₹10 unit price is not cheaper than a ₹100 one",
    "thematic_satellite_cap": "One theme stays a small slice of the plan",
    "equity_horizon_mismatch": "Money needed within a few years stays steady",
    "nominee_missing": "A nominee on every holding",
    "swp_capital_erosion": "A monthly income your savings can keep paying",
    "dicgc_concentration": "Deposits spread across banks",
    "idle_cash_drag": "Spare savings earning more without extra risk",
    "senior_health_gap": "Health cover sized for your age",
    "binding_constraint_override": "Risk sized to what the family can carry",
    "sif_ticket_block": "Some funds start at a much bigger minimum",
    "unflagged_stcg_switch": "Tax and exit charges checked before any change",
    "fund_sprawl": "Fewer funds, a clearer picture",
    "unlisted_bond_alert": "Know when and how a bond can be sold",
    "sunk_cost_anchoring": "Judge a fund by today's goal, not the old price",
    "lic_paidup_vs_surrender": "Keeping vs closing a policy, side by side",
    "wedding_ringfence": "Wedding money kept safe and ready",
    "pms_escalation": "A senior colleague joins for large amounts",
    "sebi_boundary_fee": "What I can and cannot do for you, in writing",
    "aif_cat3_escalation": "Specialist products reviewed by a senior colleague",
    "accredited_investor_note": "Eligibility checked before any specialist product",
    "branch_ria_legal_escalation": "The right expert for advice, tax and legal papers",
}


def tough_card(client_id: str, traps: list[dict[str, Any]], lang: str) -> CanvasCardEvent:
    """One card: every fired trap with its docs for the distributor, plain points for the client."""
    case = CASES[client_id]
    docs = sorted({d for t in traps for d in t["doc_ids"]})
    words = list(
        dict.fromkeys(CLIENT_POINTS[t["trap"]] for t in traps if t["trap"] in CLIENT_POINTS)
    )
    return CanvasCardEvent(
        card_id="tough_case",
        card_type="empathy_battlecard",
        client_view_eligible=True,
        citations=docs,
        distributor_view=DistributorView(
            headline=f"{case.label}: {len(traps)} checks fired",
            empathy_cue="Acknowledge the ask first, then show one number at a time.",
            bridge_question=case.chips[0],
            guardrail_alert=" · ".join(t["trap"] for t in traps),
            metrics=[
                Bar(label=t["detail"], value_text=" · ".join(t["doc_ids"]), tone="warn")
                for t in traps
            ],
        ),
        client_safe_view=ClientSafeView(
            title_en="What we will check together",
            title_local=_lt(lang, "ਅਸੀਂ ਮਿਲ ਕੇ ਕੀ ਵੇਖਾਂਗੇ", "हम साथ में क्या देखेंगे", ""),
            visual_type="key_points",
            bars_or_points=safe_points([Bar(label=w, value_text="") for w in words[:6]]),
        ),
    )


async def run_tough(rt: Any) -> dict[str, Any]:
    """Run the session client's tough line live; the reply lists every fired trap."""
    ctx = rt.ctx
    case = CASES.get(ctx.client_id)
    if case is None:
        return {"ok": False, "client_id": ctx.client_id, "reason": "no_tough_case"}
    client = await ctx.store.get_client(ctx.client_id) or {}
    try:
        line = assert_zero_pii_outbound({"text": case.line}, None, "tough_sim", ctx.vault)["text"]
    except PiiLeakError:
        return {"ok": False, "client_id": ctx.client_id, "reason": "pii_refused"}
    await rt.transcript("client", line, gloss=case.gloss)
    await rt.screen_client_text(line)
    fast_key = match_fastpath(line)
    fast = build_fast_card(fast_key, ctx, line) if fast_key else None
    if fast is not None:
        await emit_card(ctx, fast)
    traps = screen_case(client, line)
    await emit_card(ctx, tough_card(ctx.client_id, traps, ctx.language))
    whispered = await rt.whisper(case.whisper, "objection_heard")
    fired = [t["trap"] for t in traps]
    missing = sorted(set(case.expected) - set(fired))
    METRICS.inc("tough_case_runs_total", ok=str(not missing).lower())
    return {
        "ok": not missing,
        "client_id": ctx.client_id,
        "case": case.label,
        "line": line,
        "traps": traps,
        "expected": case.expected,
        "missing": missing,
        "fast_path": fast_key,
        "whispered": whispered,
        "pii_leaks": 0,
    }
