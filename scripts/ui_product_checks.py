"""Product-run UI contract for scripts/ui_smoke.py (kept apart to hold each file under 280 lines).

Static markup and JS wiring for the editorial UI, plus one live read-only call per surface:
intensity toggle, agenda chips, Quick-Capture chips, the "Check the math" drawer, tax-slab
what-if, the Client Take-Home export, the specialist badge and zero HTML sinks.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
SINKS = re.compile(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write")
CHIPS = ("propose_starter_sip", "ready_to_lock", "flag_nominee", "escalate_branch_head")
SEED = {"goal_amount_today_inr": 800000, "years": 5, "monthly_sip_inr": 5000}


def _tag(html: str, element_id: str) -> str:
    found = re.search(rf'<[^>]*\bid="{re.escape(element_id)}"[^>]*>', html)
    return found.group(0) if found else ""


def _radios(html: str, group: str, attr: str, values: tuple[str, ...]) -> bool:
    start = html.find(f'id="{group}"')
    block = html[start : html.find("</div>", start)] if start >= 0 else ""
    return 'role="radiogroup"' in _tag(html, group) and all(
        re.search(rf'role="radio" data-{attr}="{v}"', block) for v in values
    )


def product_contract(html: str, http: Any) -> dict[str, bool]:
    js = {p.name: p.read_text() for p in (FRONTEND / "js").glob("*.js")}
    every = "\n".join([html, *js.values(), (FRONTEND / "sw.js").read_text()])
    slabs = [
        http.post("/api/wealth/what-if", json={**SEED, "tax_slab_pct": s}) for s in (30, 20, 15)
    ]
    fd = [r.json().get("fd", {}).get("fd_real_return_pct") for r in slabs[:2]]
    return {
        "intensity_toggle": _radios(html, "intensity-group", "intensity", ("silent", "balanced"))
        and 'data-intensity="active"' in html
        and "radioGroup" in js["controls.js"]
        and "intensity" in js["controls.js"],
        "agenda_chips": bool(_tag(html, "agenda-chips"))
        and "agendaFrom" in js["brief.js"]
        and "aria-pressed" in js["brief.js"],
        "quick_capture_chips": all(f'data-capture="{c}"' in html for c in CHIPS)
        and bool(_tag(html, "capture-note"))
        and "capture" in js["controls.js"],
        "check_the_math_drawer": "<details" in _tag(html, "cv-math")
        and all(_tag(html, f"cv-math-{k}") for k in ("inputs", "formula", "result", "ruled"))
        and "evaluation_trace" in js["fairness.js"],
        "tax_slab_what_if": _radios(html, "wi-tax", "slab", ("0", "10", "20", "30"))
        and all(_tag(html, i) for i in ("wi-infl", "wi-cagr", "wi-fd"))
        and "tax_slab_pct" in js["whatif.js"]
        and fd == [-2.87, -2.22]
        and slabs[2].status_code == 422,
        "take_home_button": "Export Client Take-Home" in html
        and "disabled" in _tag(html, "takehome-btn")
        and "client-summary" in js["readback.js"],
        "specialist_badge": bool(_tag(html, "specialist-badge"))
        and "renderSpecialists" in js["readback.js"]
        and "specialist_audit" in js["readback.js"],
        "zero_html_sinks": not SINKS.search(every),
    }
