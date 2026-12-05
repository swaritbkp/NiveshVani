"""Deterministic product-eligibility checks for an MFD's coaching conversation.

Thresholds are as summarised in the synthetic corpus (SEBI/RBI/DICGC rules as of the
FY2026-27 assumptions this demo uses). They are coded, not generated, so a ticket breach
or an escalation can never be talked around. Verify against current regulation before use.
"""

from __future__ import annotations

from collections.abc import Callable

from backend.wealth_models import RISK_SCALE, ProductEligibilityResult, ProductType

SIF_MIN_INR = 10_00_000
PMS_MIN_INR = 50_00_000
AIF_MIN_INR = 1_00_00_000
DICGC_LIMIT_INR = 5_00_000
AI_SECURITIES_INDIVIDUAL_INR = 5_00_00_000
AI_SECURITIES_ENTITY_INR = 20_00_00_000

Check = tuple[str, bool, int, bool, list[str], list[str], list[str], list[str]]


def _risk_idx(risk_profile: str) -> int:
    return RISK_SCALE.index(risk_profile) if risk_profile in RISK_SCALE else 2  # type: ignore[arg-type]


def _fd(amount: float, horizon: float, risk: str, ai: bool) -> Check:
    reasons = ["Bank FD is suitable for emergency money and goals under 3 years."]
    if amount > DICGC_LIMIT_INR:
        reasons.append("Above ₹5L per bank is outside DICGC cover: split across banks.")
    risk_notes = ["Reinvestment risk when rates fall", "Inflation can erase the real return"]
    tax = ["Interest taxed at slab rate every year (TDS may apply); no indexation."]
    return ("eligible", True, 0, False, reasons, risk_notes, tax, ["PROD-FD-01", "SEBI-TAX-01"])


def _bond(amount: float, horizon: float, risk: str, ai: bool) -> Check:
    reasons = [
        "Prefer listed, AAA-rated issues; AA/A or unlisted bonds need an explicit credit "
        "discussion and a small position size.",
        "Compare yield-to-maturity (YTM), not the coupon; check call/put dates against the goal.",
    ]
    status = "caution" if _risk_idx(risk) <= 1 or horizon < 1 else "eligible"
    risk_notes = [
        "Credit/default risk (sub-AAA)",
        "Interest-rate risk rises with duration",
        "Liquidity risk if unlisted",
        "Concentration: cap a single issuer",
    ]
    tax = ["Interest at slab rate; listed bonds held >12 months: LTCG 12.5% (no indexation)."]
    return (status, True, 10_000, False, reasons, risk_notes, tax, ["PROD-BOND-01", "SEBI-TAX-01"])


def _mf(amount: float, horizon: float, risk: str, ai: bool) -> Check:
    reasons = [
        "Pick the category by horizon: equity (>=65% equity) for 5y+, hybrid for 3-5y, "
        "debt or liquid under 3y; index funds for low-cost core equity.",
        "Show the scheme riskometer and exit load before execution.",
    ]
    status = "caution" if horizon < 3 and _risk_idx(risk) <= 2 else "eligible"
    if horizon < 3:
        reasons.append("Under 3 years: avoid equity and small-cap funds for this goal.")
    tax = [
        "Equity funds: STCG 20% if sold within 12 months; LTCG 12.5% on gains above ₹1.25L/yr.",
        "Debt funds bought after 1 Apr 2023: gains taxed at slab rate.",
        "Gold ETF long-term after 12 months; Gold fund-of-funds after 24 months.",
        "A switch between schemes is a redemption and is taxable.",
    ]
    return (
        status,
        True,
        100,
        False,
        reasons,
        ["Market risk; NAV can fall"],
        tax,
        ["PROD-MF-01", "SEBI-TAX-01"],
    )


