"""Client Take-Home Sheet: the agreed plan in plain words, for the client to keep.

Rendered from an approved meeting record only (structured fields, no names, no transcript).
Every value passes `html.escape(quote=True)`; the page ships with a CSP that allows no script,
no images and no network (`default-src 'none'; style-src 'unsafe-inline'`), `no-store` and
`nosniff`. It carries the same fairness note as the Client View and the market-risk line.
"""

from __future__ import annotations

from typing import Any

from backend.audit_packet import PACKET_HEADERS, e
from backend.closure_engine import REVIEW_DAYS, STEP_UP_PCT, plan_lines
from backend.fairness_views import FAIRNESS_NOTE

SUMMARY_HEADERS = dict(PACKET_HEADERS)
STYLE = (
    "body{font:16px/1.55 Georgia,'Times New Roman',serif;margin:2rem auto;max-width:40rem;"
    "padding:0 1rem;color:#16191D;background:#F7F5F0}h1{font-size:1.5rem;color:#184E3B}"
    "h2{font:600 .8rem/1.2 system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;"
    "color:#B47B2B;margin-top:1.8rem}table{border-collapse:collapse;width:100%}"
    "th,td{padding:.45rem .2rem;text-align:left;border-bottom:1px solid #e3ddd0;"
    "font-variant-numeric:tabular-nums}th{font-weight:400;color:#555}"
    ".note{font:14px/1.5 system-ui,sans-serif;background:#fff;padding:.8rem 1rem;"
    "border-left:3px solid #184E3B}small{color:#555}"
)


def plan_from_record(record: dict[str, Any]) -> dict[str, Any]:
    """The stored closure plan, or one built from the record's own fields (older records)."""
    plan = record.get("closure_plan")
    if isinstance(plan, dict) and plan.get("starter_sip_inr"):
        return plan
    follow = record.get("follow_up_due") or f"within {REVIEW_DAYS} days"
    return {
        "agreed_goal": record.get("goal") or "Your goal",
        "starter_sip_inr": int(record.get("sip_amount_inr") or 0),
        "step_up_pct": STEP_UP_PCT,
        "first_action_today": "KYC check and SIP mandate",
        "next_review_date": follow,
        "sip_date": record.get("sip_date", 5),
    }


def _rows(pairs: list[tuple[str, Any]]) -> str:
    body = "".join(f"<tr><th scope='row'>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in pairs)
    return f"<table>{body}</table>"


def render_client_summary(record: dict[str, Any]) -> str:
    plan = plan_from_record(record)
    lines = plan_lines(plan)
    if plan.get("sip_date"):
        lines.insert(2, ("SIP date", f"Day {plan['sip_date']} of each month"))
    meeting = [("Meeting date", record.get("date")), ("Product", record.get("product_discussed"))]
    body = (
        "<h1>Your plan, agreed today</h1>"
        f"<h2>What we agreed</h2>{_rows(lines)}"
        f"<h2>Meeting</h2>{_rows(meeting)}"
        f"<h2>Fair to both of us</h2><p class='note'>{e(FAIRNESS_NOTE)}</p>"
        "<h2>Good to know</h2><ul><li>You can pause, lower or stop a SIP at any time.</li>"
        "<li>The step-up is optional and can be changed every year.</li>"
        "<li>Figures are illustrative at an assumed return; returns are not guaranteed.</li>"
        "</ul>"
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>Your plan {e(record.get('meeting_id'))}</title><style>{STYLE}</style></head>"
        f"<body>{body}<p><small>Prepared by your AMFI-registered mutual fund distributor; "
        "incidental guidance, not investment advice. Mutual fund investments are subject to "
        "market risks; read all scheme related documents carefully. Synthetic demo data."
        "</small></p></body></html>"
    )
