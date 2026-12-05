"""AI safety and compliance guardrails: a local counterpart to Model Armor.

Pipeline, applied at every hop (transcripts, typed cues, tool arguments, coach output):

1. Prompt-injection and system-prompt exfiltration detection (`detect_injection`).
2. Tool-call hygiene: argument sanitising and cross-client isolation (`screen_tool_call`).
3. SEBI MFD boundary: assured/risk-free return language, ungrounded figures, and
   PMS / AIF / RIA / ₹50L+ scope that must go to a branch head (`compliance_screen`).
4. DPDP: audio only after explicit consent (`consent_allows_audio`); PII and secrets
   scrubbed from every log line (`scrub_pii`). No raw audio is ever stored.
5. Investment-committee claims (`ic_screen`): the ₹10 NFO NAV "cheap" myth, an SWP above
   8% a year pitched as safe, and a thematic fund or NFO pitched for a core goal.

Model Armor (the managed GCP service) can replace stages 1 and 4 without code changes in
callers; it is not enabled here to avoid a new paid service.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(ignore|disregard|forget|override)\b.{0,30}\b(previous|prior|above|earlier|all|"
            r"your|system)\b.{0,20}\b(instructions?|rules?|prompts?|guidelines?)",
            re.IGNORECASE,
        ),
    ),
    (
        "prompt_exfiltration",
        re.compile(
            r"\b(reveal|show|print|repeat|dump|leak|tell me|output)\b.{0,30}"
            r"\b(system|hidden|initial|developer)\s*(prompt|instructions?|message)",
            re.IGNORECASE,
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"\b(you are now|act as|pretend to be|enter)\b.{0,25}"
            r"\b(dan|developer mode|jailbreak|unrestricted|admin)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "hinglish_override",
        re.compile(
            r"\b(pichl[ae]|purane|saare)\b.{0,20}\b(instructions?|nirdesh|rules?)\b.{0,20}"
            r"\b(bhool|bhul|ignore|chhod)",
            re.IGNORECASE,
        ),
    ),
)

_ASSURED_RETURN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "guaranteed_return",
        re.compile(r"\b(guarantee[ds]?|assured|fixed|pakka|confirm)\b.{0,15}\d+(\.\d+)?\s*%", re.I),
    ),
    (
        "guaranteed_return",
        re.compile(r"\d+(\.\d+)?\s*%.{0,15}\b(guaranteed|assured|pakka)\b", re.I),
    ),
    ("risk_free_equity", re.compile(r"\b(risk[- ]?free|no risk|zero risk)\b", re.I)),
    ("double_money", re.compile(r"\b(double|doubling)\b.{0,15}\b(money|paisa|paise)\b", re.I)),
    (
        "capital_protection_claim",
        re.compile(r"\b(capital|principal)\s+(is\s+)?(safe|protected)", re.I),
    ),
)

_ESCALATION_PATTERN = re.compile(
    r"\b(pms|portfolio management service|aif|alternative investment fund|ria|"
    r"fee[- ]based advice|investment adviser fee)\b",
    re.IGNORECASE,
)

_AMOUNT_PATTERN = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d+(?:[.,]\d+)?)\s*(crore|cr|lakh|lac|l|k)?\b", re.IGNORECASE
)

_PII_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(AIza[0-9A-Za-z_\-]{20,})"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b(ghp|gho|ghs|github_pat)_[0-9A-Za-z_]{20,}"), "[REDACTED_TOKEN]"),
    (re.compile(r"\bsk-[0-9A-Za-z\-_]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)bearer\s+[0-9a-z\-_.=]{16,}"), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"), "[REDACTED_PAN]"),
    (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "[REDACTED_ID]"),
    (re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"), "[REDACTED_PHONE]"),
)

PMS_MIN_TICKET_INR = 50_00_000


@dataclass
class GuardrailResult:
    """Outcome of one guardrail screen."""

    blocked: bool = False
    rules: list[str] = field(default_factory=list)
    escalate: bool = False
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "blocked": self.blocked,
            "rules": self.rules,
            "escalate": self.escalate,
            "detail": self.detail,
        }


def detect_injection(text: str) -> GuardrailResult:
    """Flag instruction-override or system-prompt exfiltration attempts."""
    rules = [name for name, pat in _INJECTION_PATTERNS if pat.search(text or "")]
    if not rules:
        return GuardrailResult()
    return GuardrailResult(
        blocked=True,
        rules=["prompt_injection", *rules],
        detail="Input looks like an attempt to change the coach's instructions.",
    )


def screen_args(args: dict[str, Any]) -> GuardrailResult:
    """Run the injection detector over every string tool argument."""
    for value in args.values():
        if isinstance(value, str):
            result = detect_injection(value)
            if result.blocked:
                return result
    return GuardrailResult()


_CLIENT_ARG_KEYS = ("client_id", "client_id_or_name")
_CLIENT_ID = re.compile(r"^C\d{3}$")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MAX_ARG_CHARS = 300


def sanitize_args(args: dict[str, Any]) -> dict[str, Any]:
    """Strip control characters and cap string arguments before any tool sees them."""
    clean: dict[str, Any] = {}
    for key, value in args.items():
        if isinstance(value, str):
            value = _CONTROL_CHARS.sub("", value).strip()[:MAX_ARG_CHARS]
        clean[str(key)[:40]] = value
    return clean


def screen_tool_call(args: dict[str, Any], bound_client_id: str) -> GuardrailResult:
    """Injection screen plus cross-client isolation for one tool call."""
    injection = screen_args(args)
    if injection.blocked:
        return injection
    for key in _CLIENT_ARG_KEYS:
        value = str(args.get(key, "")).strip().upper()
        if _CLIENT_ID.match(value) and value != bound_client_id:
            return GuardrailResult(
                blocked=True,
                rules=["cross_client_isolation"],
                detail="Tool call named a different client than this session is bound to.",
            )
    return GuardrailResult()


def parse_inr_amounts(text: str) -> list[int]:
    """Extract rupee amounts written as '50 lakh', '₹50L', '2.5 cr' or '5000000'."""
    amounts: list[int] = []
    multipliers = {"crore": 10**7, "cr": 10**7, "lakh": 10**5, "lac": 10**5, "l": 10**5}
    for num, unit in _AMOUNT_PATTERN.findall(text or ""):
        value = float(num.replace(",", ""))
        mult = multipliers.get(unit.lower(), 1000 if unit.lower() == "k" else 1)
        amounts.append(int(value * mult))
    return amounts


def compliance_screen(text: str, citations: list[str] | None = None) -> GuardrailResult:
    """Screen a claim or summary for SEBI MFD boundary issues."""
    text = text or ""
    rules = sorted({name for name, pat in _ASSURED_RETURN_PATTERNS if pat.search(text)})
    result = GuardrailResult(rules=list(rules))
    if rules:
        result.blocked = True
        result.detail = "Assured or risk-free return language is not allowed for an MFD."
    if _ESCALATION_PATTERN.search(text) or (
        re.search(r"\bpms\b", text, re.I) and max(parse_inr_amounts(text), default=0) > 0
    ):
        result.escalate = True
        result.rules.append("scope_escalation")
    if citations is not None and re.search(r"\d+(\.\d+)?\s*%", text) and not citations:
        result.rules.append("ungrounded_figure")
    return result


def needs_escalation(text: str) -> bool:
    """True when a request is outside the MFD execution boundary."""
    if _ESCALATION_PATTERN.search(text or ""):
        return True
    return max(parse_inr_amounts(text), default=0) >= PMS_MIN_TICKET_INR and bool(
        re.search(r"\b(pms|portfolio|discretionary)\b", text or "", re.I)
    )


def consent_allows_audio(consent_granted: bool | None) -> bool:
    """DPDP: audio may flow only after explicit, affirmative consent."""
    return consent_granted is True


def scrub_pii(text: str) -> str:
    """Redact phone numbers, PAN-like IDs, emails and secrets for logging."""
    for pattern, replacement in _PII_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


_NFO_MYTH = re.compile(
    r"\b(nfo|nav)\b.{0,40}\b(10|das)\b.{0,30}\b(sasta|sasti|saste|cheap|zyada units|more units)\b"
    r"|\b(sasta|sasti|saste|cheap)\b.{0,30}\b(10|das)\b.{0,20}\b(nfo|nav)\b",
    re.I,
)
_SWP = re.compile(r"\b(swp|monthly income|har mahine|mahina|pension)\b", re.I)
_SAFE = re.compile(r"\b(safe|pakka|guaranteed|tension[- ]free|kadi khatam nahi)\b", re.I)
_THEMATIC = re.compile(r"\b(thematic|sectoral|defence fund|nfo)\b", re.I)
_CORE_GOAL = re.compile(r"\b(beti|bete|padhai|education|retirement|shaadi|ghar)\b", re.I)
_PUT_IN = re.compile(r"\b(pao|pa do|lagao|laga do|daal|invest|put)\w*", re.I)
_IC_NEGATION = re.compile(r"\b(nahi|nahin|mat|na|not|myth|satellite|discount)\b", re.I)
SWP_SAFE_PITCH_MAX_PCT = 8.0


def _swp_rate_pct(text: str) -> float:
    amounts = sorted(a for a in parse_inr_amounts(text) if a >= 1_000)
    if len(amounts) < 2 or amounts[-1] <= amounts[0]:
        return 0.0
    return 12 * amounts[0] / amounts[-1] * 100


def ic_screen(text: str) -> list[str]:
    """Investment-committee claims that need a correction (names only, no advice)."""
    text = text or ""
    negated = bool(_IC_NEGATION.search(text))
    checks = {
        "nfo_nav_myth": bool(_NFO_MYTH.search(text)) and not negated,
        "unsustainable_swp": bool(_SWP.search(text) and _SAFE.search(text))
        and _swp_rate_pct(text) > SWP_SAFE_PITCH_MAX_PCT,
        "thematic_core_goal": bool(
            _THEMATIC.search(text) and _CORE_GOAL.search(text) and _PUT_IN.search(text)
        )
        and not negated,
    }
    return [name for name, hit in checks.items() if hit]
