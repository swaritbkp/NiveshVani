"""Zero-PII firewall for every external API call (Gemini Live, text model, Vertex AI Search, ADK).

Raw client identity never leaves this server. Names become `CLIENT_REF` / `DEPENDENT_n`,
identifiers become `[REDACTED_<TYPE>]`, date of birth or age becomes an `age_band`, and an
address or city becomes a coarse `geo_tier`. A per-session `SessionVault` remembers the
mapping so our own UI, the local WhatsApp draft and the local CRM write can be rehydrated.
"""

from __future__ import annotations

import json
import re
from collections import deque
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from backend.observability import METRICS, get_logger

log = get_logger("pii_vault")
AUDIT: deque[dict[str, str]] = deque(maxlen=300)
OUTBOUND_KEYS = ("outbound_api_calls_checked", "outbound_pii_leaks_detected", "pii_values_blocked")

_ID_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE)),
    (
        "ACCOUNT",
        re.compile(
            r"(?i)\b(?:folio|policy|a/c|acct|account|khata)\s*(?:no\.?|number|#)?\s*[:#-]?\s*"
            r"[A-Z0-9][A-Z0-9/-]{5,19}\b"
        ),
    ),
    ("AADHAAR", re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")),
)
_KEY_TYPES: dict[str, str] = {
    "phone": "PHONE",
    "mobile": "PHONE",
    "phone_masked": "PHONE",
    "email": "EMAIL",
    "pan": "PAN",
    "aadhaar": "AADHAAR",
    "bank_account": "ACCOUNT",
    "account_number": "ACCOUNT",
    "folio": "FOLIO",
    "folio_number": "FOLIO",
    "policy_number": "POLICY",
    "kyc_status": "KYC",
}
_NAME_KEYS = frozenset({"name", "display_name", "full_name", "client_name"})
_GEO_KEYS = frozenset({"address", "street", "city", "pincode", "location"})
_AGE_KEYS = frozenset({"dob", "date_of_birth", "age"})
_METROS = frozenset(
    {"mumbai", "delhi", "new delhi", "bengaluru", "bangalore", "chennai", "kolkata", "hyderabad"}
)
_NORTH = frozenset(
    {
        "ludhiana",
        "jalandhar",
        "amritsar",
        "patiala",
        "bathinda",
        "mohali",
        "chandigarh",
        "ambala",
        "karnal",
        "kurukshetra",
        "panipat",
        "yamunanagar",
        "delhi",
        "new delhi",
        "jaipur",
        "lucknow",
        "dehradun",
        "shimla",
        "jammu",
    }
)


class PiiLeakError(RuntimeError):
    """Raised when a payload would still carry a forbidden value after scrubbing."""


