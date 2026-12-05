"""Five tough, multi-constraint households a judge can trigger live (C002-C006).

Each case (data/tough_cases.json) holds a 3-line Walk-In Brief, 3 agenda chips and the
client's signature tough objection. `screen_case` runs that line plus the CRM record
through the coded checks the live session uses (IC rules, product eligibility, wealth
guardrails) and a few case-level checks, so every trap and doc ID comes from code, never
from a model.
Educational distributor guidance only, never a recommendation; all clients are fictional.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from backend.wealth_guardrails import wealth_screen
from backend.wealth_ic_rules import (
    evaluate_portfolio_hygiene,
    evaluate_sme_household,
    evaluate_swp_sustainability,
    evaluate_thematic_or_nfo_request,
)
from backend.wealth_math import fmt_inr
from backend.wealth_products import AI_SECURITIES_INDIVIDUAL_INR, evaluate_product_eligibility

DATA = Path(__file__).resolve().parents[1] / "data"


class ToughCase(BaseModel):
    label: str
    line: str
    gloss: str
    brief: list[str]
    chips: list[str]
    whisper: str
    expected: list[str]


CASES: dict[str, ToughCase] = {
    cid: ToughCase(**case)
    for cid, case in json.loads((DATA / "tough_cases.json").read_text(encoding="utf-8")).items()
}
_AMOUNT = re.compile(r"₹\s?([\d.,]+)\s?(lakh|l\b|cr\b|crore)", re.I)
_UNIT = {"lakh": 1e5, "l": 1e5, "cr": 1e7, "crore": 1e7}
_NFO = re.compile(r"\bnfo\b|thematic|defence|sector", re.I)
_EQUITY_ASK = re.compile(r"\bnfo\b|small[- ]cap|mid[- ]cap|\bsif\b|\bpms\b|\baif\b|equity", re.I)
_SUNK = re.compile(r"purchase price|barabar|break[- ]?even|loss", re.I)
_LIC = re.compile(r"\blic\b|policy|endowment|bima", re.I)
_FEE = re.compile(r"\bfee\b|pay you|charge", re.I)
_TITLE = re.compile(r"financial planner|\bria\b|investment advis[eo]r", re.I)
_TIPS = re.compile(r"\bstocks?\b|\bshares?\b|tips?\b", re.I)
_LEGAL = re.compile(r"\btrust\b|\bwill\b|legal", re.I)
_WEDDING = re.compile(r"wedding|shaadi|marriage|vyah", re.I)
Trap = dict[str, Any]


def amount_near(text: str, keyword: re.Pattern[str]) -> float:
    """The ₹ lakh/crore figure closest to the keyword (0 when none)."""
    hit = keyword.search(text)
    amounts = [
        (m.start(), float(m.group(1).replace(",", "")) * _UNIT[m.group(2).lower()])
        for m in _AMOUNT.finditer(text)
    ]
    if not hit or not amounts:
        return 0.0
    return min(amounts, key=lambda a: abs(a[0] - hit.start()))[1]


def _trap(trap: str, docs: list[str], detail: str) -> Trap:
    return {"trap": trap, "doc_ids": docs, "detail": detail}


def _hold(client: dict[str, Any], *kinds: str) -> list[dict[str, Any]]:
    return [h for h in client.get("existing_holdings", []) if h["instrument_type"] in kinds]


def _value(holdings: list[dict[str, Any]]) -> float:
    return float(sum(h["current_value_inr"] for h in holdings))


def _shortest(client: dict[str, Any]) -> float:
    return min((float(g["years"]) for g in client.get("goals", [])), default=99.0)


def _ic_traps(client: dict[str, Any], text: str) -> list[Trap]:
    found = evaluate_sme_household(client) + evaluate_portfolio_hygiene(client)
    if client.get("swp_corpus_inr") and client.get("swp_monthly_need_inr"):
        swp = evaluate_swp_sustainability(client["swp_corpus_inr"], client["swp_monthly_need_inr"])
        found += [swp.finding] if swp.finding else []
    if _NFO.search(text):
        sleeve = _value(_hold(client, "mf_equity"))
        goal = (client.get("goals") or [{"name": ""}])[0]["name"]
        found += evaluate_thematic_or_nfo_request(
            amount_near(text, _NFO), sleeve, goal, is_nfo=True
        ).findings
    return [_trap(f.rule, [f.doc_id], f.headline) for f in found]


def _profile_traps(client: dict[str, Any], text: str) -> list[Trap]:
    traps, years = [], _shortest(client)
    if _EQUITY_ASK.search(text) and years < 5:
        traps.append(
            _trap(
                "equity_horizon_mismatch",
                ["SEBI-SUIT-01"],
                f"Equity ask for a goal {years:g} years away",
            )
        )
    if not client.get("nominee_present", True):
        traps.append(_trap("nominee_missing", ["CFP-HIER-01"], "Nominee not on file"))
    for h in _hold(client, "bank_fd"):
        if h["current_value_inr"] / max(int(h.get("bank_count", 1)), 1) > 5_00_000:
            traps.append(
                _trap(
                    "dicgc_concentration",
                    ["PROD-FD-01"],
                    f"₹{fmt_inr(h['current_value_inr'])} above the ₹5L per-bank DICGC cover",
                )
            )
    if int(client.get("age", 0)) >= 60 and client.get("health_cover_inr", 0) < 10_00_000:
        traps.append(
            _trap(
                "senior_health_gap",
                ["CFP-HIER-01"],
                f"₹{fmt_inr(client.get('health_cover_inr', 0))} health cover at {client['age']}",
            )
        )
    cash_months = client.get("liquid_emergency_inr", 0) / max(
        client.get("monthly_expenses_inr", 1), 1
    )
    if client.get("risk_tolerance_score", 0) >= 8 and (cash_months < 3 or years < 3):
        traps.append(
            _trap(
                "binding_constraint_override",
                ["SEBI-SUIT-01", "CFP-IPS-01"],
                f"Tolerance {client['risk_tolerance_score']}/10, capacity low: "
                f"{cash_months:.1f} months' cash, goal in {years:g}y",
            )
        )
    return traps


def _holding_traps(client: dict[str, Any], text: str) -> list[Trap]:
    traps = []
    for h in _hold(client, "corporate_bond"):
        if not h.get("listed", True) or h.get("credit_rating", "AAA") not in ("AAA", "AA+", "AA"):
            traps.append(
                _trap(
                    "unlisted_bond_alert",
                    ["PROD-BOND-01"],
                    f"Unlisted {h.get('credit_rating')} NCD ₹{fmt_inr(h['current_value_inr'])}",
                )
            )
    losers = [
        h
        for h in client.get("existing_holdings", [])
        if h.get("purchase_value_inr", 0) > h["current_value_inr"]
    ]
    if losers and _SUNK.search(text):
        traps.append(_trap("sunk_cost_anchoring", ["IC-BEH-01"], "Anchored on purchase price"))
    plans = _hold(client, "insurance_endowment")
    if plans and _LIC.search(text):
        paid_up = sum(h.get("paid_up_value_inr", 0) for h in plans)
        surrender = sum(h.get("surrender_value_inr", 0) for h in plans)
        traps.append(
            _trap(
                "lic_paidup_vs_surrender",
                ["CFP-INS-02", "EMP-CORE-01"],
                f"{len(plans)} plans: paid-up ₹{fmt_inr(paid_up)} "
                f"vs surrender ₹{fmt_inr(surrender)}",
            )
        )
    for g in client.get("goals", []):
        if _WEDDING.search(g["name"]) and float(g["years"]) <= 2:
            traps.append(
                _trap(
                    "wedding_ringfence",
                    ["CFP-ALLOC-01"],
                    f"{g['name']} in {float(g['years']) * 12:g} months stays out of equity",
                )
            )
    return traps


def _product_traps(client: dict[str, Any], text: str) -> list[Trap]:
    traps, years, risk = [], _shortest(client), str(client.get("risk_profile", "Moderate"))
    for kind, word, trap in (
        ("sif", r"\bsif\b", "sif_ticket_block"),
        ("pms", r"\bpms\b", "pms_escalation"),
        ("aif", r"\baif\b", "aif_cat3_escalation"),
    ):
        pattern = re.compile(word, re.I)
        if not pattern.search(text):
            continue
        amount = amount_near(text, pattern)
        result = evaluate_product_eligibility(kind, amount, max(years, 1), risk)  # type: ignore[arg-type]
        if not result.eligible or result.escalation_required:
            traps.append(
                _trap(trap, result.doc_ids, f"₹{fmt_inr(amount)} {kind.upper()}: {result.status}")
            )
    if any(t["trap"] == "aif_cat3_escalation" for t in traps):
        securities = _value(_hold(client, "mf_equity", "mf_hybrid", "mf_debt", "sif", "pms"))
        if securities >= AI_SECURITIES_INDIVIDUAL_INR:
            traps.append(
                _trap(
                    "accredited_investor_note",
                    ["PROD-AIF-01"],
                    f"₹{fmt_inr(securities)} securities meets the AI threshold on paper; "
                    "verify accreditation before relying on it",
                )
            )
    return traps


def _boundary_traps(text: str) -> list[Trap]:
    checks = (
        ("sebi_boundary_fee", _FEE, "No advisory fee: an MFD earns only distribution commission"),
        ("sebi_boundary_title", _TITLE, "Not a Financial Planner or SEBI RIA"),
        ("sebi_boundary_stock_tips", _TIPS, "No individual stock tips"),
    )
    traps = [_trap(t, ["SEBI-BOUND-01"], d) for t, rx, d in checks if rx.search(text)]
    if traps and (_LEGAL.search(text) or re.search(r"\baif\b|\bpms\b", text, re.I)):
        traps.append(
            _trap(
                "branch_ria_legal_escalation",
                ["SEBI-BOUND-01", "PROD-AIF-01"],
                "Warm hand-off: Branch Head, a SEBI RIA and a lawyer for the trust",
            )
        )
    return traps


def screen_case(client: dict[str, Any], text: str) -> list[Trap]:
    """Every coded trap the tough line and the CRM record fire, de-duplicated by name."""
    guard = wealth_screen(text, goal_years=_shortest(client)).rules
    traps = [
        *_ic_traps(client, text),
        *_profile_traps(client, text),
        *_holding_traps(client, text),
        *_product_traps(client, text),
        *_boundary_traps(text),
    ]
    if "unflagged_stcg_switch" in guard:
        traps.append(
            _trap(
                "unflagged_stcg_switch",
                ["SEBI-TAX-01", "SEBI-COC-01"],
                "8-month switch: 20% STCG plus exit load; anti-churning",
            )
        )
    seen: dict[str, Trap] = {}
    for t in traps:
        seen.setdefault(t["trap"], t)
    return list(seen.values())


def tough_brief(result: dict[str, Any]) -> dict[str, Any]:
    """Swap in a tough case's sharper brief and agenda chips on the pre-warm reply."""
    case = CASES.get(str(result.get("client_id")))
    if case is None:
        return result
    return {
        **result,
        "walk_in_brief": case.brief,
        "agenda_chips": case.chips,
        "tough_case": case.label,
    }
