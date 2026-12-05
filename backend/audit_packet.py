"""Compliance audit packet: what was consented, decided, edited, cited and checked.

The packet is built from structured, PII-free fields only (client_id, never a name):

* consent + timestamp, and the fact that no raw audio is stored;
* the risk trace (capacity, tolerance, the binding one) and allocation drift and flags;
* the voice-edit diff and the approval time; citations and the review schedule; ARN/EUIN;
* the Zero-PII badge: outbound calls the firewall checked and leaks it detected, counted on
  this session's own `SessionVault` (so two live sessions never share a count); the
  process-wide Prometheus totals stay as they were.

It is persisted on the meeting record at approval and rendered as a static HTML page in
which every value passes through `html.escape(quote=True)`. Nothing here is logged.
"""

from __future__ import annotations

import html
from collections import OrderedDict
from datetime import UTC, datetime
from typing import Any

from backend.fairness_views import RECEIPT_RECIPE
from backend.pii_vault import SessionVault, outbound_audit_snapshot

MAX_SESSIONS = 500
COUNTERS = ("outbound_api_calls_checked", "outbound_pii_leaks_detected", "pii_values_blocked")
SESSION_AUDIT: OrderedDict[str, dict[str, Any]] = OrderedDict()
PACKET_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
}


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def counter_delta(before: dict[str, int], after: dict[str, int]) -> dict[str, int]:
    return {k: max(0, after.get(k, 0) - before.get(k, 0)) for k in COUNTERS}