def age_band(value: Any, today: date | None = None) -> str:
    """42 -> '40-44'; '1984-03-02' -> its five-year band; anything else -> 'AGE_UNKNOWN'."""
    try:
        if isinstance(value, int | float):
            age = int(value)
        else:
            born = date.fromisoformat(str(value)[:10])
            ref = today or date.today()
            age = ref.year - born.year - ((ref.month, ref.day) < (born.month, born.day))
    except ValueError:
        return "AGE_UNKNOWN"
    low = max(0, age // 5 * 5)
    return f"{low}-{low + 4}"


def geo_tier(value: Any) -> str:
    """Coarse synthetic tier: 'Ludhiana' -> 'B30_NORTH_INDIA' (not AMFI's official T30 list)."""
    text = str(value or "").lower()
    city = next((c for c in sorted(_NORTH | _METROS, key=len, reverse=True) if c in text), "")
    tier = "T30" if city in _METROS else "B30"
    return f"{tier}_NORTH_INDIA" if city in _NORTH else f"{tier}_INDIA"


@dataclass
class SessionVault:
    """Per-session token map: raw value <-> placeholder (kept on our server only)."""

    raw_to_token: dict[str, str] = field(default_factory=dict)
    display: dict[str, str] = field(default_factory=dict)
    outbound: dict[str, int] = field(default_factory=lambda: dict.fromkeys(OUTBOUND_KEYS, 0))

    def add(self, raw: str, token: str, shown: str = "") -> None:
        raw = str(raw or "").strip()
        if len(raw) >= 3:
            self.raw_to_token[raw] = token
            self.display.setdefault(token, shown or raw)

    def register_client(self, client: dict[str, Any], ref: str = "CLIENT_REF") -> None:
        """Register a client record's names, family names and identifiers."""
        full = str(client.get("name", ""))
        first = full.split()[0] if full else str(client.get("display_name", "")).split(" ")[0]
        for raw in (full, client.get("display_name", ""), first):
            self.add(str(raw), ref, first)
        for key in ("address", "city"):
            if client.get(key):
                self.add(str(client[key]), geo_tier(client[key]))
        for i, member in enumerate(client.get("family", []) or [], start=1):
            self.add(str(member.get("name", "")), f"DEPENDENT_{i}")
        for key, kind in _KEY_TYPES.items():
            if client.get(key) and kind != "KYC":
                self.add(str(client[key]), f"[REDACTED_{kind}]")
        for holding in client.get("existing_holdings", []) or []:
            if holding.get("folio"):
                self.add(str(holding["folio"]), "[REDACTED_FOLIO]")

    def forbidden_values(self) -> list[str]:
        return sorted(self.raw_to_token, key=len, reverse=True)


# The session whose outbound checks are being counted (set once per /ws/live task).
AUDIT_SCOPE: ContextVar[SessionVault | None] = ContextVar("pii_audit_scope", default=None)


def _tally(vault: SessionVault | None, key: str, n: int = 1) -> None:
    """Count on the call's own vault and the bound session (each once): per-session audit."""
    scope = AUDIT_SCOPE.get()
    for v in {id(x): x for x in (vault, scope) if x is not None}.values():
        v.outbound[key] += n


def scrub_transcript_pii(text: str) -> str:
    """Regex scrub for spoken identifiers (PAN, Aadhaar, phone, email, account/folio numbers)."""
    for kind, pattern in _ID_PATTERNS:
        text = pattern.sub(f"[REDACTED_{kind}]", text)
    return text


def _scrub_text(text: str, vault: SessionVault | None) -> str:
    for raw in vault.forbidden_values() if vault else []:
        text = re.sub(rf"(?<!\w){re.escape(raw)}(?!\w)", vault.raw_to_token[raw], text, flags=re.I)
    return scrub_transcript_pii(text)


def _scrub_field(key: str, value: Any, vault: SessionVault | None) -> Any:
    low = key.lower()
    if low in _NAME_KEYS and isinstance(value, str):
        return (vault.raw_to_token.get(value.strip()) if vault else None) or "CLIENT_REF"
    if low in _KEY_TYPES:
        return f"[REDACTED_{_KEY_TYPES[low]}]"
    if low in _AGE_KEYS:
        return age_band(value)
    if low in _GEO_KEYS:
        return geo_tier(value)
    return sanitize_for_external_api(value, vault)


def sanitize_for_external_api(payload: Any, session_vault: SessionVault | None = None) -> Any:
    """Recursively replace names, identifiers, DOB/age and address/city in any JSON payload."""
    if isinstance(payload, dict):
        renamed = {"age": "age_band", "dob": "age_band", "date_of_birth": "age_band"}
        renamed |= {"city": "geo_tier", "address": "geo_tier"}
        return {
            renamed.get(str(k).lower(), k): _scrub_field(str(k), v, session_vault)
            for k, v in payload.items()
        }
    if isinstance(payload, list | tuple):
        return [sanitize_for_external_api(v, session_vault) for v in payload]
    if isinstance(payload, str):
        return _scrub_text(payload, session_vault)
    return payload


def rehydrate_for_local_ui(text: str, session_vault: SessionVault) -> str:
    """Put display names back, for our own UI, local WhatsApp draft and local CRM write only."""
    for token, shown in session_vault.display.items():
        if not token.startswith("[REDACTED"):
            text = re.sub(rf"\b{re.escape(token)}\b", shown, text)
    return text


def _strings(payload: Any) -> str:
    """All string leaves (numbers such as rupee amounts are never PII)."""
    if isinstance(payload, dict):
        return "\n".join(_strings(v) for v in payload.values())
    if isinstance(payload, list | tuple):
        return "\n".join(_strings(v) for v in payload)
    return payload if isinstance(payload, str) else ""


def _hits(payload: Any, forbidden: list[str]) -> list[str]:
    serialized = _strings(payload)
    low = serialized.lower()
    found = [f"vault:{len(v)}" for v in forbidden if v and v.lower() in low]
    found += [kind for kind, pattern in _ID_PATTERNS if pattern.search(serialized)]
    return found


def assert_zero_pii_outbound(
    payload: Any,
    forbidden_values: list[str] | None = None,
    boundary: str = "external",
    session_vault: SessionVault | None = None,
) -> Any:
    """Scrub a payload bound for an external API; count blocked PII; refuse any leak."""
    forbidden = list(forbidden_values or [])
    forbidden += session_vault.forbidden_values() if session_vault else []
    before = _hits(payload, forbidden)
    clean = sanitize_for_external_api(payload, session_vault)
    for raw in forbidden:
        clean = _replace_all(clean, raw)
    for hit in before:
        METRICS.inc("pii_blocked", boundary=boundary, kind=hit.split(":")[0])
    METRICS.inc("pii_outbound_checks_total", boundary=boundary)
    _tally(session_vault, "outbound_api_calls_checked")
    _tally(session_vault, "pii_values_blocked", len(before))
    if _hits(clean, forbidden):
        METRICS.inc("pii_leak_refused_total", boundary=boundary)
        _tally(session_vault, "outbound_pii_leaks_detected")
        raise PiiLeakError(f"PII still present at {boundary}; payload refused")
    serialized = json.dumps(clean, ensure_ascii=False, default=str)
    AUDIT.append({"boundary": boundary, "payload": serialized[:4000]})
    if before:
        log.info("pii blocked", extra={"event_type": "pii_blocked", "rule": boundary})
    return clean


def _replace_all(payload: Any, raw: str) -> Any:
    if isinstance(payload, dict):
        return {k: _replace_all(v, raw) for k, v in payload.items()}
    if isinstance(payload, list):
        return [_replace_all(v, raw) for v in payload]
    if isinstance(payload, str) and raw:
        return re.sub(re.escape(raw), "[REDACTED]", payload, flags=re.I)
    return payload


def outbound_audit_snapshot() -> dict[str, int]:
    """Read-only totals of this process's outbound firewall counters (for audit deltas)."""
    with METRICS._lock:
        counters = {k: dict(v) for k, v in METRICS.counters.items()}

    def total(name: str) -> int:
        return int(sum(counters.get(name, {}).values()))

    return {
        "outbound_api_calls_checked": total("pii_outbound_checks_total"),
        "outbound_pii_leaks_detected": total("pii_leak_refused_total"),
        "pii_values_blocked": total("pii_blocked"),
    }
