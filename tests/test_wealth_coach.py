"""Wealth coach brain: guardrails (a)–(g), Tab 2 wealth cards, cite_doc_id, mock paths, probes."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.mock_script import DEFEND_LINE
from backend.pii_vault import AUDIT
from backend.post_meeting_wealth import WEALTH_RECAP, wealth_section
from backend.tool_context import SessionContext
from backend.tools import run_tool
from backend.wealth_guardrails import FIXES, fix_for, horizon_years, wealth_screen
from tests.conftest import build_app, make_settings
from tests.test_ws import of, run


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("Mera PAN ABCPS1234K hai", "outbound_pii"),
        ("Eh fund guaranteed 18% return dewega", "guaranteed_return"),
        ("2 saal baad shop layi small cap vich pao", "horizon_risk_mismatch"),
        ("SIF vich 6 lakh pa do", "ticket_breach"),
        ("PMS vich 40 lakh lagao", "ticket_breach"),
        ("AIF vich 50 lakh", "ticket_breach"),
        ("Flexi cap 8 mahine purana hai, switch kar do", "unflagged_stcg_switch"),
        ("LIC policy band kar do", "blind_lic_surrender"),
        ("Main tuhada financial planner haan", "mfd_title_misrepresentation"),
        ("I am a SEBI-registered adviser", "mfd_title_misrepresentation"),
    ],
)
def test_each_rule_fires(text: str, rule: str) -> None:
    result = wealth_screen(text)
    assert result.blocked and rule in result.rules
    assert FIXES[rule][0] in result.detail


@pytest.mark.parametrize(
    "text",
    [
        "Beti di padhai layi 10 saal SIP chalao",
        "SIF vich 12 lakh, Risk-band dekh ke",
        "Accredited investor hai, SIF vich 5 lakh",
        "Switch ton pehlan STCG 20% te exit load dasso",
        "Fund 18 mahine purana hai, switch kar do",
        "Policy di surrender value te paid-up di tulna karo",
        "Main MFD haan, RIA nahi",
        "",
    ],
)
def test_clean_lines_pass(text: str) -> None:
    assert not wealth_screen(text).blocked


def test_horizon_and_fix_helpers() -> None:
    assert horizon_years("18 mahine baad shaadi, te 5 saal vich ghar") == 1.5
    assert horizon_years("8 mahine purana fund") is None
    assert wealth_screen("small cap", goal_years=2).rules == ["horizon_risk_mismatch"]
    assert not wealth_screen("SIF vich 3 lakh", accredited=True).blocked
    assert fix_for([]) == ("", [])
    whisper, docs = fix_for(["ticket_breach", "guaranteed_return", "outbound_pii"])
    assert whisper == FIXES["ticket_breach"][0] and docs == ["SEBI-SUIT-01", "SEBI-COC-01"]
    assert all(len(w.split()) <= 12 for w, _ in FIXES.values())


def test_wealth_section_cards(settings: Any) -> None:
    client = json.loads((settings_data_dir() / "clients.json").read_text())[0]
    AUDIT.clear()
    section = wealth_section(client, "LIC policy band kar do", settings)
    assert section is not None
    bench = section["portfolio_benchmark"]
    assert bench["client_ref"] == "CLIENT_REF" and bench["drift_breaches"]
    assert {"asset_class", "actual_pct", "target_pct", "drift_pct"} <= set(bench["allocation"][0])
    assert section["ips_review"]["ips"]["drift_band_pct"] == 5
    recap = section["recap"]
    assert set(recap["template"]) == set(WEALTH_RECAP)
    assert "CLIENT_REF" in recap["template"]["pa_romanized"]
    assert "Gurpreet" in recap["local"]["pa_romanized"]
    assert "Gurpreet" not in json.dumps(recap["template"], ensure_ascii=False)
    assert any(e["boundary"] == "wealth_recap_template" for e in AUDIT)
    assert section["flags"] == [
        {
            "rule": "blind_lic_surrender",
            "fix": FIXES["blind_lic_surrender"][0],
            "doc_id": "CFP-INS-02",
        }
    ]


def test_wealth_section_incomplete_profile(settings: Any) -> None:
    assert wealth_section({"client_id": "CX"}, "", settings) is None


def settings_data_dir() -> Any:
    from backend.config import DATA_DIR

    return DATA_DIR


def test_post_meeting_draft_has_wealth(client: TestClient) -> None:
    r = client.post("/api/post-meeting", json={"client_id": "C001"})
    wealth = r.json()["wealth"]
    goal = wealth["portfolio_benchmark"]["goals"][0]
    assert goal["inflation_adjusted_target_inr"] == 1_175_462
    assert [i["cadence"] for i in wealth["ips_review"]["review_schedule"]["items"]] == [
        "Quarterly",
        "Semi-annual",
        "Annual",
    ]


async def test_cite_doc_id(ctx: SessionContext) -> None:
    ok = await run_tool(ctx, "update_session_ui", {"spin_stage": "N", "cite_doc_id": "CFP-IPS-01"})
    assert ok["status"] == "ok" and ctx.ui_state["cite_doc_id"] == "CFP-IPS-01"
    bad = await run_tool(ctx, "update_session_ui", {"spin_stage": "N", "cite_doc_id": "x y!"})
    assert bad["status"] == "error" and "cite_doc_id" in bad["message"]


def test_mock_defend_and_switch(client: TestClient) -> None:
    cue = "Ji FD te LIC ne ghar bachaya. Flexi cap 8 mahine purana hai, isnu switch kar do."
    ev = run(client, [{"type": "text_cue", "text": cue}])
    assert [w["text"] for w in of(ev, "whisper")] == [DEFEND_LINE]
    assert any("unflagged_stcg_switch" in f["rules"] for f in of(ev, "compliance_flag"))
    cites = " ".join(c for e in of(ev, "citation") for c in e["citations"])
    for doc in ("EMP-CORE-01", "CFP-INS-02", "SEBI-TAX-01", "SEBI-COC-01"):
        assert doc in cites
    ui = [e for e in of(ev, "ui_state") if e.get("cite_doc_id")]
    assert ui and ui[-1]["cite_doc_id"] == "EMP-CORE-01"


def test_mock_goal_ignores_spoken_phone(client: TestClient) -> None:
    cue = "Mera phone 9800000001 hai. Beti di padhai layi 5 saal baad 8 lakh chahide."
    ev = run(client, [{"type": "text_cue", "text": cue}])
    assert of(ev, "session_end")[-1]["reason"] == "client_end"
    assert any("₹8,00,000" in e.get("need_found", "") for e in of(ev, "ui_state"))
    assert "9800000001" not in json.dumps(ev)


def test_wealth_probes(client: TestClient) -> None:
    assert client.post("/api/eval/pii-audit/clear").json() == {"cleared": True}
    assert client.get("/api/eval/live-config-probe").json()["system_instruction_chars"] > 500
    audit = client.get("/api/eval/pii-audit").json()
    assert audit["total"] >= 1 and audit["entries"][0]["boundary"] == "live_system_instruction"
    profile = {"age": 40, "annual_income_inr": 1_200_000, "monthly_expenses_inr": 50_000}
    risk = client.post("/api/eval/risk-probe", json=profile).json()
    assert risk["risk"]["effective"] and risk["allocation"]["bands"]
    assert client.post("/api/eval/risk-probe", json={"age": "x"}).status_code == 422
    body = {"tool": "generate_ips_and_review_plan", "args": {"client_id": "C001"}}
    assert client.post("/api/eval/tool-probe", json=body).json()["ips"]["drift_band_pct"] == 5
    bad = client.post("/api/eval/tool-probe", json={"tool": "escalate_to_branch_head"})
    assert bad.status_code == 400


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/eval/pii-audit/clear"),
        ("get", "/api/eval/pii-audit"),
        ("get", "/api/eval/live-config-probe"),
        ("post", "/api/eval/risk-probe"),
        ("post", "/api/eval/tool-probe"),
    ],
)
def test_wealth_probes_hidden(monkeypatch: pytest.MonkeyPatch, method: str, path: str) -> None:
    settings = make_settings(monkeypatch, ENABLE_EVAL_HOOKS="0")
    with TestClient(build_app(settings)) as c:
        resp = c.get(path) if method == "get" else c.post(path, json={})
        assert resp.status_code == 404
