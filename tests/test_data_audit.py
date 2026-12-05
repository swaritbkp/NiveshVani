"""Milestone 4: the synthetic-data audit (eval s34) also guards every pytest run."""

from __future__ import annotations

from scripts.eval_data_audit import s34_data_audit


def test_synthetic_data_audit_passes() -> None:
    ok, detail = s34_data_audit(None)
    assert ok, detail
    assert "inconsistent []" in detail and "unreachable []" in detail
