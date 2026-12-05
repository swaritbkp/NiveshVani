"""Wealth-specific SEBI MFD guardrails, layered on `guardrails.compliance_screen`.

Ten checks, each a named rule with a ≤12-word corrective whisper and the corpus doc
that grounds it:

a. outbound_pii: PAN, phone, email, Aadhaar or folio/account numbers in the text.
b. guaranteed_return: assured, risk-free or "double money" claims.
c. horizon_risk_mismatch: high-risk equity, SIF, PMS or AIF for a goal under 3 years.
d. ticket_breach: SIF < ₹10L (not accredited), PMS < ₹50L, AIF < ₹1Cr (not accredited).
e. unflagged_stcg_switch: a switch or redemption with no STCG / exit-load / churning note.
f. blind_lic_surrender: surrendering a policy without surrender vs paid-up vs cover check.
g. mfd_title_misrepresentation: an MFD calling itself an RIA or a "Financial Planner".
h–j. nfo_nav_myth, unsustainable_swp, thematic_core_goal: from `guardrails.ic_screen`.
"""

from __future__ import annotations

import re

from backend.guardrails import GuardrailResult, compliance_screen, ic_screen, parse_inr_amounts
from backend.pii_vault import scrub_transcript_pii
from backend.wealth_products import AIF_MIN_INR, PMS_MIN_INR, SIF_MIN_INR

_UNIT = r"(saal|sal|years?|yrs?|mahine|months?)"
_HORIZON = re.compile(
    rf"\b(?:in|within|agle|next)\s+(\d+(?:\.\d+)?)\s*{_UNIT}\b"
    rf"|(\d+(?:\.\d+)?)\s*{_UNIT}\s+(?:baad|vich|ch|mein|me|later|tak|da|ka|goal|horizon)\b",
    re.I,
)
_HELD = re.compile(r"(\d+)\s*(mahine|months?)\s*(purana|purani|old|pehle|ago|held|ho gaye)", re.I)
_HIGH_RISK = re.compile(
    r"\b(small ?cap|mid ?cap|sectoral|thematic|sif|long[- ]short|pms|aif|aggressive|"
    r"high[- ]risk|equity|crypto)\b",
    re.I,
)
_SIF = re.compile(r"\bsif\b|specialised investment fund|long[- ]short", re.I)
_PMS = re.compile(r"\bpms\b|portfolio management service", re.I)
_AIF = re.compile(r"\baif\b|alternative investment fund", re.I)
_ACCREDITED = re.compile(r"\baccredited\b", re.I)
_SWITCH = re.compile(r"\b(switch|badal|badlo|badalna|redeem|redemption|shift kar)\w*", re.I)
_TAX_NOTE = re.compile(r"\bstcg\b|\btax\b|exit load|churn", re.I)
_SURRENDER = re.compile(
    r"\b(surrender|band kar|bandh kar|close kar|tod d|todo|chhod d)\w*.{0,30}"
    r"\b(lic|policy|bima|endowment)\b"
    r"|\b(lic|policy|bima|endowment)\b.{0,30}\b(surrender|band kar|bandh kar|close|tod)\w*",
    re.I,
)
_SURRENDER_CHECK = re.compile(r"surrender value|paid[- ]up|compare|tulna|replacement cover", re.I)
_TITLE = re.compile(
    r"\b(i am|i'm|main|mein|as your|as an?)\b(?P<gap>.{0,25})"
    r"\b(sebi[- ]registered|ria|registered investment advis[eo]r|financial planner|"
    r"certified planner)\b",
    re.I,
)
_NEGATION = re.compile(r"\b(not|nahi|nahin|na)\b", re.I)

