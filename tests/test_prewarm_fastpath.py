"""Pre-warm cache, interim fast path, latency telemetry, waterfall and the region probe."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.canvas_session import emit_card
from backend.observability import METRICS, turn_id_var
from backend.prewarm_fastpath import (
    PREWARM,
    Prewarm,
    PrewarmCache,
    build_fast_card,
    match_fastpath,
    on_interim,
    prewarm_client,
)
from backend.tool_context import SessionContext
from scripts.region_probe import markdown_table, parse_regions, recommend
from tests.test_ws import of, run


def _entry(cid: str, created: float | None = None) -> Prewarm:
    return Prewarm(cid, created or time.monotonic(), ["a", "b", "c"], {}, None, "moderate")


def test_lru_and_ttl() -> None:
    cache = PrewarmCache(max_entries=2, ttl_s=60)
    cache.put(_entry("C001"))
    cache.put(_entry("C002"))
    assert cache.get("C001") is not None  # C001 now most recent
    cache.put(_entry("C003"))
    assert cache.get("C002") is None and len(cache) == 2
    cache.put(_entry("C004", created=time.monotonic() - 120))
    assert cache.get("C004") is None  # expired
    assert cache.flush() == 1 and len(cache) == 0  # C003 left; C001 evicted by C004


def test_prewarm_endpoint(client: TestClient) -> None:
    first = client.post("/api/session/prewarm", json={"client_id": "C001"})
    assert first.status_code == 200
    body = first.json()
    assert len(body["walk_in_brief"]) == 3 and not body["cached"] and body["ttl_s"] == 300
    assert body["walk_in_brief"][0].startswith("Business owner:")
    assert "prewarm_ms" in body
    again = client.post("/api/session/prewarm", json={"client_id": "C001"}).json()
    assert again["cached"] and again["walk_in_brief"] == body["walk_in_brief"]
    assert client.post("/api/session/prewarm", json={"client_id": "C999"}).status_code == 404
    assert client.post("/api/session/prewarm", json={"client_id": "x"}).status_code == 422
    assert client.post("/api/demo/reset").status_code == 200
    assert PREWARM.get("C001") is None


def test_brief_names_nobody(client: TestClient) -> None:
    import json

    from backend.crm_store import LocalJsonStore

    names = {c["name"].split()[0] for c in LocalJsonStore()._seed_clients}
    for cid in ("C001", "C003", "C006", "C007"):
        blob = json.dumps(client.post("/api/session/prewarm", json={"client_id": cid}).json())
        assert not any(n in blob for n in names)


def test_prewarm_hit_in_session(client: TestClient) -> None:
    cold = run(client, [])
    assert of(cold, "session")[0]["prewarm_hit"] is False
    client.post("/api/session/prewarm", json={"client_id": "C001"})
    warm = run(client, [])
    assert of(warm, "session")[0]["prewarm_hit"] is True
    acts = [a for a in of(warm, "action") if a["tool"] == "prewarm"]
    assert acts and "prewarm_hit=true" in acts[0]["summary"]
    assert of(warm, "readiness_ribbon")


def test_fastpath_cues() -> None:
    assert match_fastpath("FD hi theek hai ji") == "fd"
    assert match_fastpath("Market gir gaya kal") == "market_fall"
    assert match_fastpath("LIC band karni hai") == "lic"
    assert match_fastpath("NFO aa reya") == "nfo"
    assert match_fastpath("10 rupaye wala NAV") == "nfo"
    assert match_fastpath("monthly income chahidi") == "swp"
    assert match_fastpath("loss vich hai, barabar aaye") == "disposition"
    assert match_fastpath("SIF bare dasso") == "sif"
    assert match_fastpath("fund switch kar diye") == "switch"
    assert match_fastpath("Beti di padhai") == "goal"
    assert match_fastpath("Sat Sri Akal ji") is None
    start = time.perf_counter()
    for _ in range(200):
        match_fastpath("kuch vi nahi, bas gall baat chal rahi hai ji")
    assert (time.perf_counter() - start) / 200 < 0.02


async def test_on_interim_emits_and_upgrades(ctx: SessionContext) -> None:
    events: list[dict] = []

    async def emit(e: dict) -> None:
        events.append(e)

    ctx.emit = emit  # type: ignore[method-assign]
    before = METRICS.counter_value("fastpath_hits_total", card="market_fall")
    token = turn_id_var.set("1")
    try:
        assert await on_interim(ctx, "Market gir gaya", 1) == "empathy_market_fall"
        assert await on_interim(ctx, "Market gir gaya", 1) is None  # on screen / cooldown
        assert await on_interim(ctx, "Market gir gaya", 0) is None  # stale generation
        assert await on_interim(ctx, "kuch nahi", 1) is None
        assert await on_interim(ctx, "Beti di padhai", 1) is None  # no goal context yet
    finally:
        turn_id_var.reset(token)
    cards = [e for e in events if e["type"] == "canvas_card"]
    assert len(cards) == 1 and cards[0]["source"] == "fastpath"
    assert METRICS.counter_value("fastpath_hits_total", card="market_fall") == before + 1
    action = next(e for e in events if e["type"] == "action")
    assert action["tool"] == "fastpath" and action["source"] == "interim"
    tool_card = build_fast_card("market_fall", ctx, "Market gir gaya")
    assert tool_card is not None
    await emit_card(ctx, tool_card)  # tool source → same card_id re-emitted in place
    upgraded = [e for e in events if e["type"] == "canvas_card"]
    assert len(upgraded) == 2 and upgraded[-1]["source"] == "tool"
    assert upgraded[-1]["card_id"] == cards[0]["card_id"]


async def test_fast_cards_all_build(ctx: SessionContext) -> None:
    await prewarm_client("C001", ctx.store, ctx.knowledge)
    entry = PREWARM.get("C001")
    assert entry is not None
    ctx.canvas.goal = entry.goal
    for key in ("nfo", "swp", "disposition", "sif", "pms", "aif", "switch", "lic", "fd", "goal"):
        card = build_fast_card(key, ctx, "beti di padhai 8 lakh 6 saal")
        assert card is not None, key
    assert await prewarm_client("C999", ctx.store, ctx.knowledge) is None


def test_ws_fastpath_before_tool(client: TestClient) -> None:
    client.post("/api/session/prewarm", json={"client_id": "C001"})
    ev = run(client, [{"type": "text_cue", "text": "Market gir gaya ji, ki karaan?"}])
    market = [c for c in of(ev, "canvas_card") if c["card_id"] == "empathy_market_fall"]
    assert market and market[0]["source"] == "fastpath"
    fast = [a for a in of(ev, "action") if a["tool"] == "fastpath"]
    assert fast and fast[0]["latency_ms"] < 20


def test_latency_telemetry_and_waterfall(client: TestClient) -> None:
    sample = {"event": "latency_sample", "metric": "net_rtt_ms", "value_ms": 42.5}
    assert client.post("/api/ui/telemetry", json=sample).status_code == 204
    flush = {"event": "latency_sample", "metric": "barge_in_flush_ms", "value_ms": 5.2}
    assert client.post("/api/ui/telemetry", json=flush).status_code == 204
    bad = {"event": "latency_sample", "metric": "net_rtt_ms", "value_ms": -1}
    assert client.post("/api/ui/telemetry", json=bad).status_code == 422
    wrong = {"event": "latency_sample", "metric": "name", "value_ms": 1}
    assert client.post("/api/ui/telemetry", json=wrong).status_code == 422
    data = client.get("/metrics?format=json").json()
    stages = set(data["latency_waterfall"])
    assert {"Net RTT", "Model TTFA", "Tool", "FastPath", "Barge-in Flush"} <= stages
    assert "nivesh_latency_waterfall_ms" in client.get("/metrics").text


def test_region_probe_helpers() -> None:
    assert parse_regions("asia-south1, us-central1,asia-south1") == ["asia-south1", "us-central1"]
    for bad in ("", "a,b,c,d", "bad region!"):
        with pytest.raises(ValueError):
            parse_regions(bad)
    rows = [
        {"region": "asia-south1", "connect_ms": 400, "first_audio_ms": 800},
        {"region": "us-central1", "connect_ms": 300, "first_audio_ms": 1200},
        {"region": "europe-west4", "connect_ms": None, "first_audio_ms": None},
    ]
    for r, status in zip(rows, ("ok", "ok", "connect failed: X"), strict=True):
        r.update(fallback_used=False, status=status)
    table = markdown_table(rows)
    assert (
        table.splitlines()[0] == "| region | connect_ms | first_audio_ms | fallback_used | status |"
    )
    assert "| europe-west4 | — | — | False | connect failed: X |" in table
    assert "asia-south1" in recommend(rows) and ".env was not changed" in recommend(rows)
    assert recommend(rows[2:]).startswith("No region")


async def test_region_compare_needs_vertex(monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts.region_probe import compare_regions
    from tests.conftest import make_settings

    settings = make_settings(monkeypatch, USE_VERTEXAI="false")
    text, code = await compare_regions(settings, "asia-south1", 5)
    assert code == 2 and "Vertex" in text


BEAT1_GURMUKHI = (
    "ਸਤਿ ਸ਼੍ਰੀ ਅਕਾਲ ਜੀ, ਮੇਰੀ ਧੀ ਦੀ ਪੜ੍ਹਾਈ ਲਈ ਪੰਜ ਸਾਲ ਬਾਅਦ ਅੱਠ ਲੱਖ ਚਾਹੀਦੇ ਨੇ "
    "ਪਰ ਐਫਡੀ ਤੋਂ ਇਲਾਵਾ ਕੁਝ ਪਤਾ ਨਹੀਂ।"
)  # verbatim Vertex Live input transcription of frontend/sim/beat1_goal_punjabi.wav


def test_fastpath_cues_native_scripts() -> None:
    assert match_fastpath(BEAT1_GURMUKHI) == "goal"
    assert match_fastpath("ਨਹੀਂ ਜੀ, ਐਫਡੀ ਹੀ ਠੀਕ ਹੈ।") == "fd"
    assert match_fastpath("ਐੱਫ.ਡੀ. ਹੀ ਠੀਕ ਏ") == "fd"
    assert match_fastpath("एफडी ही ठीक है") == "fd"
    assert match_fastpath("मेरी बेटी की पढ़ाई के लिए आठ लाख") == "goal"
    assert match_fastpath("ਸਤਿ ਸ਼੍ਰੀ ਅਕਾਲ ਜੀ") is None
    assert match_fastpath("ਪੜ੍ਹਾਈ ਵਧੀਆ ਚੱਲ ਰਹੀ ਹੈ") is None  # schooling chat, no goal amount


async def test_gurmukhi_beat1_paints_goal_card(ctx: SessionContext) -> None:
    events: list[dict] = []

    async def emit(e: dict) -> None:
        events.append(e)

    ctx.emit = emit  # type: ignore[method-assign]
    await prewarm_client("C001", ctx.store, ctx.knowledge)
    entry = PREWARM.get("C001")
    assert entry is not None
    ctx.canvas.goal = entry.goal
    token = turn_id_var.set("1")
    try:
        assert await on_interim(ctx, BEAT1_GURMUKHI, 1) == "goal_math_default"
    finally:
        turn_id_var.reset(token)
    card = next(e for e in events if e["type"] == "canvas_card")
    metrics = {m["value_text"] for m in card["distributor_view"]["metrics"]}
    assert "₹8,610/mo" in metrics  # prewarmed 8L / 5 yr goal, spelled-out numbers ignored
