"""Distributor controls: coaching intensity, whisper feedback and silent Quick-Capture chips.

* Intensity: `silent` (cards only, no whispers), `balanced` (default: the high-value
  triggers only), `active` (also a step-by-step next-question nudge after client turns).
* Feedback on a whisper: `useful` is counted; `skip` mutes that nudge type through the
  next client turn.
* Quick-Capture chips act silently (no audio): propose a starter SIP, mark the client ready to
  lock, flag a nominee / protection gap, or escalate to the branch head. A free-text note is
  scrubbed by the Zero-PII firewall before it is stored, so it is safe for any later call.

State is per session id (bounded), so the HTTP endpoint and the WebSocket share it.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.observability import METRICS
from backend.pii_vault import sanitize_for_external_api, scrub_transcript_pii
from backend.prompt_cards import quick_tap, should_whisper

if TYPE_CHECKING:
    from backend.session import SessionRuntime
    from backend.tool_context import SessionContext

Intensity = Literal["silent", "balanced", "active"]
Chip = Literal["propose_starter_sip", "ready_to_lock", "flag_nominee", "escalate_branch_head"]
ACTIVE_ONLY = "active_step"
MAX_SESSIONS = 500
CHIP_LABELS = {
    "propose_starter_sip": "Propose Starter SIP",
    "ready_to_lock": "Client Ready to Lock",
    "flag_nominee": "Flag Nominee / Protection",
    "escalate_branch_head": "Escalate Branch Head",
}


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trigger: str = Field(min_length=2, max_length=40, pattern=r"^[a-z_]+$")
    verdict: Literal["useful", "skip"]


class Capture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chip: Chip
    note: str = Field(default="", max_length=300)


class ControlsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intensity: Intensity | None = None
    feedback: Feedback | None = None
    capture: Capture | None = None


@dataclass
class Controls:
    intensity: Intensity = "balanced"
    muted: dict[str, int] = field(default_factory=dict)  # trigger -> last muted client turn
    feedback: dict[str, int] = field(default_factory=lambda: {"useful": 0, "skip": 0})
    captures: list[dict[str, str]] = field(default_factory=list)

    def snapshot(self) -> dict[str, Any]:
        return {
            "intensity": self.intensity,
            "muted": sorted(self.muted),
            "feedback": dict(self.feedback),
            "captures": list(self.captures[-10:]),
        }


REGISTRY: OrderedDict[str, Controls] = OrderedDict()


def controls_for(session_id: str) -> Controls:
    if session_id not in REGISTRY:
        REGISTRY[session_id] = Controls()
        while len(REGISTRY) > MAX_SESSIONS:
            REGISTRY.popitem(last=False)
    return REGISTRY[session_id]


def client_turns(ctx: SessionContext) -> int:
    return sum(1 for line in ctx.transcript if line.get("speaker") == "client")


def whisper_allowed(ctx: SessionContext, trigger: str) -> bool:
    """Whisper discipline plus the distributor's own intensity and Skip choices."""
    c = REGISTRY.get(ctx.session_id) or Controls()
    if c.intensity == "silent":
        return False
    if trigger == ACTIVE_ONLY:
        return c.intensity == "active"
    if trigger in c.muted and client_turns(ctx) <= c.muted[trigger]:
        return False
    return should_whisper(trigger)


def apply_feedback(ctx: SessionContext, fb: Feedback) -> None:
    c = controls_for(ctx.session_id)
    c.feedback[fb.verdict] += 1
    METRICS.inc("whisper_feedback_total", verdict=fb.verdict)
    if fb.verdict == "skip":  # muted for the rest of this turn and the next client turn
        c.muted[fb.trigger] = client_turns(ctx) + 1


def safe_note(ctx: SessionContext, note: str) -> str:
    """Notes pass the Zero-PII firewall (names, IDs, phone, e-mail) before they are kept."""
    return str(sanitize_for_external_api(scrub_transcript_pii(note), ctx.vault))[:300]


async def apply_capture(rt: SessionRuntime, cap: Capture) -> dict[str, str]:
    """Run one silent chip: no whisper audio, only cards, CRM tasks and a scrubbed note."""
    from backend import closure_engine  # imports canvas_session; keep this module light
    from backend.tools import run_tool

    ctx = rt.ctx
    entry = {"chip": cap.chip, "label": CHIP_LABELS[cap.chip], "note": safe_note(ctx, cap.note)}
    controls_for(ctx.session_id).captures.append(entry)
    METRICS.inc("quick_capture_total", chip=cap.chip)
    if cap.chip in ("propose_starter_sip", "ready_to_lock"):
        await closure_engine.on_client_line(rt, "theek hai", silent=True)
        plan = closure_engine.closure_for(ctx.session_id)
        if cap.chip == "ready_to_lock" and plan:
            await rt.emit({"type": "ready_to_close", "plan": plan})
    elif cap.chip == "flag_nominee":
        ctx.action_log.append({"action": "nominee_protection_flag", "note": entry["note"]})
    else:
        reason = entry["note"] or "Distributor flagged for branch-head review."
        args = {"client_id": ctx.client_id, "reason": reason, "product_requested": ""}
        await run_tool(ctx, "escalate_to_branch_head", args)
    await rt.emit({"type": "capture_ack", **entry})
    return entry


async def apply_controls(rt: SessionRuntime | None, ctx: Any, req: ControlsRequest) -> dict:
    """Shared by POST /api/session/{id}/controls and the WebSocket `controls` frame."""
    c = controls_for(ctx.session_id)
    if req.intensity:
        c.intensity = req.intensity
        METRICS.inc("intensity_changes_total", intensity=req.intensity)
    if req.feedback:
        apply_feedback(ctx, req.feedback)
    if req.capture and rt is not None:
        await apply_capture(rt, req.capture)
    if rt is not None:
        await rt.emit({"type": "controls", **c.snapshot()})
    return c.snapshot()


async def active_step(rt: SessionRuntime) -> None:
    """Active mode only: one next-question nudge after a client turn."""
    if (REGISTRY.get(rt.ctx.session_id) or Controls()).intensity == "active":
        await rt.whisper(quick_tap("STAGE_NEXT", rt.ctx.language), ACTIVE_ONLY, 0.0)