def _add(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    return {k: a.get(k, 0) + b.get(k, 0) for k in COUNTERS}


# ---------- session side (opened and closed by /ws/live) ----------
def audit_open(session_id: str, consent: bool, vault: SessionVault | None = None) -> None:
    """First connect records consent; `vault` carries this session's own outbound counts."""
    if session_id in SESSION_AUDIT:  # a reconnect keeps the original consent and baseline
        if vault is not None:
            SESSION_AUDIT[session_id]["vaults"].append(vault)
        return
    SESSION_AUDIT[session_id] = {
        "consent_granted": consent,
        "consent_at": now_iso(),
        "baseline": outbound_audit_snapshot(),
        "counters": dict.fromkeys(COUNTERS, 0),
        "vaults": [vault] if vault is not None else [],
    }
    while len(SESSION_AUDIT) > MAX_SESSIONS:
        SESSION_AUDIT.popitem(last=False)


def _live_counts(entry: dict[str, Any]) -> dict[str, int]:
    if entry.get("vaults"):
        return {k: sum(int(v.outbound.get(k, 0)) for v in entry["vaults"]) for k in COUNTERS}
    return counter_delta(entry["baseline"], outbound_audit_snapshot())


def audit_close(session_id: str) -> None:
    entry = SESSION_AUDIT.get(session_id)
    if entry is not None:
        entry["counters"] = _live_counts(entry)
        entry["ended_at"] = now_iso()


def session_audit(session_id: str) -> dict[str, Any]:
    entry = SESSION_AUDIT.get(session_id or "")
    if entry is None:
        return {"consent_granted": None, "consent_at": "", "counters": dict.fromkeys(COUNTERS, 0)}
    counters = entry["counters"]
    if "ended_at" not in entry:  # still live: count up to now
        counters = _live_counts(entry)
    return {
        "consent_granted": entry["consent_granted"],
        "consent_at": entry["consent_at"],
        "session_ended_at": entry.get("ended_at", ""),
        "counters": counters,
    }


# ---------- draft side ----------
def _risk_trace(wealth: dict[str, Any]) -> dict[str, Any]:
    risk = dict((wealth.get("portfolio_benchmark") or {}).get("risk") or {})
    ips_risk = ((wealth.get("ips_review") or {}).get("ips") or {}).get("risk") or {}
    if ips_risk.get("required_return_pct") is not None:
        risk["required_return_pct"] = ips_risk["required_return_pct"]
    return risk


def build_audit(draft: dict[str, Any], session_id: str, draft_counters: dict[str, int]) -> dict:
    """The audit block stored on the draft and, at approval, on the meeting record."""
    wealth = draft.get("wealth") or {}
    bench = wealth.get("portfolio_benchmark") or {}
    ips = wealth.get("ips_review") or {}
    session = session_audit(session_id)
    flags = [str(f["rule"]) for f in wealth.get("flags", [])]
    flags += [str(r) for r in (draft.get("compliance") or {}).get("rules", [])]
    citations = list(draft.get("citations", []))
    citations += list((ips.get("ips") or {}).get("doc_ids", []))
    citations += [str(f["doc_id"]) for f in wealth.get("flags", [])]
    return {
        "consent_granted": session["consent_granted"],
        "consent_at": session["consent_at"],
        "raw_audio_stored": False,
        "risk_trace": _risk_trace(wealth),
        "allocation_drift": bench.get("allocation", []),
        "drift_breaches": bench.get("drift_breaches", []),
        "portfolio_flags": bench.get("concentration_flags", []) + bench.get("protection_flags", []),
        "guardrail_flags": flags,
        "voice_edit_diff": draft.get("corrections", []),
        "citations": list(dict.fromkeys(citations)),
        "review_schedule": [
            f"{i['cadence']}: {i['focus']}"
            for i in (ips.get("review_schedule") or {}).get("items", [])
        ],
        "distributor": draft.get("distributor", {}),
        "zero_pii": _add(session["counters"], draft_counters),
        "draft_created_at": now_iso(),
    }


# ---------- HTML ----------
STYLE = (
    "body{font:15px/1.5 system-ui,sans-serif;margin:2rem auto;max-width:52rem;color:#1d2a24}"
    "h1{font-size:1.4rem}h2{font-size:1rem;margin-top:1.6rem;border-bottom:1px solid #ccd}"
    "table{border-collapse:collapse}td,th{padding:.2rem .6rem;text-align:left;"
    "font-variant-numeric:tabular-nums}.badge{display:inline-block;padding:.3rem .7rem;"
    "border-radius:1rem;background:#1f4d3a;color:#fff}.warn{background:#8a4b2b}"
)


def e(value: Any) -> str:
    return html.escape("—" if value is None or value == "" else str(value), quote=True)


def _items(values: list[Any]) -> str:
    if not values:
        return "<p>None recorded.</p>"
    return "<ul>" + "".join(f"<li>{e(v)}</li>" for v in values) + "</ul>"


def _rows(pairs: list[tuple[str, Any]]) -> str:
    body = "".join(f"<tr><th scope='row'>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in pairs)
    return f"<table>{body}</table>"


def _drift(rows: list[dict[str, Any]]) -> str:
    head = "<tr><th>Asset class</th><th>Now %</th><th>Target %</th><th>Drift %</th></tr>"
    body = "".join(
        f"<tr><td>{e(r.get('asset_class'))}</td><td>{e(r.get('actual_pct'))}</td>"
        f"<td>{e(r.get('target_pct'))}</td><td>{e(r.get('drift_pct'))}</td></tr>"
        for r in rows
    )
    return f"<table>{head}{body}</table>" if rows else "<p>None recorded.</p>"


def _diff(rows: list[dict[str, Any]]) -> list[str]:
    return [f"{d.get('field')}: {d.get('old')} → {d.get('new')} ({d.get('source')})" for d in rows]


def _badge(zero: dict[str, Any]) -> str:
    leaks = int(zero.get("outbound_pii_leaks_detected", 0) or 0)
    tone = "badge warn" if leaks else "badge"
    return (
        f"<p class='{tone}'>Zero-PII · {e(zero.get('outbound_api_calls_checked', 0))} outbound "
        f"calls checked · {e(leaks)} leaks detected · "
        f"{e(zero.get('pii_values_blocked', 0))} values tokenised</p>"
    )


def _receipt(record: dict[str, Any]) -> str:
    """The same NV code as the client's take-home, with the terms it was hashed from."""
    code, terms = record.get("commitment_receipt_id"), record.get("commitment_terms") or {}
    if not code:
        return "<p>Not issued (record approved before receipts existed).</p>"
    rows = _rows(
        [(k, ", ".join(map(str, v)) if isinstance(v, list) else v) for k, v in terms.items()]
    )
    recipe = f"<p><small>{e(RECEIPT_RECIPE)}</small></p>"
    return f"<p id='commitment-receipt'><b>{e(code)}</b></p>{rows}{recipe}"


CONSENT_LABEL = {"granted": "Granted", "declined_quick_tap": "Declined (Silent Quick-Tap)"}


def render_audit_packet(record: dict[str, Any]) -> str:
    """Static, escaped HTML for one meeting record (works for records without an audit)."""
    a = record.get("audit") or {}
    dist = a.get("distributor") or {}
    status = record.get("consent_status") or {True: "granted", False: "declined_quick_tap"}.get(
        a.get("consent_granted"), "not_recorded"
    )
    consent = CONSENT_LABEL.get(status)
    sections = [
        (
            "Meeting",
            _rows(
                [
                    ("Record", record.get("meeting_id")),
                    ("Client ID", record.get("client_id")),
                    ("Date", record.get("date")),
                    ("Goal", record.get("goal")),
                    ("SIP (INR/month)", record.get("sip_amount_inr")),
                    ("Product", record.get("product_discussed")),
                ]
            ),
        ),
        (
            "Consent",
            _rows(
                [
                    ("Client consent", consent or "Not recorded"),
                    ("Consent status", status),
                    (
                        "Consent time (UTC)",
                        record.get("consent_recorded_at_utc") or a.get("consent_at"),
                    ),
                    (
                        "Raw audio stored",
                        "No, zero bytes" if not a.get("raw_audio_stored") else "Yes",
                    ),
                ]
            ),
        ),
        ("Risk trace", _rows(list((a.get("risk_trace") or {}).items()))),
        ("Allocation drift", _drift(a.get("allocation_drift", []))),
        (
            "Drift breaches and flags",
            _items(
                a.get("drift_breaches", [])
                + a.get("portfolio_flags", [])
                + a.get("guardrail_flags", [])
            ),
        ),
        (
            "Voice-edit diff and approval",
            _items(_diff(a.get("voice_edit_diff", [])))
            + _rows(
                [
                    ("Approved by", record.get("approved_by")),
                    ("Approved at (UTC)", a.get("approved_at")),
                ]
            ),
        ),
        ("Citations", _items(a.get("citations", []))),
        ("Review schedule", _items(a.get("review_schedule", []))),
        ("Distributor", _rows([("ARN", dist.get("arn")), ("EUIN", dist.get("euin"))])),
        ("Zero-PII firewall", _badge(a.get("zero_pii") or {})),
        ("Commitment receipt", _receipt(record)),
    ]
    body = "".join(f"<h2>{e(title)}</h2>{content}" for title, content in sections)
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>Audit packet {e(record.get('meeting_id'))}</title><style>{STYLE}</style></head>"
        f"<body><h1>Nivesh Vaani · Meeting audit packet</h1>{body}"
        "<p><small>Synthetic demo data. Mutual fund investments are subject to market risks; "
        "read all scheme related documents carefully.</small></p></body></html>"
    )