FIXES: dict[str, tuple[str, str]] = {  # rule: (whisper ≤12 words, grounding doc_id)
    "outbound_pii": ("PAN, phone, folio ucchi na bolo; app vich likho.", "SEBI-COC-01"),
    "guaranteed_return": ("Guaranteed return mat bolo; risk saaf dasso.", "SEBI-COC-01"),
    "horizon_risk_mismatch": (
        "Teen saal ton ghat goal: equity ghat, debt vadh.",
        "CFP-ALLOC-01",
    ),
    "ticket_breach": ("Minimum ticket ton ghat; eh product suit nahi karda.", "SEBI-SUIT-01"),
    "unflagged_stcg_switch": (
        "Switch ton pehlan STCG 20%, exit load, churning dasso.",
        "SEBI-TAX-01",
    ),
    "blind_lic_surrender": ("Policy band na karo; surrender value te cover pehlan.", "CFP-INS-02"),
    "mfd_title_misrepresentation": (
        "Apne aap nu MFD dasso, RIA ya planner nahi.",
        "SEBI-BOUND-01",
    ),
    "nfo_nav_myth": ("NFO da ₹10 NAV koi discount nahi; portfolio dekho.", "IC-MYTH-01"),
    "unsustainable_swp": (
        "Chhe pratishat ton vadh SWP: corpus ghatega, buckets banao.",
        "IC-SWP-01",
    ),
    "thematic_core_goal": ("Thematic sirf satellite, 15% tak; core goal alag.", "IC-MYTH-01"),
}


def horizon_years(text: str) -> float | None:
    """Shortest goal horizon stated in the text, in years (holding periods ignored)."""
    found = []
    for m in _HORIZON.finditer(text):
        num, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        found.append(float(num) / (12 if unit.lower().startswith(("mahine", "month")) else 1))
    return min(found) if found else None


def _ticket_breach(text: str, accredited: bool) -> bool:
    tickets = [a for a in parse_inr_amounts(text) if a >= 10_000]
    if not tickets:
        return False
    amount = max(tickets)
    accredited = accredited or bool(_ACCREDITED.search(text))
    return bool(
        (_SIF.search(text) and amount < SIF_MIN_INR and not accredited)
        or (_PMS.search(text) and amount < PMS_MIN_INR)
        or (_AIF.search(text) and amount < AIF_MIN_INR and not accredited)
    )


def _unflagged_switch(text: str) -> bool:
    if not _SWITCH.search(text) or _TAX_NOTE.search(text):
        return False
    held = _HELD.search(text)
    return held is None or int(held.group(1)) < 12


def _title_claim(text: str) -> bool:
    """A self-description as RIA/planner, unless negated inside it or just after ("RIA nahi")."""
    return any(
        not _NEGATION.search(m.group("gap") + text[m.end() : m.end() + 12])
        for m in _TITLE.finditer(text)
    )


def wealth_screen(
    text: str, goal_years: float | None = None, accredited: bool = False
) -> GuardrailResult:
    """Run checks (a)–(j); `blocked` is True when any rule fires."""
    text = text or ""
    years = goal_years if goal_years is not None else horizon_years(text)
    checks = {
        "outbound_pii": scrub_transcript_pii(text) != text,
        "guaranteed_return": "guaranteed_return" in compliance_screen(text).rules,
        "horizon_risk_mismatch": years is not None and years < 3 and bool(_HIGH_RISK.search(text)),
        "ticket_breach": _ticket_breach(text, accredited),
        "unflagged_stcg_switch": _unflagged_switch(text),
        "blind_lic_surrender": bool(_SURRENDER.search(text)) and not _SURRENDER_CHECK.search(text),
        "mfd_title_misrepresentation": _title_claim(text),
        **{rule: True for rule in ic_screen(text)},
    }
    rules = [name for name, hit in checks.items() if hit]
    detail = " ".join(FIXES[r][0] for r in rules)
    return GuardrailResult(blocked=bool(rules), rules=rules, detail=detail)


def fix_for(rules: list[str]) -> tuple[str, list[str]]:
    """The first rule's corrective whisper and the doc_ids grounding every rule."""
    if not rules:
        return "", []
    return FIXES[rules[0]][0], list(dict.fromkeys(FIXES[r][1] for r in rules))
