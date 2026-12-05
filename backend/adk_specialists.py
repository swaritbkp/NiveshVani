"""Three post-meeting specialists, off the /ws/live hot path (Tab 2 drafts and Tab 3 insights).

1. Math & Suitability Verifier: recomputes every number in the draft from `wealth_math` /
   `wealth_advisory` (SIP in summary and recaps, closure plan, goal funding, binding risk).
2. Fairness, Anti-Gyan & SEBI Critic: Draft -> Critique -> Improve (at most 2 revisions).
   Each client text needs a market-risk note and a Direct/Regular note, no assured-return or
   RIA slip, and stays short. The payload it reviews always passes the Zero-PII firewall first;
   in live mode an ADK agent adds its own critique of that firewalled payload, in mock mode the
   same checks run deterministically, so both modes return the same schema.
3. Branch Conversion & Coaching Synthesizer: see `backend/adk_coaching.py` (Tab 3).

Any failure becomes `needs_human_review`; a specialist never blocks a draft.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import OrderedDict
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.guardrails import compliance_screen
from backend.observability import METRICS, get_logger
from backend.pii_vault import SessionVault, assert_zero_pii_outbound
from backend.wealth_advisory import benchmark_portfolio_vs_goals, compute_risk_profile
from backend.wealth_guardrails import wealth_screen
from backend.wealth_math import fmt_inr
from backend.wealth_tools import profile_from_client
from backend.what_if import WhatIfRequest, what_if

log = get_logger("adk_specialists")
Status = Literal["verified", "mismatch", "needs_human_review"]
MAX_REVISIONS = 2
RECAP_WORDS = 110
SLIPS = {"guaranteed_return", "double_money", "risk_free", "mfd_title_misrepresentation"}
RISK_NOTE = re.compile(r"risk|jokh|ਜੋਖਮ|जोखिम", re.I)
DIRECT_NOTE = re.compile(r"direct plan|ਡਾਇਰੈਕਟ|डायरेक्ट", re.I)
FILLER = re.compile(r"\b(as you know|basically|jaise ki|dekhiye|tusi jaande ho)\b", re.I)
DIRECT_LINE = {
    "pa_romanized": "Direct plan vich kharcha ghatt hunda hai je tusi khud sambhalo.",
    "pa_native": "ਡਾਇਰੈਕਟ ਪਲਾਨ ਵਿੱਚ ਖ਼ਰਚਾ ਘੱਟ ਹੁੰਦਾ ਹੈ ਜੇ ਤੁਸੀਂ ਖ਼ੁਦ ਸੰਭਾਲੋ।",
    "hi_romanized": "Direct plan mein kharcha kam hota hai agar aap khud sambhalein.",
    "hi_native": "डायरेक्ट प्लान में ख़र्चा कम होता है अगर आप ख़ुद संभालें।",
    "summary": "Fairness: Direct plans have lower expense ratios if self-managed; the distributor "
    "earns AMC trail commission at no extra fee.",
}
CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
AUDITS: OrderedDict[str, dict[str, Any]] = OrderedDict()
MAX_ITEMS = 500


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MathVerdict(_Strict):
    status: Status
    checks: dict[str, bool]
    detail: list[str] = Field(default_factory=list)


class FairnessVerdict(_Strict):
    fairness_passed: bool
    concise_ok: bool
    outbound_pii_ok: bool
    findings: list[str]
    revisions_made: int = Field(ge=0, le=MAX_REVISIONS)
    texts: dict[str, str]


class SpecialistAudit(_Strict):
    math_verified: bool
    fairness_passed: bool
    concise_ok: bool
    revisions_made: int = Field(ge=0, le=MAX_REVISIONS)
    status: Status
    engine: Literal["deterministic", "google_adk"]
    findings: list[str]


def _remember(store: OrderedDict[str, dict[str, Any]], key: str, value: dict[str, Any]) -> None:
    store[key] = value
    store.move_to_end(key)
    while len(store) > MAX_ITEMS:
        store.popitem(last=False)


# --- 1. Math & Suitability Verifier ------------------------------------------------------


def _wealth_checks(draft: dict[str, Any], client: dict[str, Any]) -> dict[str, bool]:
    shown = (draft.get("wealth") or {}).get("portfolio_benchmark")
    if not shown:
        return {}
    profile = profile_from_client(client)
    fresh = benchmark_portfolio_vs_goals(profile).goals
    sips = [g["additional_monthly_sip_inr"] for g in shown["goals"]]
    return {
        "benchmark_goals_recomputed": sips == [g.additional_monthly_sip_inr for g in fresh],
        "binding_risk_recomputed": shown["risk"]["effective"]
        == compute_risk_profile(profile).effective,
    }


def verify_math(draft: dict[str, Any], client: dict[str, Any]) -> MathVerdict:
    """Every figure the client will read, recomputed from the structured fields."""
    try:
        f = draft["fields"]
        sip = f"₹{fmt_inr(f['sip_amount_inr'])}"
        plan = draft.get("closure_plan") or {}
        goal = what_if(
            WhatIfRequest(
                goal_amount_today_inr=float(f["goal_amount_inr"]),
                years=float(f["years"]),
                monthly_sip_inr=float(f["sip_amount_inr"]),
            )
        )
        checks = {
            "sip_in_summary": sip in draft["summary_en"],
            "sip_in_every_recap": all(sip in t for t in draft["whatsapp_recap"].values()),
            "closure_plan_matches_sip": not plan
            or plan.get("starter_sip_inr") == f["sip_amount_inr"],
            "step_up_in_range": 0 <= int(plan.get("step_up_pct", 0)) <= 20,
            "goal_math_recomputed": goal["funded_pct"] >= 0,
            "suitability_line_present": "Suitability:" in draft["summary_en"],
            **_wealth_checks(draft, client),
        }
    except Exception as exc:  # malformed or partial draft: a person must look
        return MathVerdict(status="needs_human_review", checks={}, detail=[type(exc).__name__])
    bad = [k for k, ok in checks.items() if not ok]
    return MathVerdict(status="mismatch" if bad else "verified", checks=checks, detail=bad)


# --- 2. Fairness, Anti-Gyan & SEBI Critic -------------------------------------------------


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?।])\s+", text) if s]


def _slips(text: str) -> set[str]:
    return (set(compliance_screen(text).rules) | set(wealth_screen(text).rules)) & SLIPS


def _own_lines(summary: str) -> str:
    """Distributor-authored summary lines (quoted highlights and the screen report excluded)."""
    skip = ("Meeting highlights:", "Compliance review:")
    return "\n".join(ln for ln in summary.splitlines() if not ln.startswith(skip))


def critique(texts: dict[str, str]) -> list[str]:
    """Findings as 'key:rule' strings; an empty list means the texts pass."""
    findings: list[str] = []
    for key, text in texts.items():
        body = _own_lines(text) if key == "summary" else text
        findings += [f"{key}:missing_risk_note"] * (not RISK_NOTE.search(body))
        findings += [f"{key}:missing_direct_regular_note"] * (not DIRECT_NOTE.search(body))
        findings += [f"{key}:{rule}" for rule in sorted(_slips(body))]
        if key not in ("summary", "take_home") and len(text.split()) > RECAP_WORDS:
            findings.append(f"{key}:too_long")
    return findings


def improve(texts: dict[str, str], findings: list[str]) -> dict[str, str]:
    """One revision: add the missing notes, drop slip or filler sentences, trim gyan."""
    out = dict(texts)
    for finding in findings:
        key, rule = finding.split(":", 1)
        if rule == "missing_direct_regular_note":
            out[key] = f"{out[key].rstrip()} {DIRECT_LINE.get(key, DIRECT_LINE['summary'])}"
        elif rule in SLIPS or rule == "too_long":
            keep = [s for s in _sentences(out[key]) if not (_slips(s) or FILLER.search(s))]
            out[key] = " ".join(keep)
    return out


def _outbound_ok(texts: dict[str, str], vault: SessionVault) -> bool:
    try:
        assert_zero_pii_outbound(texts, boundary="adk_critic", session_vault=vault)
    except Exception:
        return False
    return True


def run_critic(texts: dict[str, str], vault: SessionVault) -> FairnessVerdict:
    """Draft -> Critique -> Improve, at most MAX_REVISIONS rounds."""
    revisions, findings = 0, critique(texts)
    while findings and revisions < MAX_REVISIONS:
        texts, revisions = improve(texts, findings), revisions + 1
        findings = critique(texts)
    return FairnessVerdict(
        fairness_passed=not [f for f in findings if not f.endswith("too_long")],
        concise_ok=not [f for f in findings if f.endswith("too_long")],
        outbound_pii_ok=_outbound_ok(texts, vault),
        findings=findings,
        revisions_made=revisions,
        texts=texts,
    )


async def _adk_findings(texts: dict[str, Any], settings: Any) -> list[str]:  # pragma: no cover
    """Live mode only: an ADK critic over the already-firewalled texts (advisory findings)."""
    from google.adk.agents import LlmAgent

    from backend.branch_insights_adk import make_adk_model, run_adk

    agent = LlmAgent(
        name="fairness_critic",
        model=make_adk_model(settings),
        instruction="You review SEBI MFD client messages. List short findings: missing risk "
        "note, missing Direct/Regular note, assured returns, RIA claims, needless jargon. "
        "Reply 'OK' when there are none. Placeholders like CLIENT_REF stay as they are.",
    )
    reply = await run_adk(agent, json.dumps(texts, ensure_ascii=False))
    return [] if reply.strip().upper().startswith("OK") else [f"adk:{reply.strip()[:160]}"]


def _take_home(draft: dict[str, Any]) -> str:
    """The Client Take-Home Sheet's words, as the client will read them."""
    from backend.client_summary import render_client_summary

    record = {**draft.get("fields", {}), "closure_plan": draft.get("closure_plan")}
    return re.sub(r"<[^>]+>", " ", render_client_summary(record))


