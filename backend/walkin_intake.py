"""15-second walk-in intake: a zero-PII prospect record kept only in server memory.

The form takes a first-name alias (or a label) plus non-identifying financial parameters. PAN,
Aadhaar, phone, email and address are not fields at all (`extra="forbid"` turns them into a 422),
and free text is refused if it looks like an identifier. The record lives in an in-memory overlay
on top of the CRM store, is never written to `data/clients.json` or Firestore, and is flushed by
`POST /api/demo/reset`. The alias is the record's `name`, so `SessionVault.register_client`
tokenises it to CLIENT_REF before any outbound call, exactly like a seeded client.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.pii_vault import scrub_transcript_pii
from backend.prewarm_fastpath import PREWARM, prewarm_client
from backend.wealth_advisory import benchmark_portfolio_vs_goals
from backend.wealth_tools import profile_from_client

WALKIN_FIRST_ID, WALKIN_MAX = 901, 99  # C901..C999, never clashing with seeded C001..C010
_ALIAS = re.compile(r"^[A-Za-z][A-Za-z .'-]{0,23}$")
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'&()/-]{0,39}$")
AGE_MID = {"25-34": 30, "35-44": 40, "45-54": 50, "55-64": 60, "65+": 68}
GEO_LABEL = {
    "B30_NORTH_INDIA": "B30 town, North India",
    "T1_METRO": "T1 metro",
    "T2_REGIONAL": "T2 regional town",
}
STABILITY = {
    "first_time_b30": "salaried_stable",
    "sme_business_owner": "business_variable",
    "salaried_affluent": "salaried_stable",
    "retiree_income": "retired_pension",
}
OCCUPATION = {
    "first_time_b30": "Salaried, first-time investor",
    "sme_business_owner": "Business owner",
    "salaried_affluent": "Salaried professional",
    "retiree_income": "Retired",
}
SAMPLE_SME = {
    "display_alias": "Prospect K",
    "geo_tier": "B30_NORTH_INDIA",
    "client_archetype": "sme_business_owner",
    "age_band": "35-44",
    "tax_slab_pct": 30,
    "annual_income_inr": 2_400_000,
    "monthly_expenses_inr": 90_000,
    "existing_fd_inr": 1_200_000,
    "existing_mf_inr": 0,
    "existing_term_cover_inr": 5_000_000,
    "nominee_present": False,
    "goal_label": "Child's higher education",
    "goal_amount_today_inr": 1_500_000,
    "goal_years": 8,
    "risk_tolerance_score": 5,
}


class WalkInRequest(BaseModel):
    """Alias + financial parameters only; any identity field is an unknown key, so a 422."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    display_alias: str = Field(min_length=1, max_length=24)
    geo_tier: Literal["B30_NORTH_INDIA", "T1_METRO", "T2_REGIONAL"]
    client_archetype: Literal[
        "first_time_b30", "sme_business_owner", "salaried_affluent", "retiree_income"
    ]
    age_band: Literal["25-34", "35-44", "45-54", "55-64", "65+"]
    tax_slab_pct: Literal[0, 10, 20, 30]
    annual_income_inr: float = Field(ge=0, le=100_000_000)
    monthly_expenses_inr: float = Field(ge=0, le=5_000_000)
    existing_fd_inr: float = Field(default=0, ge=0, le=500_000_000)
    existing_mf_inr: float = Field(default=0, ge=0, le=500_000_000)
    existing_term_cover_inr: float = Field(default=0, ge=0, le=500_000_000)
    nominee_present: bool = False
    goal_label: str = Field(min_length=2, max_length=40)
    goal_amount_today_inr: float = Field(ge=10_000, le=500_000_000)
    goal_years: int = Field(ge=1, le=30)
    risk_tolerance_score: int = Field(ge=1, le=10)

    @field_validator("display_alias")
    @classmethod
    def _alias(cls, value: str) -> str:
        if not _ALIAS.match(value):
            raise ValueError("alias: letters, spaces, . ' - only (a first name or a label)")
        return value

    @field_validator("goal_label")
    @classmethod
    def _label(cls, value: str) -> str:
        if not _LABEL.match(value) or scrub_transcript_pii(value) != value:
            raise ValueError("goal label: short plain words, no identifiers")
        return value


def risk_label(score: int) -> str:
    """Same labels as the seeded CRM (Conservative ... High) from the 1-10 comfort score."""
    if score <= 3:
        return "Conservative"
    return "Moderate" if score <= 6 else "Moderately High" if score == 7 else "High"


def _holdings(req: WalkInRequest) -> list[dict[str, Any]]:
    rows = []
    if req.existing_fd_inr:
        fd = {"instrument_type": "bank_fd", "label": "Fixed deposits"}
        rows.append({**fd, "current_value_inr": req.existing_fd_inr})
        rows[-1]["nominee_present"] = req.nominee_present
    if req.existing_mf_inr:
        mf = {"instrument_type": "mf_equity", "label": "Mutual funds"}
        rows.append({**mf, "current_value_inr": req.existing_mf_inr})
        rows[-1]["earmarked_goal"] = req.goal_label
    return rows


