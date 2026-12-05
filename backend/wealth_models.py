"""Typed contracts for the deterministic wealth engine (Pydantic v2).

Every figure the coach shows comes from these models and the pure functions in
`wealth_math` / `wealth_advisory`; the LLM never does the arithmetic.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

InstrumentType = Literal[
    "bank_fd",
    "corporate_bond",
    "mf_equity",
    "mf_debt",
    "mf_hybrid",
    "gold",
    "sif",
    "pms",
    "aif",
    "insurance_endowment",
    "cash",
]
RiskLevel = Literal["Conservative", "Moderately Conservative", "Moderate", "Growth", "Aggressive"]
RISK_SCALE: tuple[RiskLevel, ...] = (
    "Conservative",
    "Moderately Conservative",
    "Moderate",
    "Growth",
    "Aggressive",
)
AssetClass = Literal["equity", "debt", "hybrid", "gold_liquid"]
IncomeStability = Literal["salaried_stable", "business_variable", "retired_pension", "irregular"]
ProductType = Literal["bank_fd", "corporate_bond", "mutual_fund", "sif", "pms", "aif"]

# Illustrative reference tables shared by the advisory functions.
EXPECTED_RETURN_PCT: dict[str, float] = {
    "Conservative": 6.5,
    "Moderately Conservative": 8.0,
    "Moderate": 9.5,
    "Growth": 11.0,
    "Aggressive": 12.0,
}
BASE_MIX: dict[str, tuple[float, float, float, float]] = {  # equity, debt, hybrid, gold_liquid
    "Conservative": (10, 65, 15, 10),
    "Moderately Conservative": (25, 50, 15, 10),
    "Moderate": (40, 35, 15, 10),
    "Growth": (55, 25, 12, 8),
    "Aggressive": (70, 15, 10, 5),
}
ASSET_CLASS = {
    "bank_fd": "debt",
    "corporate_bond": "debt",
    "mf_debt": "debt",
    "insurance_endowment": "debt",
    "mf_equity": "equity",
    "pms": "equity",
    "aif": "equity",
    "mf_hybrid": "hybrid",
    "sif": "hybrid",
    "gold": "gold_liquid",
    "cash": "gold_liquid",
}
CLASSES = ("equity", "debt", "hybrid", "gold_liquid")
DRIFT_BAND_PCT = 5.0
DICGC_LIMIT_INR = 500_000


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PortfolioHolding(Model):
    """One existing holding (synthetic). `lock_in_years_left` 0 means freely redeemable."""

    instrument_type: InstrumentType
    label: str = Field(max_length=80)
    current_value_inr: float = Field(ge=0)
    issuer: str = Field(default="", max_length=60)
    credit_rating: str = Field(default="", max_length=20)
    listed: bool = True
    lock_in_years_left: float = Field(default=0, ge=0, le=40)
    liquidity_days: int = Field(default=1, ge=0, le=3650)
    nominee_present: bool = True
    earmarked_goal: str = Field(default="", max_length=60)
    held_months: int = Field(default=24, ge=0, le=600)


class FinancialGoal(Model):
    name: str = Field(max_length=60)
    today_cost_inr: float = Field(gt=0)
    years: float = Field(gt=0, le=40)
    inflation_pct: float = Field(default=6.0, ge=0, le=15)
    priority: int = Field(default=1, ge=1, le=5)
    essential: bool = True
    earmarked_inr: float = Field(default=0, ge=0)
    current_monthly_sip_inr: float = Field(default=0, ge=0)


class HouseholdFinancialProfile(Model):
    client_ref: str = "CLIENT_REF"
    age: int = Field(ge=18, le=90)
    income_stability: IncomeStability = "salaried_stable"
    annual_income_inr: float = Field(ge=0)
    monthly_expenses_inr: float = Field(ge=0)
    monthly_emi_inr: float = Field(default=0, ge=0)
    liquid_emergency_inr: float = Field(default=0, ge=0)
    liabilities_inr: float = Field(default=0, ge=0)
    term_cover_inr: float = Field(default=0, ge=0)
    health_cover_inr: float = Field(default=0, ge=0)
    dependents: int = Field(default=0, ge=0, le=10)
    risk_tolerance_score: int = Field(default=5, ge=1, le=10)
    drawdown_comfort_pct: float = Field(default=10, ge=0, le=60)
    equity_experience_years: float = Field(default=0, ge=0, le=60)
    nominee_present: bool = True
    holdings: list[PortfolioHolding] = Field(default_factory=list)
    goals: list[FinancialGoal] = Field(default_factory=list)


class RiskProfileResult(Model):
    capacity: RiskLevel
    tolerance: RiskLevel
    effective: RiskLevel
    binding_constraint: Literal["capacity", "tolerance", "both"]
    capacity_score: int
    tolerance_score: int
    capacity_caps: list[str]
    required_return_pct: float
    required_level: RiskLevel
    risk_required_exceeds_effective: bool
    recommendations: list[str]


class AllocationBand(Model):
    asset_class: AssetClass
    min_pct: float
    target_pct: float
    max_pct: float


class AssetAllocationPlan(Model):
    risk_profile: RiskLevel
    horizon_years: float
    horizon_bucket: Literal["<1y", "1-3y", "3-5y", "5-7y+"]
    bands: list[AllocationBand]
    expected_return_pct: float
    glide_path: list[str]


class GoalFunding(Model):
    goal: str
    years: float
    today_cost_inr: int
    inflation_adjusted_target_inr: int
    projected_corpus_inr: int
    funded_ratio_pct: float
    shortfall_inr: int
    additional_monthly_sip_inr: int
    step_up_10pct_sip_inr: int


class PortfolioBenchmarkReport(Model):
    total_value_inr: int
    actual_allocation_pct: dict[str, float]
    target_allocation_pct: dict[str, float]
    drift_pct: dict[str, float]
    drift_breaches: list[str]
    concentration_flags: list[str]
    protection_flags: list[str]
    goals: list[GoalFunding]
    assumptions_note: str


class ProductEligibilityResult(Model):
    product_type: ProductType
    status: Literal["eligible", "blocked", "escalate", "caution"]
    eligible: bool
    minimum_ticket_inr: int
    escalation_required: bool
    reasons: list[str]
    risk_notes: list[str]
    tax_notes: list[str]
    doc_ids: list[str]


class InvestmentPurposeStatement(Model):
    client_ref: str
    purpose: str
    ranked_goals: list[dict[str, object]]
    risk: dict[str, str]
    target_allocation: list[AllocationBand]
    drift_band_pct: float = 5.0
    prerequisites: list[str]
    permitted_products: list[str]
    distributor_disclosure: str
    behavioural_guardrails: list[str]
    doc_ids: list[str]


class ReviewItem(Model):
    cadence: str
    focus: str


class ReviewSchedule(Model):
    items: list[ReviewItem]
    pre_goal_reviews: list[str]
    life_event_triggers: list[str]
