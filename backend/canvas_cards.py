"""Moment Canvas: typed card and readiness-ribbon events built from tool payloads.

Every card is assembled deterministically from a tool result that already passed the
Zero-PII firewall (names appear only as vault tokens such as `CLIENT_REF`). No LLM is
called, so a card adds no voice latency. Each card carries two views: the distributor's
private coaching view and a `client_safe_view` that may be shown to the client on the
laptop. The client view holds a first name and educational figures only.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.canvas_roman import roman_title
from backend.name_guard import is_clean
from backend.wealth_advisory import compute_asset_allocation
from backend.wealth_math import (
    DEFAULT_EDUCATION_INFLATION_PCT,
    calc_inflation_adjusted_corpus,
    calc_required_monthly_sip,
    calc_step_up_sip,
    fmt_inr,
)
from backend.wealth_models import RISK_SCALE
from backend.what_if import what_if_seed

CardType = Literal[
    "goal_math",
    "empathy_battlecard",
    "portfolio_benchmark",
    "product_nuance",
    "ips_summary",
    "closure_plan",
]
VisualType = Literal[
    "comparison_bars", "allocation_bars", "goal_progress", "key_points", "review_cadence"
]
DISCLAIMER = (
    "Illustrative assumptions only · Incidental distributor summary, not SEBI RIA "
    "investment advice."
)
# Words that belong to the private cockpit and must never reach the client's screen.
CLIENT_UNSAFE_TERMS = (
    "whisper",
    "spin",
    "loss aversion",
    "guardrail",
    "objection",
    "churn",
    "escalation alert",
    "escalat",
    "coach",
)
ASSET_LABELS = {
    "equity": "Equity",
    "debt": "Debt",
    "hybrid": "Hybrid",
    "gold_liquid": "Gold & liquid",
}


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Bar(Model):
    """One bar or point. `pct` is a 0-100 width for pure-CSS bars; None means a text point."""

    label: str
    value_text: str
    pct: float | None = None
    target_pct: float | None = None
    band_pct: float | None = None
    tone: Literal["neutral", "good", "warn"] = "neutral"


class DistributorView(Model):
    headline: str
    empathy_cue: str = ""
    bridge_question: str = ""
    guardrail_alert: str = ""
    metrics: list[Bar] = Field(default_factory=list)


class ClientSafeView(Model):
    title_en: str
    title_local: str
    title_roman: str = ""  # filled from canvas_roman when left empty
    subtitle_en: str = ""
    visual_type: VisualType
    bars_or_points: list[Bar] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER
    evaluation_trace: dict[str, Any] | None = (
        None  # fairness_views.EvaluationTrace (Check the Math)
    )
    cost_of_waiting: dict[str, Any] | None = None  # client_proof.waiting_summary

    @model_validator(mode="after")
    def _roman(self) -> ClientSafeView:
        self.title_roman = self.title_roman or roman_title(self.title_local, self.title_en)
        return self


class CanvasCardEvent(Model):
    type: Literal["canvas_card"] = "canvas_card"
    card_id: str
    sequence_no: int = 0
    turn_generation_id: int = 0
    source: Literal["fastpath", "tool"] = "tool"  # fastpath cards are upgraded in place
    what_if_seed: dict[str, float] | None = None  # goal_math only: Client View slider start
    card_type: CardType
    client_view_eligible: bool
    timestamp_ms: int = 0
    citations: list[str] = Field(default_factory=list)
    distributor_view: DistributorView
    client_safe_view: ClientSafeView


class ReadinessRibbonEvent(Model):
    type: Literal["readiness_ribbon"] = "readiness_ribbon"
    emergency_status: Literal["ok", "gap"]
    term_cover_status: Literal["ok", "gap"]
    nominee_status: Literal["ok", "missing"]
    binding_risk_profile: str
    client_tone: Literal["calm", "hesitant", "anxious"] = "calm"
    timestamp_ms: int = 0


def client_text_is_safe(text: str) -> bool:
    low = text.lower()
    return not any(term in low for term in CLIENT_UNSAFE_TERMS) and is_clean(low)


def safe_points(points: list[Bar]) -> list[Bar]:
    """Drop any client point whose words belong to the private cockpit."""
    return [p for p in points if client_text_is_safe(f"{p.label} {p.value_text}")]


def local_title(language: str, pa: str, hi: str, en: str) -> str:
    return {"pa": pa, "hi": hi}.get(language, en)


def _risk_level(risk: str) -> Any:
    return risk if risk in RISK_SCALE else "Moderate"


def _goal_numbers(args: dict[str, Any], goal: dict[str, Any] | None) -> dict[str, Any]:
    """Prefer the benchmarked goal (exact wealth_math figures); else compute from args."""
    years = float(args.get("years", 5))
    if goal and abs(float(goal.get("years", 0)) - years) < 0.5:
        return dict(goal)
    cost = float(args.get("target_amount_inr", 0))
    target = calc_inflation_adjusted_corpus(cost, years, DEFAULT_EDUCATION_INFLATION_PCT)
    return {
        "goal": "Family goal",
        "years": years,
        "today_cost_inr": round(cost),
        "inflation_adjusted_target_inr": target,
        "funded_ratio_pct": 0.0,
        "additional_monthly_sip_inr": calc_required_monthly_sip(target, years, 12.0),
        "step_up_10pct_sip_inr": calc_step_up_sip(target, years, 12.0),
    }


def goal_math_card(
    sip: dict[str, Any], args: dict[str, Any], goal: dict[str, Any] | None, risk: str, lang: str
) -> CanvasCardEvent:
    g = _goal_numbers(args, goal)
    years = float(g["years"])
    plan = compute_asset_allocation(_risk_level(risk), years)
    glide = next((s for s in plan.glide_path if s.startswith("18")), plan.glide_path[0])
    funded = float(g["funded_ratio_pct"])
    target, today = fmt_inr(g["inflation_adjusted_target_inr"]), fmt_inr(g["today_cost_inr"])
    flat, step = fmt_inr(g["additional_monthly_sip_inr"]), fmt_inr(g["step_up_10pct_sip_inr"])
    metrics = [
        Bar(label="Today's cost", value_text=f"₹{today}"),
        Bar(label=f"Target in {years:g}y at 8% inflation", value_text=f"₹{target}"),
        Bar(label="Funded today", value_text=f"{funded:g}%", pct=funded, tone="warn"),
        Bar(label="Flat SIP to close gap", value_text=f"₹{flat}/mo"),
        Bar(label="10% step-up SIP start", value_text=f"₹{step}/mo", tone="good"),
        Bar(label="Horizon bucket", value_text=plan.horizon_bucket),
        Bar(
            label="SIP for stated amount (12% assumed)",
            value_text=f"₹{fmt_inr(sip.get('monthly_sip_rounded_inr', 0))}/mo",
        ),
    ]
    client = [
        Bar(label="Ready today", value_text=f"{funded:g}%", pct=funded),
        Bar(label="Monthly SIP to close the gap", value_text=f"₹{flat}"),
        Bar(label="Or start lower, rising 10% a year", value_text=f"₹{step}"),
    ]
    return CanvasCardEvent(
        card_id="goal_math_default",
        card_type="goal_math",
        client_view_eligible=True,
        what_if_seed=what_if_seed(g),
        citations=["WM-TRUTH-01", "CFP-HIER-01", "CFP-ALLOC-01"],
        distributor_view=DistributorView(
            headline=f"{g['goal']}: ₹{target} in {years:g}y, {funded:g}% funded",
            empathy_cue="Start from the family's dream, then show the number on screen.",
            bridge_question="Would a SIP that grows with your business feel easier to start?",
            guardrail_alert=f"Glide path: {glide}",
            metrics=metrics,
        ),
        client_safe_view=ClientSafeView(
            title_en=f"{g['goal']} for CLIENT_REF ji",
            title_local=local_title(
                lang, "ਤੁਹਾਡਾ ਟੀਚਾ, ਕਦਮ-ਦਰ-ਕਦਮ", "आपका लक्ष्य, कदम-दर-कदम", "Your goal"
            ),
            subtitle_en=f"₹{today} today becomes about ₹{target} in {years:g} years at 8% "
            "education inflation.",
            visual_type="goal_progress",
            bars_or_points=safe_points(client),
        ),
    )


def benchmark_card(payload: dict[str, Any], lang: str) -> CanvasCardEvent:
    bench, risk = payload.get("benchmark", {}), payload.get("risk_profile", {})
    actual, target = bench.get("actual_allocation_pct", {}), bench.get("target_allocation_pct", {})
    metrics = [
        Bar(
            label=f"{ASSET_LABELS.get(c, c)} actual vs target",
            value_text=f"{actual[c]:g}% vs {target.get(c, 0):g}%",
            pct=float(actual[c]),
            target_pct=float(target.get(c, 0)),
            band_pct=5.0,
            tone="warn" if abs(actual[c] - target.get(c, 0)) > 5 else "good",
        )
        for c in actual
    ]
    alerts = bench.get("concentration_flags", []) + bench.get("protection_flags", [])
    client = [
        Bar(label=ASSET_LABELS.get(c, c), value_text=f"{t:g}% ±5%", pct=float(t), band_pct=5.0)
        for c, t in target.items()
    ]
    return CanvasCardEvent(
        card_id="portfolio_benchmark",
        card_type="portfolio_benchmark",
        client_view_eligible=True,
        citations=list(payload.get("cite", ["CFP-ALLOC-01"])),
        distributor_view=DistributorView(
            headline=f"₹{fmt_inr(bench.get('total_value_inr', 0))} portfolio · binding risk "
            f"{risk.get('effective', 'n/a')}",
            empathy_cue="Honour what the FDs built before showing any drift.",
            bridge_question="How do you balance protecting what you have built against "
            "growing ahead of inflation?",
            guardrail_alert=" · ".join(alerts[:4]),
            metrics=metrics,
        ),
        client_safe_view=ClientSafeView(
            title_en="A balanced family mix",
            title_local=local_title(
                lang, "ਪਰਿਵਾਰ ਲਈ ਸੰਤੁਲਿਤ ਮਿਸ਼ਰਣ", "परिवार के लिए संतुलित मिश्रण", "A balanced mix"
            ),
            subtitle_en="Target mix for your risk comfort, reviewed within ±5% bands.",
            visual_type="allocation_bars",
            bars_or_points=safe_points(client),
        ),
    )


def ribbon_from_gaps(
    gaps: dict[str, Any], nominee_ok: bool, risk: str, tone: str
) -> ReadinessRibbonEvent:
    return ReadinessRibbonEvent(
        emergency_status="gap" if gaps.get("emergency_gap_inr", 0) > 0 else "ok",
        term_cover_status="gap" if gaps.get("term_gap_inr", 0) > 0 else "ok",
        nominee_status="ok" if nominee_ok else "missing",
        binding_risk_profile=risk or "n/a",
        client_tone=tone,  # type: ignore[arg-type]
    )
