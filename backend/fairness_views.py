"""Two-way fairness: the Client View trust banner and a "Check the Math" trace on every card.

Both people at the table can test every number. Each client-safe card carries an
`evaluation_trace`: the inputs and formula behind its main figure, the binding risk
min(capacity, tolerance), the doc_id it rests on, the unsuitable option that was ruled out,
and one fairness line on risk, how the distributor is paid, and Direct plans. Everything is
deterministic (wealth_math), contains no client identity, and never calls a model.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.canvas_cards import CanvasCardEvent, client_text_is_safe
from backend.client_proof import waiting_summary
from backend.pii_vault import SessionVault, sanitize_for_external_api
from backend.wealth_math import (
    DEFAULT_EDUCATION_INFLATION_PCT,
    calc_inflation_adjusted_corpus,
    calc_post_tax_real_return,
    calc_required_monthly_sip,
    fmt_inr,
)
from backend.wealth_models import RISK_SCALE

TRUST_BANNER = {
    "en": "Live deterministic calculator & SEBI-rule check — both of us can test every number; "
    "your personal details never reach any AI service.",
    "pa": "ਲਾਈਵ ਪੱਕਾ ਕੈਲਕੁਲੇਟਰ ਅਤੇ SEBI ਨਿਯਮ ਜਾਂਚ: ਅਸੀਂ ਦੋਵੇਂ ਹਰ ਅੰਕੜਾ ਪਰਖ ਸਕਦੇ ਹਾਂ; ਤੁਹਾਡੀ ਨਿੱਜੀ "
    "ਜਾਣਕਾਰੀ ਕਦੇ ਵੀ ਕਿਸੇ AI ਸੇਵਾ ਤੱਕ ਨਹੀਂ ਪਹੁੰਚਦੀ।",
    "hi": "लाइव पक्का कैलकुलेटर और SEBI नियम जाँच: हम दोनों हर आँकड़ा परख सकते हैं; आपकी निजी "
    "जानकारी कभी किसी AI सेवा तक नहीं पहुँचती।",
    "roman": "Live pakka calculator te SEBI niyam jaanch: asi dono har ankda parakh sakde haan.",
}
FAIRNESS_NOTE = (
    "Equity fluctuates in the short term; as an AMFI-registered distributor I earn AMC trail "
    "commission at no extra fee to you, and Direct plans have lower expense ratios if "
    "self-managed."
)
FD_RATE_PCT = 7.0
DRIFT_BAND_PCT = 5.0
DRIFT_SUFFIX = " actual vs target"
RULED_OUT = {
    "goal_math": "Leaving the whole goal in a savings account: it falls behind inflation.",
    "portfolio_benchmark": "Putting everything in one fund or one stock: too concentrated.",
    "empathy_battlecard": "Breaking the FD early to chase returns: penalty, and it is your "
    "safety net.",
    "product_nuance": "A product above your risk band or ticket size, without a specialist.",
    "ips_summary": "Changing funds every few months: tax, exit load and no compounding.",
    "closure_plan": "Waiting for the full amount before starting: the monthly need only grows.",
}


class EvaluationTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inputs: list[str]
    formula: str
    result: str
    binding_risk: str
    doc_id: str
    ruled_out: str
    fairness_note: str = FAIRNESS_NOTE


def trust_banner(language: str) -> dict[str, str]:
    """English plus the client's own script (Punjabi for pa, Hindi otherwise)."""
    local = "pa" if language == "pa" else "hi"
    return {"en": TRUST_BANNER["en"], "local": TRUST_BANNER[local], "roman": TRUST_BANNER["roman"]}


def binding_risk_line(capacity: str, tolerance: str, effective: str = "") -> str:
    """'Risk used = min(Capacity: Moderate, Tolerance: Conservative) = Conservative'."""
    if capacity in RISK_SCALE and tolerance in RISK_SCALE:
        bind = RISK_SCALE[min(RISK_SCALE.index(capacity), RISK_SCALE.index(tolerance))]  # type: ignore[arg-type]
        return f"Risk used = min(Capacity: {capacity}, Tolerance: {tolerance}) = {bind}"
    return f"Risk used = min(Capacity, Tolerance) = {effective or 'not profiled yet'}"


