"""Pydantic v2 request schemas with strict length and range bounds."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.session_controls import Capture, Feedback, Intensity

Language = Literal["pa", "hi-en", "hi", "en"]
Stage = Literal["S", "P", "I", "N", "OBJECTION", "READBACK"]
QuickCard = Literal[
    "OBJECTION_FD", "OBJECTION_MARKET_FALL", "OBJECTION_LOCK_IN", "OBJECTION_FEES", "STAGE_NEXT"
]
ClientId = Annotated[str, StringConstraints(pattern=r"^C\d{3}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class WsClientMessage(Strict):
    """A JSON control frame from the browser over /ws/live."""

    type: Literal[
        "text_cue",
        "sim_beat",
        "quick_tap",
        "stage",
        "end",
        "ping",
        "controls",
        "simulate_tough",
        "select_client",
    ]
    text: str | None = Field(default=None, max_length=500)
    beat: int | None = Field(default=None, ge=1, le=4)
    card: QuickCard | None = None
    stage: Stage | None = None
    client_id: ClientId | None = None
    intensity: Intensity | None = None  # `controls` frames (same as the HTTP endpoint)
    feedback: Feedback | None = None
    capture: Capture | None = None


class TranscriptLine(Strict):
    speaker: Literal["client", "distributor", "coach"]
    text: str = Field(min_length=1, max_length=600)


class Correction(Strict):
    field: Literal["sip_amount_inr", "sip_date", "goal_amount_inr", "years", "product"]
    old: str = Field(max_length=60)
    new: str = Field(max_length=60)


class PostMeetingRequest(Strict):
    client_id: ClientId
    session_id: str = Field(default="", max_length=64)
    language: Literal["pa", "hi"] = "pa"
    transcript: list[TranscriptLine] = Field(default_factory=list, max_length=200)
    goal: str = Field(default="Child education", max_length=120)
    goal_amount_inr: int = Field(default=1_400_000, ge=10_000, le=1_000_000_000)
    years: int = Field(default=15, ge=1, le=40)
    sip_amount_inr: int = Field(default=3000, ge=100, le=10_000_000)
    sip_date: int = Field(default=5, ge=1, le=28)
    product_doc_id: str = Field(default="fs_flexi_cap", pattern=r"^[a-z_]{3,40}$")
    corrections: list[Correction] = Field(default_factory=list, max_length=10)
    voice_correction_text: str = Field(default="", max_length=300)


class ApproveRequest(Strict):
    draft_id: str = Field(pattern=r"^D[0-9a-f]{10}$")
    approved_by: str = Field(default="Distributor (ARN-XXXXXX)", max_length=60)
    idempotency_key: str = Field(default="", max_length=64, pattern=r"^[A-Za-z0-9\-_]*$")


class EscalateRequest(Strict):
    client_id: ClientId
    reason: str = Field(min_length=3, max_length=300)
    product_requested: str = Field(default="", max_length=120)


class InsightsRequest(Strict):
    question: str = Field(min_length=2, max_length=400)


class WebhookPayload(Strict):
    draft_id: str = Field(pattern=r"^D[0-9a-f]{10}$")
    client_id: ClientId
    meeting: dict[str, object]
    follow_up: dict[str, object]
    approved_by: str = Field(max_length=60)
