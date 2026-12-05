"""Veteran-IC rules, archetypes, IC guardrails, IC canvas cards and mock routing."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.canvas_cards import client_text_is_safe
from backend.canvas_ic_cards import TOPIC_META, ic_card
from backend.guardrails import ic_screen
from backend.mock_ic import IC_CUES, match_ic
from backend.prompt_cards import ARCHETYPE_REGISTER, BASE_SYSTEM_INSTRUCTION, register_hint
from backend.tool_context import SessionContext
from backend.tools import run_tool
from backend.wealth_guardrails import FIXES, wealth_screen
from backend.wealth_ic_rules import (
    ARCHETYPES,
    archetype_of,
    evaluate_portfolio_hygiene,
    evaluate_sme_household,
    evaluate_swp_sustainability,
    evaluate_thematic_or_nfo_request,
    ic_summary,
)
from tests.test_ws import of, run


@pytest.fixture
def clients() -> dict[str, dict[str, Any]]:
    from pathlib import Path

    raw = json.loads((Path(__file__).resolve().parents[1] / "data" / "clients.json").read_text())
    rows = raw["clients"] if isinstance(raw, dict) else raw
    return {c["client_id"]: c for c in rows}


def _rules(findings: list[Any]) -> list[str]:
    return [f.rule for f in findings]


def test_archetypes_cover_every_client(clients: dict[str, dict[str, Any]]) -> None:
    kinds = {archetype_of(c) for c in clients.values()}
    assert kinds == set(ARCHETYPES)
    assert clients["C001"]["client_archetype"] == "sme_business_owner"
    assert archetype_of({}) == "salaried_affluent"


def test_sme_household(clients: dict[str, dict[str, Any]]) -> None:
    assert _rules(evaluate_sme_household(clients["C006"])) == [
        "sme_ringfence",
        "sme_stp",
        "sme_mwp_awareness",
    ]
    assert _rules(evaluate_sme_household(clients["C001"])) == ["sme_mwp_awareness"]
    assert evaluate_sme_household(clients["C002"]) == []


def test_swp_sustainability_and_buckets() -> None:
    risky = evaluate_swp_sustainability(40_00_000, 40_000)
    assert risky.annual_withdrawal_rate_pct == 12.0 and not risky.sustainable
    assert risky.finding and risky.finding.rule == "swp_capital_erosion"
    assert sum(risky.buckets_inr.values()) == 40_00_000
    assert risky.buckets_inr["liquid_debt_2_3y"] == 12_00_000
    ok = evaluate_swp_sustainability(60_00_000, 25_000)
    assert ok.annual_withdrawal_rate_pct == 5.0 and ok.sustainable and ok.finding is None
    with pytest.raises(ValueError):
        evaluate_swp_sustainability(0, 10_000)


def test_portfolio_hygiene(clients: dict[str, dict[str, Any]]) -> None:
    assert _rules(evaluate_portfolio_hygiene(clients["C007"])) == ["fund_sprawl", "idle_cash_drag"]
    assert evaluate_portfolio_hygiene(clients["C002"]) == []


def test_thematic_and_nfo() -> None:
    core = evaluate_thematic_or_nfo_request(2_00_000, 3_00_000, "beti di padhai", is_nfo=True)
    assert core.over_cap and core.core_goal and core.share_of_equity_pct == 40.0
    assert [f.rule for f in core.findings] == ["thematic_satellite_cap", "nfo_nav_myth"]
    small = evaluate_thematic_or_nfo_request(50_000, 10_00_000, "satellite")
    assert not small.over_cap and not small.findings
    assert evaluate_thematic_or_nfo_request(10_000, 0, nav_inr=10).nav_myth


def test_ic_summary_is_identity_free(clients: dict[str, dict[str, Any]]) -> None:
    summary = ic_summary(clients["C003"])
    assert summary["client_archetype"] == "retiree_income"
    assert summary["swp"]["annual_withdrawal_rate_pct"] == 12.0
    assert "IC-SWP-01" in summary["doc_ids"]
    blob = json.dumps(summary, ensure_ascii=False)
    assert clients["C003"]["name"].split()[0] not in blob


def test_register_hint_and_prompt() -> None:
    assert set(ARCHETYPE_REGISTER) == set(ARCHETYPES)
    assert "shop" in register_hint("sme_business_owner")
    assert register_hint("unknown").startswith("unknown:")
    assert (
        "register_hint" in BASE_SYSTEM_INSTRUCTION
        and "evaluate_ic_rules" in BASE_SYSTEM_INSTRUCTION
    )


def test_ic_guardrails() -> None:
    assert ic_screen("NFO NAV sirf 10 rupaye, bahut sasta") == ["nfo_nav_myth"]
    assert ic_screen("40 lakh vich 40,000 har mahine SWP, safe hai") == ["unsustainable_swp"]
    assert ic_screen("40 lakh vich 20,000 har mahine SWP, safe hai") == []
    assert ic_screen("Beti di padhai layi defence fund ch pa do") == ["thematic_core_goal"]
    assert ic_screen("NFO NAV 10 sasta nahi hunda") == []
    assert ic_screen("") == []
    for rule in ("nfo_nav_myth", "unsustainable_swp", "thematic_core_goal"):
        whisper, doc = FIXES[rule]
        assert len(whisper.split()) <= 12 and doc.startswith("IC-")
        assert not wealth_screen(whisper).blocked


async def test_tool_and_cards(ctx: SessionContext) -> None:
    for topic in TOPIC_META:
        args: dict[str, Any] = {"client_id": "C001", "topic": topic}
        if topic == "swp":
            args.update(corpus_inr=40_00_000, monthly_income_inr=40_000)
        if topic == "thematic":
            args.update(amount_inr=2_00_000, goal="beti di padhai", is_nfo=True)
        payload = await run_tool(ctx, "evaluate_ic_rules", args)
        assert payload["status"] == "ok" and payload["topic"] == topic
        card = ic_card(payload, "pa")
        assert card is not None and card.card_id == TOPIC_META[topic][0]
        safe = json.dumps(card.client_safe_view.model_dump(), ensure_ascii=False)
        assert client_text_is_safe(safe) and "MWP" not in safe and "STP" not in safe
        assert card.citations
    bad = await run_tool(ctx, "evaluate_ic_rules", {"client_id": "C001", "topic": "x"})
    assert bad["status"] == "error"
    assert ic_card({"topic": "nope"}, "pa") is None


async def test_benchmark_carries_ic_summary(ctx: SessionContext) -> None:
    payload = await run_tool(ctx, "benchmark_client_portfolio", {"client_id": "C001"})
    assert payload["ic"]["client_archetype"] == "sme_business_owner"
    client = await run_tool(ctx, "crm_get_client", {"client_id_or_name": "C001"})
    assert client["register_hint"].startswith("sme_business_owner:")


def test_mock_cues_route() -> None:
    assert match_ic("NFO aa reya, 10 rupaye NAV")[0] == "thematic"  # type: ignore[index]
    assert match_ic("Monthly income layi SWP chahida")[0] == "swp"  # type: ignore[index]
    assert match_ic("Fund loss vich hai, barabar aaye taan kadhanga")[0] == "disposition"  # type: ignore[index]
    assert match_ic("Dukaan da working capital")[0] == "sme"  # type: ignore[index]
    assert match_ic("Bahut saare fund ne")[0] == "hygiene"  # type: ignore[index]
    assert match_ic("FD hi theek hai") is None
    assert all(len(c[3].split()) <= 12 for c in IC_CUES)


def test_ws_nfo_cue_card(client: TestClient) -> None:
    ev = run(client, [{"type": "text_cue", "text": "Beti di padhai layi NFO ch 2 lakh pa do?"}])
    cards = {c["card_id"]: c for c in of(ev, "canvas_card")}
    assert "ic_thematic_nav" in cards
    whispers = [w["text"] for w in of(ev, "whisper") if w["text"]]
    assert whispers and all(len(w.split()) <= 12 for w in whispers)
    flags = [r for f in of(ev, "compliance_flag") for r in f["rules"]]
    assert "thematic_core_goal" in flags
