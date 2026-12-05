"""Five tough households (C002-C006): every coded trap fires from the CRM record plus the
signature line, live over the WebSocket and over HTTP, with no client name leaving the server."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.crm_store import LocalJsonStore
from backend.tough_live import CLIENT_POINTS, run_tough, tough_card
from backend.tough_scenarios import CASES, amount_near, screen_case
from tests.test_ws import of, run

TOUGH = ("C006", "C003", "C004", "C005", "C002")


@pytest.fixture(scope="module")
def clients() -> dict[str, dict[str, Any]]:
    return {c["client_id"]: c for c in LocalJsonStore()._seed_clients}


@pytest.mark.parametrize("cid", TOUGH)
def test_every_case_fires_its_full_trap_set(clients: dict, cid: str) -> None:
    traps = screen_case(clients[cid], CASES[cid].line)
    fired = {t["trap"] for t in traps}
    assert set(CASES[cid].expected) <= fired
    assert all(t["doc_ids"] for t in traps) and fired <= set(CLIENT_POINTS) | {
        "sebi_boundary_title",
        "sebi_boundary_stock_tips",
    }
    card = tough_card(cid, traps, "pa").model_dump()
    view = card["client_safe_view"]
    blob = json.dumps([view["title_en"], view["bars_or_points"]], ensure_ascii=False)
    assert clients[cid]["name"].split()[0] not in json.dumps(card, ensure_ascii=False)
    assert not any(w in blob for w in ("IC-", "SEBI", "escalat", "STCG", "NFO", "PMS"))


def test_doc_ids_and_amounts(clients: dict) -> None:
    docs = {
        cid: {d for t in screen_case(clients[cid], CASES[cid].line) for d in t["doc_ids"]}
        for cid in TOUGH
    }
    assert {"IC-SME-01", "IC-MYTH-01"} <= docs["C006"]
    assert {"IC-SWP-01", "PROD-FD-01"} <= docs["C003"]
    assert {"PROD-SIF-01", "SEBI-TAX-01", "SEBI-COC-01", "IC-MYTH-01", "PROD-BOND-01"} <= docs[
        "C004"
    ]
    assert {"IC-BEH-01", "CFP-INS-02", "EMP-CORE-01", "PROD-PMS-01"} <= docs["C005"]
    assert {"SEBI-BOUND-01", "PROD-AIF-01"} <= docs["C002"]
    import re

    assert (
        amount_near(
            "₹12 lakh aaya hai, naye NFO mein do. Factory ka ₹4 lakh rehne do", re.compile("NFO")
        )
        == 12e5
    )
    assert amount_near("put ₹1 Cr in an AIF", re.compile("AIF")) == 1e7
    assert amount_near("no money here", re.compile("AIF")) == 0.0
    assert screen_case(clients["C001"], "FD hi theek hai ji") == screen_case(clients["C001"], "")


@pytest.mark.parametrize("cid", TOUGH)
def test_live_trigger_over_websocket(client: TestClient, cid: str) -> None:
    ev = run(client, [{"type": "simulate_tough"}], f"client_id={cid}&lang=pa&consent=granted")
    result = of(ev, "tough_case")[0]
    assert result["ok"] is True and result["missing"] == [] and result["pii_leaks"] == 0
    card = next(c for c in of(ev, "canvas_card") if c["card_id"] == "tough_case")
    assert card["citations"] and card["client_safe_view"]["bars_or_points"]
    assert any(t["speaker"] == "client" for t in of(ev, "transcript"))
    names = {c["name"].split()[0] for c in LocalJsonStore()._seed_clients}
    assert not any(n in json.dumps(ev, ensure_ascii=False) for n in names)


def test_prewarm_brief_chips_and_http_route(client: TestClient) -> None:
    warm = client.post("/api/session/prewarm", json={"client_id": "C006"}).json()
    assert warm["agenda_chips"] == CASES["C006"].chips
    assert warm["walk_in_brief"] == CASES["C006"].brief
    assert (
        "agenda_chips" not in client.post("/api/session/prewarm", json={"client_id": "C001"}).json()
    )
    assert client.post("/api/session/nosuch/simulate-tough-utterance").status_code == 404
    ev = run(client, [{"type": "simulate_tough"}])
    assert of(ev, "tough_case")[0]["reason"] == "no_tough_case"


async def test_run_tough_refuses_unknown_client() -> None:
    class Ctx:
        client_id = "C999"

    class Rt:
        ctx = Ctx()

    assert (await run_tough(Rt()))["reason"] == "no_tough_case"
