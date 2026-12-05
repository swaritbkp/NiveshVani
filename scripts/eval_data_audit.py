"""Eval scenario 34: a programmatic audit of the repository's own synthetic data.

Four client archetypes, the 26+ core knowledge documents, the demo cue beats and the Branch
Insights seed meetings: consistency, completeness, no orphans, and no real bank, employer or
personal-data strings. It reads files next to this script, so it runs the same in both modes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.corpus import BM25Index, chunk_sections, load_docs
from backend.name_guard import is_clean
from backend.prompt_cards import ARCHETYPE_LABEL, ARCHETYPE_REGISTER
from backend.wealth_ic_rules import ARCHETYPES, archetype_of
from scripts.eval_scenarios import Result
from scripts.synthetic_audit import _NOTES, tax_slab_pct

ROOT = Path(__file__).resolve().parents[1]


def _client_consistent(c: dict[str, Any]) -> bool:
    goals = " ".join(g["name"].lower() for g in c["goals"])
    return (
        (c["monthly_emi_inr"] > 0) == (c["liabilities_inr"] > 0)
        and not ("education" in goals and not c["dependents"])
        and c["tax_slab_pct"] == tax_slab_pct(c["annual_income_inr"])
        and isinstance(c["nominee_present"], bool)
        and bool(c["prior_notes"])
        and c["synthetic"] is True
    )


def s34_data_audit(d: Any) -> Result:
    checks: dict[str, bool] = {}
    clients = json.loads((ROOT / "data" / "clients.json").read_text())
    meetings = json.loads((ROOT / "data" / "meetings.json").read_text())
    kinds = {archetype_of(c) for c in clients}
    checks["4_archetypes"] = set(ARCHETYPES) == kinds and all(
        a in ARCHETYPE_REGISTER and a in ARCHETYPE_LABEL and a in _NOTES for a in ARCHETYPES
    )
    odd = [c["client_id"] for c in clients if not _client_consistent(c)]
    checks["clients_consistent"] = not odd
    core = sorted((ROOT / "data" / "knowledge_docs").glob("*.md"))
    index = BM25Index(chunk_sections(load_docs()))
    unreachable = []
    for doc in load_docs(supplementary=False):
        hits = {h.doc_id for h, _ in index.search(" ".join(doc.keywords), top_k=5)}
        unreachable += [doc.doc_id] * (doc.doc_id not in hits)
    code = " ".join(p.read_text() for p in (ROOT / "backend").glob("*.py"))
    cited = set(re.findall(r"\b(?:CFP|EMP|IC|PB|PROD|SEBI|WM)-[A-Z]+-\d{2}\b", code))
    dangling = sorted(cited - {p.stem for p in core})
    checks["26_docs_no_orphans"] = len(core) >= 26 and not unreachable and not dangling
    ids = {c["client_id"] for c in clients}
    fs = {p.stem for p in (ROOT / "data" / "knowledge_docs" / "supplementary").glob("*.md")}
    checks["insight_seeds_linked"] = all(
        m["client_id"] in ids
        and m["stage_reached"] in {"S", "P", "I", "N", "READBACK"}
        and m["product_discussed"] in fs
        and m["synthetic"] is True
        for m in meetings
    )
    from backend.mock_live import BEATS

    html = (ROOT / "frontend" / "index.html").read_text()
    audio = (ROOT / "scripts" / "generate_sim_audio.py").read_text()
    beats = {int(b) for b in re.findall(r'data-beat="(\d)"', html)}
    checks["cues_complete"] = beats == set(range(1, 5)) == {k for k in BEATS if k <= 4} and all(
        f"beat{b}_" in audio for b in beats
    )
    texts = [p.read_text() for p in core] + [json.dumps(meetings, ensure_ascii=False)]
    texts += [(ROOT / "backend" / f).read_text() for f in ("prompt_cards.py", "mock_script.py")]
    pii = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b|\b[6-9]\d{9}\b|@[a-z]+\.(?:com|in)\b")
    checks["no_bank_employer_pii"] = all(is_clean(t) and not pii.search(t) for t in texts)
    bad = [k for k, ok in checks.items() if not ok]
    return not bad, (
        f"archetypes {sorted(kinds)}; {len(clients)} clients, inconsistent {odd}; {len(core)} core "
        f"docs, unreachable {unreachable}, dangling citations {dangling}; {len(meetings)} insight "
        f"seeds linked; cue beats {sorted(beats)}; failed {bad}"
    )
