"""Milestone 2: Math verifier, Fairness / Anti-Gyan / SEBI critic, coaching synthesizer."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend import adk_specialists as sp
from backend.adk_coaching import CoachingSynthesis, synthesize
from backend.pii_vault import SessionVault

BODY = {"client_id": "C001", "sip_amount_inr": 2500, "goal": "Education"}
OK_RECAP = "₹2,500 SIP, 5 tarikh. Mutual fund nivesh bazaar de jokham de adheen han."


@pytest.fixture
def draft(client: TestClient) -> dict[str, Any]:
    return client.post("/api/post-meeting", json=BODY).json()


def _client(client: TestClient) -> dict[str, Any]:
    return next(c for c in client.app.state.store._seed_clients if c["client_id"] == "C001")


def test_post_meeting_carries_verified_audit(draft: dict[str, Any]) -> None:
    audit = draft["specialist_audit"]
    assert audit["math_verified"] and audit["fairness_passed"] and audit["concise_ok"]
    assert audit["status"] == "verified" and audit["engine"] == "deterministic"
    assert 1 <= audit["revisions_made"] <= sp.MAX_REVISIONS  # Direct/Regular note was added
    assert all(sp.DIRECT_NOTE.search(t) for t in draft["whatsapp_recap"].values())
    assert "Direct plans" in draft["summary_en"]


def test_math_verifier_recomputes_and_flags(client: TestClient, draft: dict[str, Any]) -> None:
    record = _client(client)
    verdict = sp.verify_math(draft, record)
    assert verdict.status == "verified" and verdict.checks["benchmark_goals_recomputed"]
    assert verdict.checks["binding_risk_recomputed"]
    bad = copy.deepcopy(draft)
    bad["summary_en"] = bad["summary_en"].replace("₹2,500", "₹25,000")
    bad["closure_plan"]["starter_sip_inr"] = 9999
    bad["wealth"]["portfolio_benchmark"]["goals"][0]["additional_monthly_sip_inr"] += 1
    wrong = sp.verify_math(bad, record)
    assert wrong.status == "mismatch"
    assert {"sip_in_summary", "closure_plan_matches_sip", "benchmark_goals_recomputed"} <= set(
        wrong.detail
    )
    assert sp.verify_math({"fields": {}}, record).status == "needs_human_review"


def test_critic_adds_notes_and_drops_slips() -> None:
    slip = "Isme guaranteed 12% return hai, double money pakka. Main ek RIA hoon."
    texts = {"pa_romanized": f"{OK_RECAP} {slip}", "summary": "Disclosure: market risks."}
    assert {"pa_romanized:guaranteed_return", "pa_romanized:missing_direct_regular_note"} <= set(
        sp.critique(texts)
    )
    verdict = sp.run_critic(texts, SessionVault())
    assert verdict.fairness_passed and verdict.findings == []
    assert verdict.revisions_made >= 1 and verdict.outbound_pii_ok
    fixed = verdict.texts["pa_romanized"]
    assert "guaranteed" not in fixed and "RIA" not in fixed and "Direct plan" in fixed


def test_critic_trims_gyan_and_caps_revisions() -> None:
    gyan = " ".join(["Basically compounding is the eighth wonder of the world."] * 14)
    texts = {"hi_romanized": f"{OK_RECAP} {gyan} Direct plan sasta hai."}
    assert "hi_romanized:too_long" in sp.critique(texts)
    verdict = sp.run_critic(texts, SessionVault())
    assert verdict.concise_ok and "Basically" not in verdict.texts["hi_romanized"]
    stuck = {"pa_native": "Bas itna hi, aur kuch nahi."}
    capped = sp.run_critic(stuck, SessionVault())
    assert capped.revisions_made == sp.MAX_REVISIONS and not capped.fairness_passed
    assert "pa_native:missing_risk_note" in capped.findings


def test_critic_payload_is_firewalled(client: TestClient) -> None:
    vault = SessionVault()
    vault.register_client(_client(client))
    name = _client(client)["name"].split()[0]
    assert sp._outbound_ok({"x": f"{name} ji, market risk."}, vault)  # scrubbed, not leaked
    assert (
        vault.outbound["pii_values_blocked"] >= 1
        and vault.outbound["outbound_pii_leaks_detected"] == 0
    )


@pytest.mark.asyncio
async def test_review_is_cached_and_never_raises(client: TestClient, draft: dict[str, Any]) -> None:
    record = _client(client)
    again = await sp.review_draft(draft, record)
    assert again == draft["specialist_audit"]
    broken = {"draft_id": "Dbroken", "summary_en": "", "whatsapp_recap": {}, "fields": {}}
    audit = await sp.review_draft(broken, record)
    assert audit["status"] == "needs_human_review" and not audit["math_verified"]


def test_coaching_synthesis_is_anonymized(client: TestClient) -> None:
    store = client.app.state.store
    meetings, clients = store._seed_meetings, store._seed_clients
    out = synthesize(meetings, clients, SessionVault())
    CoachingSynthesis(**out)
    blob = json.dumps(out, ensure_ascii=False)
    for c in clients:
        assert c["client_id"] not in blob and c["name"] not in blob
        assert str(c.get("pan")) not in blob
    assert out["meetings_analysed"] == len(meetings) and out["top_objections"]
    assert 0 <= out["closure_rate_pct"] <= 100 and out["nominee_gaps"] >= 1
    assert out["coaching_tips"] and synthesize([], [], SessionVault())["critic_pass_rate_pct"] in (
        None,
        *[out["critic_pass_rate_pct"]],
    )


def test_insights_and_approve_carry_specialists(client: TestClient, draft: dict[str, Any]) -> None:
    res = client.post("/api/branch-insights", json={"question": "top objections"}).json()
    assert res["coaching"]["meetings_analysed"] == res["meetings_analysed"]
    assert res["coaching"]["critic_pass_rate_pct"] is not None
    ack = client.post("/api/post-meeting/approve", json={"draft_id": draft["draft_id"]}).json()
    assert ack["status"]
    rec = next(m for m in client.app.state.store._meetings if m.get("specialist_audit"))
    assert rec["specialist_audit"]["fairness_passed"]


def test_registry_is_bounded_and_wealth_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sp, "MAX_ITEMS", 2)
    store: Any = sp.OrderedDict()
    for key in "abc":
        sp._remember(store, key, {})
    assert list(store) == ["b", "c"] and sp._wealth_checks({}, {}) == {}