def fd_real_line(tax_slab_pct: float, inflation_pct: float, fd_rate_pct: float = FD_RATE_PCT):
    """('FD 7% × (1 − 30% tax) = 4.9% → −2.87% real', post_tax_pct, real_pct)."""
    post = round(fd_rate_pct * (1 - tax_slab_pct / 100), 2)
    real = calc_post_tax_real_return(fd_rate_pct, tax_slab_pct, inflation_pct)
    sign = "−" if real < 0 else "+"
    line = (
        f"FD {fd_rate_pct:g}% × (1 − {tax_slab_pct:g}% tax) = {post:g}% → {sign}{abs(real):g}% "
        f"real after {inflation_pct:g}% inflation"
    )
    return line, post, real


def _goal_math(seed: dict[str, Any]) -> tuple[list[str], str, str]:
    cost = float(seed.get("goal_amount_today_inr", 0))
    years, infl = float(seed.get("years", 0)), float(seed.get("inflation_pct", 8))
    target = calc_inflation_adjusted_corpus(cost, years, infl)
    inputs = [f"Today's cost ₹{fmt_inr(cost)}", f"{years:g} years", f"{infl:g}% inflation"]
    rate, saved = float(seed.get("expected_cagr_pct", 12)), seed.get("existing_earmarked_inr", 0)
    if saved:
        fresh = calc_required_monthly_sip(target, years, rate)
        inputs += [
            f"{rate:g}% assumed return for your risk band",
            f"Savings and running SIPs for this goal, valued today ₹{fmt_inr(saved)}",
            f"Starting from zero savings instead: ₹{fmt_inr(fresh)}/mo",
        ]
    formula = f"₹{fmt_inr(cost)} × (1 + {infl:g}%)^{years:g}"
    return inputs, formula, f"₹{fmt_inr(target)} needed in {years:g} years"


def _fd(slab: float, infl: float) -> tuple[list[str], str, str]:
    line, post, real = fd_real_line(slab, infl)
    inputs = [f"FD rate {FD_RATE_PCT:g}%", f"Tax slab {slab:g}%", f"Inflation {infl:g}%"]
    return inputs, line, f"Post-tax {post:g}%, real {real:g}% a year"


def _is_drift(bar: Any) -> bool:
    return bar.label.endswith(DRIFT_SUFFIX) and bar.target_pct is not None


def _allocation(card: CanvasCardEvent) -> tuple[list[str], str, str]:
    """Asset Allocation Drift: actual vs target per class against the ±5% band (CFP-ALLOC-01)."""
    rows = [
        (m.label.removesuffix(DRIFT_SUFFIX), m.pct or 0.0, m.target_pct or 0.0)
        for m in card.distributor_view.metrics
        if _is_drift(m)  # IC finding rows are distributor-only and never reach the client
    ]
    inputs = [f"{name} {actual:g}% now vs {target:g}% target" for name, actual, target in rows]
    outside = [f"{n} {a - t:+.1f}%" for n, a, t in rows if abs(a - t) > DRIFT_BAND_PCT]
    formula = f"Drift = actual % − target %; rebalance a class when |drift| > {DRIFT_BAND_PCT:g}%"
    result = (
        f"Outside the ±{DRIFT_BAND_PCT:g}% band: {', '.join(outside)}"
        if outside
        else f"Every class is within ±{DRIFT_BAND_PCT:g}% of target"
    )
    return inputs, formula, result


def build_trace(card: CanvasCardEvent, state: Any) -> EvaluationTrace:
    """The trace for one card, from the card itself and the session's risk and tax facts."""
    slab = float(getattr(state, "tax_slab", 30) or 0)
    seed = card.what_if_seed or {}
    infl = float(seed.get("inflation_pct", 8 if getattr(state, "goal", None) else 6))
    if card.card_id == "empathy_fd":  # its bars compare against education inflation
        infl = DEFAULT_EDUCATION_INFLATION_PCT
    if card.card_type in ("goal_math", "closure_plan") and seed:
        inputs, formula, result = _goal_math(seed)
    elif card.card_type == "portfolio_benchmark" and any(
        map(_is_drift, card.distributor_view.metrics)
    ):
        inputs, formula, result = _allocation(card)
    else:
        inputs, formula, result = _fd(slab, infl)
    return EvaluationTrace(
        inputs=inputs,
        formula=formula,
        result=result,
        binding_risk=binding_risk_line(
            getattr(state, "capacity", ""), getattr(state, "tolerance", ""), state.risk
        ),
        doc_id=next((c for c in card.citations if not c.startswith("IC-")), "WM-TRUTH-01"),
        ruled_out=RULED_OUT.get(card.card_type, RULED_OUT["product_nuance"]),
    )


