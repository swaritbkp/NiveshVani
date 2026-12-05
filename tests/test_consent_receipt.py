"""Live DPDP consent travels into the draft, the approved record, the NV receipt terms, the
take-home and the audit packet; replays keep it; a bare draft never fakes it. Also the single
C001 number path: target, net gap, Beat [1] whisper, cost of waiting and closure starter."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from backend.fairness_views import consent_of
from tests.test_ws import of, run

GOAL = {"type": "text_cue", "text": "Beti di padhai layi 5 saal baad 8 lakh chahide ne."}
NV = re.compile(r"NV-[0-9A-F]{8}")


def _live_approve(client: TestClient, consent: str) -> tuple[dict, dict, list[dict]]:
    query = f"client_id=C001&lang=pa&consent={consent}"
    ev = run(client, [GOAL], query)
    sid = of(ev, "session")[0]["session_id"]
    body = {"client_id": "C001", "session_id": sid, "sip_amount_inr": 5000}
    draft = client.post("/api/post-meeting", json=body).json()
    ack = client.post("/api/post-meeting/approve", json={"draft_id": draft["draft_id"]}).json()
    return draft, ack, ev


def test_granted_consent_reaches_receipt_take_home_and_packet(client: TestClient) -> None:
    draft, ack, _ = _live_approve(client, "granted")
    assert draft["consent_status"] == "granted" and draft["consent_recorded_at_utc"]
    rid, code = ack["record_id"], ack["commitment_receipt_id"]
    pages = {
        lang: client.get(f"/api/meetings/{rid}/client-summary?lang={lang}").text
        for lang in ("en_roman", "pa", "hi")
    }
    packet = client.get(f"/api/meetings/{rid}/audit-packet").text
    assert "Given · " in pages["en_roman"] and "ਦਿੱਤੀ · " in pages["pa"]
    assert "दी गई · " in pages["hi"] and draft["consent_recorded_at_utc"] in pages["en_roman"]
    assert "Consent status</th><td>granted" in packet and "not_recorded" not in packet
    assert all(NV.findall(p) == [code] for p in [*pages.values(), packet])
    replay = client.post("/api/post-meeting/approve", json={"draft_id": draft["draft_id"]})
    again = replay.json()
    assert again["commitment_receipt_id"] == code and again["idempotent_replay"] is True


def test_declined_consent_is_quick_tap_and_bare_draft_is_not_recorded(
    client: TestClient,
) -> None:
    draft, ack, _ = _live_approve(client, "declined")
    assert draft["consent_status"] == "declined_quick_tap"
    packet = client.get(f"/api/meetings/{ack['record_id']}/audit-packet").text
    assert "Declined (Silent Quick-Tap)" in packet
    bare = client.post("/api/post-meeting", json={"client_id": "C001"}).json()
    assert (bare["consent_status"], bare["consent_recorded_at_utc"]) == ("not_recorded", "")
    assert consent_of({}) == ("not_recorded", "")
    assert consent_of({"consent_granted": None, "consent_at": "x"}) == ("not_recorded", "")


def test_c001_one_number_path(client: TestClient) -> None:
    ev = run(client, [GOAL, {"type": "text_cue", "text": "FD hi theek hai ji."}])
    whisper = " ".join(w["text"] for w in of(ev, "whisper"))
    assert "₹8,610" in whisper and "9,900" not in whisper
    sip = [a for a in of(ev, "action") if a.get("tool") == "calc_goal_sip"][-1]
    assert sip["summary"] == "+₹8,610/month net gap for 5y (46.2% funded)"
    goal = next(c for c in of(ev, "canvas_card") if c["card_type"] == "goal_math")
    seed, view = goal["what_if_seed"], goal["client_safe_view"]
    assert seed["expected_cagr_pct"] == 8.0 and seed["existing_earmarked_inr"] == 369_821
    assert view["cost_of_waiting"]["sip_start_now_inr"] == 8610
    trace = view["evaluation_trace"]
    assert trace["result"] == "₹11,75,462 needed in 5 years"
    assert any(i.startswith("Starting from zero savings") for i in trace["inputs"])
    proof = client.post("/api/wealth/client-proof", json={**seed, "monthly_sip_inr": 5000})
    wait = proof.json()["cost_of_waiting"]
    assert (wait["sip_start_now_inr"], wait["inflation_adjusted_target_inr"]) == (8610, 1_175_462)
    fresh = client.post("/api/wealth/client-proof", json={**seed, "existing_earmarked_inr": 0})
    assert fresh.json()["cost_of_waiting"]["sip_start_now_inr"] > 8610
