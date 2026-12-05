"""Bounded Vertex AI region comparison for `smoke_test_live.py --compare-regions`.

For each region (at most 3): open one Live session with the app's exact config, send one
short text turn, time the connect and the first audio/transcript byte, close. One turn per
region keeps the cost to a few thousand tokens. It never edits `.env`; it only prints a
markdown table and the faster region so the presenter can decide.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import time
from typing import Any

MAX_REGIONS = 3
PER_REGION_TIMEOUT_S = 20.0


def parse_regions(raw: str) -> list[str]:
    regions = [r.strip() for r in raw.split(",") if r.strip()]
    if not regions or len(regions) > MAX_REGIONS:
        raise ValueError(f"give 1-{MAX_REGIONS} comma-separated regions")
    if any(not r.replace("-", "").isalnum() for r in regions):
        raise ValueError("region names may only hold letters, digits and hyphens")
    return list(dict.fromkeys(regions))


async def probe_region(settings: Any, region: str, timeout_s: float) -> dict[str, Any]:
    from backend.live_config import make_client, open_live_session
    from scripts.smoke_test_live import LiveProbe  # same probe as the single-region check

    regional = dataclasses.replace(settings, gcp_location=region)
    row: dict[str, Any] = {"region": region, "connect_ms": None, "first_audio_ms": None}
    row.update(fallback_used=False, status="ok")
    started = time.perf_counter()
    try:
        cm, session, fallback = await asyncio.wait_for(
            open_live_session(make_client(regional), regional, "pa"), timeout=timeout_s
        )
    except Exception as exc:  # report and move on to the next region
        return {**row, "status": f"connect failed: {type(exc).__name__}"}
    row.update(connect_ms=round((time.perf_counter() - started) * 1000), fallback_used=fallback)
    probe = LiveProbe(session)
    try:
        await probe.send_turn(use_audio=False)
        await asyncio.wait_for(probe.read(), timeout=timeout_s)
    except TimeoutError:
        row["status"] = "timeout"
    except Exception as exc:
        row["status"] = f"turn failed: {type(exc).__name__}"
    finally:
        with contextlib.suppress(Exception):
            await cm.__aexit__(None, None, None)
    row["first_audio_ms"] = probe.first_output_ms
    return row


def markdown_table(rows: list[dict[str, Any]]) -> str:
    lines = [
        "| region | connect_ms | first_audio_ms | fallback_used | status |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        cells = [r["region"], r["connect_ms"], r["first_audio_ms"], r["fallback_used"], r["status"]]
        lines.append("| " + " | ".join("—" if c is None else str(c) for c in cells) + " |")
    return "\n".join(lines)


def recommend(rows: list[dict[str, Any]]) -> str:
    usable = [r for r in rows if r["status"] == "ok" and r["first_audio_ms"] is not None]
    if not usable:
        return "No region completed a turn; keep the current GCP_LOCATION."
    best = min(usable, key=lambda r: (r["first_audio_ms"], r["connect_ms"] or 0))
    return (
        f"Faster region: {best['region']} (first audio {best['first_audio_ms']} ms). "
        f"To use it, set GCP_LOCATION={best['region']} yourself; .env was not changed."
    )


async def compare_regions(settings: Any, raw: str, timeout_s: float) -> tuple[str, int]:
    if not settings.use_vertexai:
        return "Region comparison needs the Vertex AI endpoint (USE_VERTEXAI=true).", 2
    regions = parse_regions(raw)
    timeout_s = min(timeout_s, PER_REGION_TIMEOUT_S)
    rows = [await probe_region(settings, region, timeout_s) for region in regions]
    ok = any(r["status"] == "ok" for r in rows)
    return f"{markdown_table(rows)}\n\n{recommend(rows)}", 0 if ok else 1
