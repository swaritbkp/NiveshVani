"""Walk-in intake (zero PII, memory only), the NV commitment receipt and the 3-script take-home."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re

import pytest
from fastapi.testclient import TestClient

from backend import walkin_intake
from backend.config import ROOT_DIR
from backend.fairness_views import (
    RECEIPT_FIELDS,
    compute_commitment_receipt_id,
    whatsapp_variants,
)
from backend.pii_vault import SessionVault, sanitize_for_external_api
from backend.walkin_intake import SAMPLE_SME, WalkInRequest, build_walkin_record

NV = re.compile(r"NV-[0-9A-F]{8}")
CLIENTS_JSON = ROOT_DIR / "data" / "clients.json"


def _digest() -> str:
    return hashlib.sha256(CLIENTS_JSON.read_bytes()).hexdigest()


def test_walkin_registers_prewarms_and_resets(client: TestClient) -> None:
    before = _digest()
    sample = client.get("/api/clients/walkin/sample").json()
    res = client.post("/api/clients/walkin", json=sample)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["client_id"] == "C901" and body["stored"] == "server_memory_only"
    assert len(body["walk_in_brief"]) == 3 and body["readiness_ribbon"]["nominee_status"]
    assert body["benchmark_summary"]["additional_monthly_sip_inr"] > 0
    assert "C901" in [c["client_id"] for c in client.get("/api/clients").json()]
    warm = client.post("/api/session/prewarm", json={"client_id": "C901"}).json()
    assert warm["cached"] is True
    assert client.post("/api/demo/reset").status_code == 200
    assert "C901" not in [c["client_id"] for c in client.get("/api/clients").json()]
    assert _digest() == before  # the seed file is never written


@pytest.mark.parametrize("field", ["pan", "phone", "email", "aadhaar", "address"])
def test_walkin_rejects_identity_fields(client: TestClient, field: str) -> None:
    res = client.post("/api/clients/walkin", json={**SAMPLE_SME, field: "x"})
    assert res.status_code == 422


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("display_alias", "Ravi 9876543210"),
        ("display_alias", "a@b.co"),
        ("goal_label", "Call 9876543210"),
        ("goal_label", "PAN ABCPS1234K"),
        ("tax_slab_pct", 25),
        ("age_band", "18-24"),
    ],
)
def test_walkin_rejects_identifiers_in_text(client: TestClient, key: str, value: object) -> None:
    assert client.post("/api/clients/walkin", json={**SAMPLE_SME, key: value}).status_code == 422


def test_walkin_alias_is_tokenised_and_list_caps(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = build_walkin_record(WalkInRequest(**SAMPLE_SME), "C901")
    vault = SessionVault()
    vault.register_client(record)
    out = json.dumps(sanitize_for_external_api({"note": "Plan for Prospect K today"}, vault))
    assert "CLIENT_REF" in out and "Prospect" not in out
    assert record["geo_tier"] == "B30_NORTH_INDIA" and record["synthetic"] is True
    monkeypatch.setattr(walkin_intake, "WALKIN_MAX", 1)
    assert client.post("/api/clients/walkin", json=SAMPLE_SME).status_code == 200
    assert client.post("/api/clients/walkin", json=SAMPLE_SME).status_code == 409


def test_walkin_drafts_and_approves_like_a_seeded_client(client: TestClient) -> None:
    sample = client.get("/api/clients/walkin/sample").json()
    cid = client.post("/api/clients/walkin", json=sample).json()["client_id"]
    draft = client.post("/api/post-meeting", json={"client_id": cid, "sip_amount_inr": 3000})
    assert draft.status_code == 200, draft.text
    assert "Risk profile: Moderate" in json.dumps(draft.json())
    ack = client.post("/api/post-meeting/approve", json={"draft_id": draft.json()["draft_id"]})
    assert ack.status_code == 200 and NV.fullmatch(ack.json()["commitment_receipt_id"])
    assert walkin_intake.risk_label(2) == "Conservative" and walkin_intake.risk_label(9) == "High"


def _approved(client: TestClient) -> tuple[dict, dict]:
    body = {"client_id": "C001", "sip_amount_inr": 5000, "goal": "Daughter's education"}
    draft = client.post("/api/post-meeting", json={**body, "goal_amount_inr": 800_000, "years": 5})
    assert draft.status_code == 200, draft.text
    ack = client.post("/api/post-meeting/approve", json={"draft_id": draft.json()["draft_id"]})
    assert ack.status_code == 200, ack.text
    return draft.json(), ack.json()


def test_receipt_matches_take_home_and_audit_packet(client: TestClient) -> None:
    _, ack = _approved(client)
    code, rid = ack["commitment_receipt_id"], ack["record_id"]
    assert NV.fullmatch(code)
    pages = [
        client.get(f"/api/meetings/{rid}/client-summary?lang={lang}")
        for lang in ("en_roman", "pa", "hi")
    ]
    pages.append(client.get(f"/api/meetings/{rid}/audit-packet"))
    for page in pages:
        assert page.status_code == 200 and NV.findall(page.text) == [code]
        assert page.headers["cache-control"] == "no-store"
        assert "default-src 'none'" in page.headers["content-security-policy"]
    assert "lang='pa'" in pages[1].text and "ਵਚਨ ਰਸੀਦ" in pages[1].text
    assert "lang='hi'" in pages[2].text and "प्रतिबद्धता रसीद" in pages[2].text
    assert "Gurpreet" not in pages[3].text and "<script" not in "".join(p.text for p in pages)
    assert client.get(f"/api/meetings/{rid}/client-summary?lang=fr").status_code == 422
    meetings = asyncio.run(client.app.state.store.list_meetings())
    record = next(m for m in meetings if m["meeting_id"] == rid)
    terms = record["commitment_terms"]
    assert set(terms) == set(RECEIPT_FIELDS) and compute_commitment_receipt_id(terms) == code
    assert terms["inflation_adjusted_target_inr"] == 1_175_462 and terms["goal_years"] == 5
    tampered = {**terms, "agreed_monthly_sip_inr": 4000}
    assert compute_commitment_receipt_id(tampered) != code
    again = client.post("/api/post-meeting/approve", json={"draft_id": record["draft_id"]}).json()
    assert again["idempotent_replay"] is True and again["commitment_receipt_id"] == code


def test_whatsapp_variants_are_critic_checked(client: TestClient) -> None:
    draft, _ = _approved(client)
    variants = draft["whatsapp_variants"]
    assert set(variants) == {"en_roman", "pa_native", "hi_native"}
    assert "Sat Sri Akal" in variants["en_roman"] and "ਸਤ ਸ੍ਰੀ ਅਕਾਲ" in variants["pa_native"]
    assert "नमस्ते" in variants["hi_native"]
    assert all("₹5,000" in v for v in variants.values())
    assert draft["specialist_audit"]["fairness_passed"] is True
    assert whatsapp_variants({"recap_language": "hi"})["en_roman"] == ""


def test_older_records_render_without_a_receipt() -> None:
    from backend.audit_packet import render_audit_packet
    from backend.client_summary import render_client_summary

    record = {"meeting_id": "L1", "goal": "Education", "sip_amount_inr": 2000}
    assert "Not issued" in render_audit_packet(record)
    assert not NV.search(render_client_summary(record, "pa"))