def build_walkin_record(req: WalkInRequest, client_id: str) -> dict[str, Any]:
    """A CRM-shaped synthetic record; FDs double as the emergency pot (breakable, liquid)."""
    goal = {
        "name": req.goal_label,
        "today_cost_inr": req.goal_amount_today_inr,
        "years": req.goal_years,
        "inflation_pct": 8,
        "priority": 1,
        "current_monthly_sip_inr": 0,
    }
    return {
        "client_id": client_id,
        "name": req.display_alias,
        "display_name": req.display_alias,
        "city": GEO_LABEL[req.geo_tier],
        "geo_tier": req.geo_tier,
        "preferred_language": "pa" if req.geo_tier == "B30_NORTH_INDIA" else "hi",
        "age": AGE_MID[req.age_band],
        "age_band": req.age_band,
        "client_archetype": req.client_archetype,
        "occupation": OCCUPATION[req.client_archetype],
        "income_stability": STABILITY[req.client_archetype],
        "annual_income_inr": req.annual_income_inr,
        "monthly_expenses_inr": req.monthly_expenses_inr,
        "liquid_emergency_inr": req.existing_fd_inr,
        "term_cover_inr": req.existing_term_cover_inr,
        "health_cover_inr": 0,
        "liabilities_inr": 0,
        "monthly_emi_inr": 0,
        "dependents": 1 if req.client_archetype == "retiree_income" else 2,
        "risk_tolerance_score": req.risk_tolerance_score,
        "risk_profile": risk_label(req.risk_tolerance_score),
        "drawdown_comfort_pct": req.risk_tolerance_score * 3,
        "equity_experience_years": 1 if req.existing_mf_inr else 0,
        "nominee_present": req.nominee_present,
        "tax_slab_pct": req.tax_slab_pct,
        "existing_fd_inr": req.existing_fd_inr,
        "existing_holdings": _holdings(req),
        "goals": [goal],
        "prior_notes": [],
        "synthetic": True,
        "walk_in": True,
    }


class WalkInOverlayStore:
    """Wraps any CRM store; walk-ins are served from memory and dropped on reset."""

    def __init__(self, base: Any) -> None:
        self._base = base
        self._walkins: dict[str, dict[str, Any]] = {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self._base, name)

    def next_id(self) -> str | None:
        for n in range(WALKIN_FIRST_ID, WALKIN_FIRST_ID + WALKIN_MAX):
            if f"C{n}" not in self._walkins:
                return f"C{n}"
        return None

    def add_walkin(self, record: dict[str, Any]) -> None:
        self._walkins[record["client_id"]] = record

    def walkin_count(self) -> int:
        return len(self._walkins)

    async def get_client(self, key: str) -> dict[str, Any] | None:
        if key in self._walkins:
            return copy.deepcopy(self._walkins[key])
        return await self._base.get_client(key)

    async def list_clients(self) -> list[dict[str, Any]]:
        walkins = [copy.deepcopy(r) for r in self._walkins.values()]
        return [*await self._base.list_clients(), *walkins]

    async def reset(self) -> None:
        self._walkins.clear()
        await self._base.reset()


def benchmark_summary(record: dict[str, Any]) -> dict[str, Any]:
    report = benchmark_portfolio_vs_goals(profile_from_client(record))
    goal = report.goals[0] if report.goals else None
    return {
        "goal": record["goals"][0]["name"],
        "funded_ratio_pct": goal.funded_ratio_pct if goal else None,
        "additional_monthly_sip_inr": goal.additional_monthly_sip_inr if goal else None,
        "protection_flags": list(report.protection_flags),
        "concentration_flags": list(report.concentration_flags),
    }


async def register_walkin(
    req: WalkInRequest, store: WalkInOverlayStore, knowledge: Any
) -> dict[str, Any] | None:
    """Store the record, benchmark it, run the IC rules and pre-warm; None when full."""
    client_id = store.next_id()
    if client_id is None:
        return None
    record = build_walkin_record(req, client_id)
    store.add_walkin(record)
    warmed = await prewarm_client(client_id, store, knowledge) or {}
    cached = PREWARM.get(client_id)
    return {
        "client_id": client_id,
        "display_alias": req.display_alias,
        "walk_in_brief": warmed.get("walk_in_brief", []),
        "ic_flags": warmed.get("ic_flags", []),
        "readiness_ribbon": cached.ribbon if cached else None,
        "benchmark_summary": benchmark_summary(record),
        "prewarm_ms": warmed.get("prewarm_ms"),
        "stored": "server_memory_only",
    }
