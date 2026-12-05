"""Adoption-run UI contract for scripts/ui_smoke.py (kept apart to hold each file under 280 lines).

Static markup and JS wiring for the walk-in dialog, the Client View script switcher, the
dip-test and cost-of-waiting panel, the receipt pill, the WhatsApp copy button, the judge tour
and the Session X-Ray, plus read-only live calls (sample, 422s, client proof, unknown X-ray).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ui_product_checks import SINKS, _radios, _tag

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
PROOF = {"goal_amount_today_inr": 800000, "years": 5, "monthly_sip_inr": 5000}
XRAY = (
    "turn_generation_id",
    "prewarm_hit",
    "fastpath_hits",
    "knowledge_engine",
    "outbound_api_calls_checked",
    "outbound_pii_leaks_detected",
    "copilot_mode",
    "estimated_cost_inr",
)
NO_PII_INPUTS = re.compile(r'name="(?:pan|phone|email|aadhaar|address)"', re.I)


def _overlay(html: str) -> str:
    start = html.find('id="client-view-overlay"')
    return html[start : html.find('id="walkin-dialog"', start)] if start >= 0 else ""


def adoption_contract(html: str, http: Any) -> dict[str, bool]:
    js = {p.name: p.read_text() for p in (FRONTEND / "js").glob("*.js")}
    every = "\n".join([html, *js.values(), (FRONTEND / "sw.js").read_text()])
    dialog = _tag(html, "walkin-dialog")
    sample = http.get("/api/clients/walkin/sample").json()
    refused = [http.post("/api/clients/walkin", json={**sample, k: "x"}) for k in ("pan", "phone")]
    proof = http.post("/api/wealth/client-proof", json=PROOF)
    wait = proof.json().get("cost_of_waiting", {}) if proof.status_code == 200 else {}
    return {
        "walkin_dialog": all(a in dialog for a in ('role="dialog"', 'aria-modal="true"'))
        and "never enter phone or PAN" in html
        and "Fill Sample SME Prospect" in html
        and not NO_PII_INPUTS.search(html)
        and "Escape" in js["walkin.js"]
        and [r.status_code for r in refused] == [422, 422]
        and sample.get("display_alias") == "Prospect K",
        "script_switcher": _radios(html, "cv-script", "script", ("en_roman", "pa", "hi"))
        and "initScript" in js["fairness.js"]
        and "takehome-lang" in js["app.js"],
        "dip_and_waiting_panel": all(
            _tag(html, i) for i in ("cv-proof", "dip-steady-bar", "dip-stress-bar", "wait-line")
        )
        and "20% Market-Dip Stress Test" in html
        and "Cost of Waiting 12 Months" in html
        and "120" in js["client-proof.js"]
        and wait.get("extra_monthly_sip_inr") == 4772,
        "copy_recap_button": "disabled" in _tag(html, "copy-recap-btn")
        and "navigator.clipboard" in js["recap-share.js"]
        and "Copied" in js["recap-share.js"],
        "receipt_pill": bool(_tag(html, "receipt-pill"))
        and "Commitment Receipt" in js["recap-share.js"]
        and "commitment_receipt_id" in js["readback.js"]
        and "lang=" in js["readback.js"],
        "judge_tour_outside_overlay": bool(_tag(html, "judge-tour-strip"))
        and html.count("<li>", html.find('id="judge-tour-strip"'), html.find('id="tour-dismiss"'))
        == 5
        and "judge-tour" not in _overlay(html)
        and "tourForClientView" in js["canvas.js"],
        "session_xray": bool(_tag(html, "loop-xray"))
        and all(f'"{k}"' in js["xray.js"] for k in XRAY)
        and http.get("/api/session/no-such-session/xray").status_code == 404,
        "zero_html_sinks_adoption": not SINKS.search(every),
    }
