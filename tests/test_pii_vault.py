"""Zero-PII firewall: sanitising, rehydration, outbound assertion and wiring."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from backend import pii_vault as pv
from backend.observability import METRICS
from backend.tool_context import SessionContext
from backend.tools import run_tool

CLIENT: dict[str, Any] = {
    "client_id": "C099",
    "name": "Gurpreet Singh",
    "display_name": "Gurpreet S.",
    "city": "Ludhiana",
    "address": "12 Model Town, Ludhiana",
    "dob": "1983-06-10",
    "phone": "9876543210",
    "email": "g.singh@example.com",
    "pan": "ABCPS1234K",
    "family": [{"name": "Simran", "relation": "daughter"}],
    "existing_holdings": [{"instrument": "mf_equity", "folio": "FOL7788123"}],
}


def _vault() -> pv.SessionVault:
    vault = pv.SessionVault()
    vault.register_client(CLIENT)
    return vault


def test_age_band_and_geo_tier() -> None:
    assert pv.age_band(42) == "40-44"
    assert pv.age_band("1983-06-10", today=date(2026, 12, 5)) == "40-44"
    assert pv.age_band("not a date") == "AGE_UNKNOWN"
    assert pv.geo_tier("Ludhiana") == "B30_NORTH_INDIA"
    assert pv.geo_tier("Mumbai") == "T30_INDIA"
    assert pv.geo_tier("Kochi") == "B30_INDIA"


def test_sanitize_record_and_text() -> None:
    vault = _vault()
    out = pv.sanitize_for_external_api(
        {"client": CLIENT, "note": "Gurpreet ji: Simran di padhai, PAN ABCPS1234K"}, vault
    )
    client = out["client"]
    assert client["name"] == client["display_name"] == "CLIENT_REF"
    assert client["age_band"] == pv.age_band("1983-06-10") and "dob" not in client
    assert client["geo_tier"] == "B30_NORTH_INDIA"
    assert client["family"][0]["name"] == "DEPENDENT_1"
    assert client["existing_holdings"][0]["folio"] == "[REDACTED_FOLIO]"
    assert out["note"] == "CLIENT_REF ji: DEPENDENT_1 di padhai, PAN [REDACTED_PAN]"


def test_scrub_transcript_spoken_identifiers() -> None:
    text = pv.scrub_transcript_pii(
        "mera number 98765 43210, aadhaar 1234 5678 9012, a/c no 001234567890, x@y.in"
    )
    for kind in ("PHONE", "AADHAAR", "ACCOUNT", "EMAIL"):
        assert f"[REDACTED_{kind}]" in text
    assert "98765" not in text


def test_rehydrate_restores_names_locally() -> None:
    vault = _vault()
    clean = pv.sanitize_for_external_api("Sat Sri Akal Gurpreet ji, Simran layi SIP", vault)
    assert "Gurpreet" not in clean
    assert pv.rehydrate_for_local_ui(clean, vault) == "Sat Sri Akal Gurpreet ji, Simran layi SIP"


def test_assert_zero_pii_outbound_counts_and_refuses() -> None:
    vault = _vault()
    before = METRICS.counter_value("pii_blocked", boundary="unit", kind="vault")
    clean = pv.assert_zero_pii_outbound(
        {"q": "Gurpreet Singh FD 5 saal"}, ["Model Town"], "unit", vault
    )
    assert clean == {"q": "CLIENT_REF FD 5 saal"}
    assert METRICS.counter_value("pii_blocked", boundary="unit", kind="vault") > before
    assert pv.AUDIT[-1]["boundary"] == "unit"
    assert pv.assert_zero_pii_outbound({"amount": 9876543210}, [], "unit") == {"amount": 9876543210}


def test_leak_refused_when_scrub_cannot_remove(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pv, "sanitize_for_external_api", lambda payload, vault=None: payload)
    monkeypatch.setattr(pv, "_replace_all", lambda payload, raw: payload)
    with pytest.raises(pv.PiiLeakError):
        pv.assert_zero_pii_outbound("call 9876543210", [], "unit")


async def test_crm_tool_returns_pii_free_payload(ctx: SessionContext) -> None:
    result = await run_tool(ctx, "crm_get_client", {"client_id_or_name": "C001"})
    blob = str(result)
    assert result["status"] == "ok"
    assert result["name"] == "CLIENT_REF" and "age_band" in result and "geo_tier" in result
    assert "Gurpreet" not in blob and "Ludhiana" not in blob
    assert ctx.action_log[-1]["summary"].startswith("Gurpreet")  # local UI keeps the name


async def test_search_query_is_scrubbed(ctx: SessionContext) -> None:
    ctx.vault.register_client(CLIENT)
    await ctx.knowledge.search("Gurpreet PAN ABCPS1234K FD", vault=ctx.vault)
    assert pv.AUDIT[-1]["boundary"] == "vertex_search"
    assert "Gurpreet" not in pv.AUDIT[-1]["payload"]
