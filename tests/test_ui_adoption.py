"""Adoption-run UI contract (the same checks ui_smoke runs) against the in-process app."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ui_adoption_checks import _overlay, adoption_contract


def test_adoption_ui_contract(client: TestClient) -> None:
    html = client.get("/").text
    checks = adoption_contract(html, client)
    assert len(checks) == 8 and all(checks.values()), checks


def test_judge_tour_sits_outside_the_client_view() -> None:
    html = (Path(__file__).resolve().parents[1] / "frontend" / "index.html").read_text()
    overlay = _overlay(html)
    assert overlay and "cv-script" in overlay and "cv-proof" in overlay
    assert "judge-tour-strip" not in overlay and "walkin" not in overlay