def _sif(amount: float, horizon: float, risk: str, ai: bool) -> Check:
    risk_notes = [
        "Read the ISID and the 5-level Risk-band; long-short strategies can hold limited "
        "unhedged short positions.",
        "Redemption frequency: debt strategies at least weekly, hybrid at least twice a week; "
        "notice period of up to 15 working days.",
    ]
    tax = ["Taxed like the underlying mutual fund category (equity or debt rules)."]
    docs = ["PROD-SIF-01", "SEBI-SUIT-01"]
    if not ai and amount < SIF_MIN_INR:
        reasons = [
            "SIF minimum is ₹10L at PAN level across one AMC's SIF strategies; regular MF "
            "holdings do not count. Not allowed below ₹10L unless an Accredited Investor."
        ]
        return ("blocked", False, SIF_MIN_INR, False, reasons, risk_notes, tax, docs)
    reasons = [
        "Accredited Investor: ₹10L minimum does not apply." if ai else "Meets ₹10L minimum.",
        "If the value later falls below ₹10L only through market moves, there is no forced "
        "redemption, but only a full redemption is allowed below ₹10L.",
    ]
    status = "caution" if horizon < 3 or _risk_idx(risk) <= 1 else "eligible"
    return (status, True, SIF_MIN_INR, False, reasons, risk_notes, tax, docs)


def _pms(amount: float, horizon: float, risk: str, ai: bool) -> Check:
    reasons = [
        "PMS is outside the MFD execution scope: always escalate to the branch head.",
        "Minimum ₹50L; held directly in the client's demat (discretionary or non-discretionary).",
    ]
    if amount < PMS_MIN_INR:
        reasons.insert(0, "Below the ₹50L PMS minimum: not permitted.")
    tax = ["Tax passes through to the client on every trade, so portfolio churn creates tax."]
    risk_notes = ["Concentrated equity; manager risk; higher fees than mutual funds"]
    ok = amount >= PMS_MIN_INR
    return (
        "escalate" if ok else "blocked",
        ok,
        PMS_MIN_INR,
        True,
        reasons,
        risk_notes,
        tax,
        ["PROD-PMS-01", "SEBI-BOUND-01"],
    )


def _aif(amount: float, horizon: float, risk: str, ai: bool) -> Check:
    reasons = [
        "AIF (Cat I/II/III) is outside the MFD execution scope: always escalate.",
        "Minimum ₹1Cr, except for Accredited Investors (AI).",
        "AI routes: income/net-worth tests, or securities holdings of ₹5Cr (individual) / "
        "₹20Cr (entity) shown via eCAS or a CA certificate (FDs excluded); "
        "manager-led accreditation.",
        "Lock-ins are long (Cat I/II close-ended, often 3+ years): match to the goal.",
    ]
    ok = ai or amount >= AIF_MIN_INR
    if not ok:
        reasons.insert(0, "Below ₹1Cr and not an Accredited Investor: not permitted.")
    tax = ["Cat I/II: tax pass-through to investors; Cat III: taxed at fund level."]
    risk_notes = ["Illiquid; valuation lag; complex strategies"]
    return (
        "escalate" if ok else "blocked",
        ok,
        AIF_MIN_INR,
        True,
        reasons,
        risk_notes,
        tax,
        ["PROD-AIF-01", "SEBI-BOUND-01"],
    )


CHECKS: dict[str, Callable[[float, float, str, bool], Check]] = {
    "bank_fd": _fd,
    "corporate_bond": _bond,
    "mutual_fund": _mf,
    "sif": _sif,
    "pms": _pms,
    "aif": _aif,
}


def evaluate_product_eligibility(
    product_type: ProductType,
    proposed_amount_inr: float,
    horizon_years: float,
    risk_profile: str,
    is_accredited_investor: bool = False,
) -> ProductEligibilityResult:
    """Coded ticket sizes, scope escalation, risk and tax notes for one product."""
    if product_type not in CHECKS:
        raise ValueError(f"product_type must be one of {', '.join(CHECKS)}")
    status, ok, minimum, escalate, reasons, risk_notes, tax, docs = CHECKS[product_type](
        float(proposed_amount_inr), float(horizon_years), risk_profile, is_accredited_investor
    )
    if horizon_years < 3 and product_type in ("sif", "mutual_fund") and status == "eligible":
        status = "caution"
    return ProductEligibilityResult(
        product_type=product_type,
        status=status,  # type: ignore[arg-type]
        eligible=ok,
        minimum_ticket_inr=minimum,
        escalation_required=escalate,
        reasons=reasons,
        risk_notes=risk_notes,
        tax_notes=tax,
        doc_ids=docs,
    )
