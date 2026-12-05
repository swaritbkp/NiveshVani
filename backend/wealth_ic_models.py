"""Typed results of the veteran-IC rules (see `wealth_ic_rules`)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ICFinding(BaseModel):
    """One veteran-IC judgement, ready for a whisper, a card or the audit packet."""

    rule: str
    severity: Literal["info", "caution", "flag"]
    headline: str
    detail: str
    doc_id: str


class SWPCheck(BaseModel):
    corpus_inr: int
    monthly_income_inr: int
    annual_withdrawal_rate_pct: float
    sustainable: bool
    buckets_inr: dict[str, int] = Field(default_factory=dict)
    finding: ICFinding | None = None


class ThematicCheck(BaseModel):
    amount_inr: int
    share_of_equity_pct: float
    over_cap: bool
    core_goal: bool
    nav_myth: str = ""
    findings: list[ICFinding] = Field(default_factory=list)