def with_trace(card: CanvasCardEvent, state: Any) -> CanvasCardEvent:
    """Attach a trace to a client-safe card once (cards built elsewhere keep theirs)."""
    view = card.client_safe_view
    if not card.client_view_eligible or view.evaluation_trace is not None:
        return card
    trace = build_trace(card, state).model_dump()
    text = " ".join(str(v) for v in trace.values())
    if not client_text_is_safe(text):  # defensive: never show private words to the client
        return card
    update: dict[str, Any] = {"evaluation_trace": trace}
    if card.card_type in ("goal_math", "closure_plan") and card.what_if_seed:
        update["cost_of_waiting"] = waiting_summary(card.what_if_seed)
    return card.model_copy(update={"client_safe_view": view.model_copy(update=update)})


RECEIPT_FIELDS = (
    "goal_label",
    "goal_years",
    "inflation_adjusted_target_inr",
    "agreed_monthly_sip_inr",
    "step_up_pct",
    "tax_slab_pct",
    "binding_risk_profile",
    "ruled_out_option",
    "cited_doc_ids",
    "consent_status",
    "consent_recorded_at_utc",
    "approved_at_utc",
)
CONSENT_STATUS = {True: "granted", False: "declined_quick_tap"}


def consent_of(audit: dict[str, Any]) -> tuple[str, str]:
    """(status, UTC time) from the live session's consent; never invented for a bare draft."""
    status = CONSENT_STATUS.get(audit.get("consent_granted"), "not_recorded")
    return status, str(audit.get("consent_at") or "") if status != "not_recorded" else ""


RECEIPT_RECIPE = (
    "NV- + first 8 hex of SHA-256 over the agreed terms as JSON "
    "(sorted keys, no spaces, UTF-8); no name, phone, PAN or address is in the terms."
)


def canonical_terms(
    draft: dict[str, Any], client: dict[str, Any], approved_at_utc: str
) -> dict[str, Any]:
    """The non-PII terms both parties agreed to; family names in the goal become tokens."""
    f, plan = draft.get("fields") or {}, draft.get("closure_plan") or {}
    audit = draft.get("audit") or {}
    vault = SessionVault()
    vault.register_client(client)
    years = int(f.get("years") or 0)
    consent, consent_at = consent_of(audit)
    return {
        "goal_label": str(sanitize_for_external_api(str(f.get("goal", "")), vault)),
        "goal_years": years,
        "inflation_adjusted_target_inr": calc_inflation_adjusted_corpus(
            float(f.get("goal_amount_inr") or 0), years, 8.0
        ),
        "agreed_monthly_sip_inr": int(plan.get("starter_sip_inr") or f.get("sip_amount_inr") or 0),
        "step_up_pct": plan.get("step_up_pct", 0),
        "tax_slab_pct": int(client.get("tax_slab_pct", 30)),
        "binding_risk_profile": str((audit.get("risk_trace") or {}).get("effective", "")),
        "ruled_out_option": RULED_OUT["closure_plan"],
        "cited_doc_ids": sorted({str(c).split(":")[0].strip() for c in audit.get("citations", [])}),
        "consent_status": consent,
        "consent_recorded_at_utc": consent_at,
        "approved_at_utc": approved_at_utc,
    }


def compute_commitment_receipt_id(terms: dict[str, Any]) -> str:
    """Short, recomputable code: the same terms always give the same NV-XXXXXXXX."""
    canonical = {k: terms.get(k) for k in RECEIPT_FIELDS}
    blob = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "NV-" + hashlib.sha256(blob.encode("utf-8")).hexdigest()[:8].upper()


def commitment_fields(
    draft: dict[str, Any], client: dict[str, Any], approved_at_utc: str
) -> dict[str, Any]:
    terms = canonical_terms(draft, client, approved_at_utc)
    return {
        "commitment_terms": terms,
        "commitment_receipt_id": compute_commitment_receipt_id(terms),
        "consent_status": terms["consent_status"],
        "consent_recorded_at_utc": terms["consent_recorded_at_utc"],
    }


def whatsapp_variants(draft: dict[str, Any]) -> dict[str, str]:
    """Three copy-ready recaps from the critic-checked texts (names filled in locally only)."""
    recap = draft.get("whatsapp_recap") or {}
    lang = draft.get("recap_language", "pa")
    return {
        "en_roman": str(recap.get(f"{lang}_romanized", "")),
        "pa_native": str(recap.get("pa_native", "")),
        "hi_native": str(recap.get("hi_native", "")),
    }