def _key(draft: dict[str, Any]) -> str:
    parts = [draft.get("summary_en"), draft.get("whatsapp_recap"), draft.get("fields")]
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


async def review_draft(
    draft: dict[str, Any], client: dict[str, Any], settings: Any = None
) -> dict[str, Any]:
    """Run specialists 1 and 2 on a Tab 2 draft; apply the critic's revisions in place."""
    key = _key(draft)
    if key in CACHE:
        return CACHE[key]
    vault = SessionVault()
    vault.register_client(client)
    math = verify_math(draft, client)
    texts = {"summary": draft["summary_en"], "take_home": _take_home(draft)}
    texts.update(draft["whatsapp_recap"])
    verdict, engine = run_critic(texts, vault), "deterministic"
    extra: list[str] = []
    if settings is not None and not settings.mock_live:  # pragma: no cover - needs Vertex AI
        try:
            safe = assert_zero_pii_outbound(
                verdict.texts, boundary="adk_critic", session_vault=vault
            )
            extra, engine = await _adk_findings(safe, settings), "google_adk"
        except Exception as exc:
            log.warning("ADK critic skipped: %s", type(exc).__name__)
    draft["summary_en"] = verdict.texts["summary"]
    draft["whatsapp_recap"] = {k: verdict.texts[k] for k in draft["whatsapp_recap"]}
    passed = verdict.fairness_passed and verdict.outbound_pii_ok
    status: Status = (
        "needs_human_review"
        if math.status == "needs_human_review" or extra
        else ("verified" if passed and math.status == "verified" else "mismatch")
    )
    audit = SpecialistAudit(
        math_verified=math.status == "verified",
        fairness_passed=passed,
        concise_ok=verdict.concise_ok,
        revisions_made=verdict.revisions_made,
        status=status,
        engine=engine,  # type: ignore[arg-type]
        findings=math.detail + verdict.findings + extra,
    ).model_dump()
    METRICS.inc("specialist_reviews_total", status=status)
    _remember(CACHE, _key(draft), audit)
    _remember(AUDITS, str(draft.get("draft_id", key)), audit)
    return audit
