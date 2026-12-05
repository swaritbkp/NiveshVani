"""Specialist 3, Branch Conversion & Coaching Synthesizer (Tab 3, off the live path).

Reads approved meetings and the CRM households and returns counts and rates only: top
objections, closure rate, starter-SIP conversion, nominee and protection gaps, and the pass
rate of the Fairness critic over reviewed drafts. No client identity is ever part of the
result, and the result still passes the Zero-PII firewall before it can leave the process.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.adk_specialists import AUDITS
from backend.pii_vault import SessionVault, assert_zero_pii_outbound


class CoachingSynthesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meetings_analysed: int
    top_objections: list[dict[str, Any]]
    closure_rate_pct: float
    starter_sip_conversion_pct: float
    nominee_gaps: int
    protection_gaps: int
    critic_pass_rate_pct: float | None
    coaching_tips: list[str]


def _pct(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def _tips(top: list[tuple[str, int]], nominee_gaps: int, closure: float) -> list[str]:
    tips = [f"Most heard: '{top[0][0]}'. Open with the matching battlecard."] if top else []
    if closure < 50:
        tips.append("When the client agrees, stop explaining: lock a starter SIP and step-up.")
    if nominee_gaps:
        tips.append(f"{nominee_gaps} households lack a nominee: make it today's first action.")
    return tips or ["Keep the read-back habit: amount, date, nominee."]


def synthesize(
    meetings: list[dict[str, Any]], clients: list[dict[str, Any]], vault: SessionVault
) -> dict[str, Any]:
    """Anonymized branch coaching view: counts and rates only, never a client identity."""
    top = Counter(o for m in meetings for o in m.get("objections", [])).most_common(5)
    closed = [m for m in meetings if m.get("stage_reached") == "READBACK"]
    with_sip = [m for m in meetings if m.get("sip_amount_inr")]
    started = [m for m in closed if m.get("sip_amount_inr") or m.get("closure_plan")]
    nominee = sum(1 for c in clients if not c.get("nominee_present"))
    protection = sum(
        1
        for c in clients
        if (c.get("dependents") and not c.get("term_cover_inr")) or not c.get("health_cover_inr")
    )
    audits = list(AUDITS.values())
    audits += [m["specialist_audit"] for m in meetings if m.get("specialist_audit")]
    closure = _pct(len(closed), len(meetings))
    result = CoachingSynthesis(
        meetings_analysed=len(meetings),
        top_objections=[{"objection": o, "count": n} for o, n in top],
        closure_rate_pct=closure,
        starter_sip_conversion_pct=_pct(len(started), len(with_sip)),
        nominee_gaps=nominee,
        protection_gaps=protection,
        critic_pass_rate_pct=_pct(sum(bool(a.get("fairness_passed")) for a in audits), len(audits))
        if audits
        else None,
        coaching_tips=_tips(top, nominee, closure),
    ).model_dump()
    return assert_zero_pii_outbound(result, boundary="adk_coaching", session_vault=vault)
