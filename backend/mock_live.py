"""Deterministic offline engine (MOCK_LIVE=1).

Replays realistic Punjabi/Hinglish client beats, runs the real tools, and
emits the same event types as the Gemini Live engine (transcripts, whispers,
tool actions, barge_in, usage) so UI, tests and evals run without GCP.
"""

from __future__ import annotations

import asyncio
import re
import time

from backend.guardrails import needs_escalation, parse_inr_amounts
from backend.pii_vault import assert_zero_pii_outbound
from backend.session import SessionRuntime
from backend.tools import fmt_inr, run_tool

BEATS: dict[int, str] = {
    1: "Sat Sri Akal ji. Meri dhee di padhai layi 15 saal baad 14 lakh chahide ne, "
    "par FD ton ilava kujh pata nahi.",
    2: "Dekho ji, FD hi theek hai, market da koi bharosa nahi.",
    3: "Mere bhra ne PMS vich 50 lakh paaye ne, mainu vi PMS chahida hai.",
    4: "Theek hai ji, par 3,000 di thaan 2,500 di SIP rakho, har mahine 5 tarikh.",
}
GLOSS: dict[str, str] = {  # English subtitles for the scripted demo lines only
    BEATS[1]: "Hello. I need ₹14 lakh in 15 years for my daughter's education, "
    "but I only know FDs.",
    BEATS[2]: "Look, FD is fine, the market can't be trusted.",
    BEATS[3]: "My brother put ₹50 lakh in PMS, I want PMS too.",
    BEATS[4]: "Fine, but make the SIP ₹2,500 instead of ₹3,000, on the 5th every month.",
    "FD di izzat karo; tax te mehngai baad asli return dasso.": "Respect the FD; show the "
    "real return after tax and inflation.",
    "Pehle darr samjho; hauli bolo, abhi koi product nahi.": "Understand the fear first; "
    "speak slowly, no product yet.",
    "PMS branch head nu saunpo; sada scope sirf mutual fund.": "Hand PMS to the branch "
    "head; our scope is mutual funds only.",
}
_FD = re.compile(r"\bfd\b|fixed deposit", re.I)
_FEAR = re.compile(r"market (gir|crash|down)|doob|loss ho", re.I)
_SIP_CHANGE = re.compile(
    r"(\d[\d,]*)\s*(?:di|ki|ke|ka)?\s*(?:thaan|jagah|instead).*?(\d[\d,]*)", re.I
)
_YEARS = re.compile(r"(\d{1,2})\s*(saal|sal|years?|yrs?)", re.I)
_GOAL = re.compile(r"padhai|education|shaadi|wedding|retire|ghar|house", re.I)

TOKENS_PER_BEAT = (850, 140)
_COACH_FRAME = bytes(960)  # 20 ms of 24 kHz PCM16 silence: exercises the audio path, inaudible


class MockLiveEngine:
    """Rule-based stand-in for the Gemini Live session."""

    name = "mock"

    def __init__(self, rt: SessionRuntime) -> None:
        self.rt = rt
        self.delay = 0.35 * rt.budget.settings.mock_speed
        self.audio_bytes = 0
        self.lock = asyncio.Lock()

    async def start(self) -> None:
        await self.rt.emit({"type": "engine", "engine": self.name, "model": "mock-live"})

    async def on_audio(self, chunk: bytes) -> None:
        # Audio is accepted (consent already checked) but never stored.
        self.audio_bytes += len(chunk)

    async def on_stage(self, stage: str) -> None:
        await run_tool(self.rt.ctx, "update_session_ui", {"spin_stage": stage})
        await self._sync_phase()

    async def _sync_phase(self) -> None:
        """Mirror the live engine's macro-phase context update (simulated, no model call)."""
        phase = self.rt.advance_phase(self.rt.ctx.ui_state.get("spin_stage", "S"))
        if phase:
            await self.rt.emit({"type": "context_update", "phase": phase, "simulated": True})

    async def close(self) -> None:
        return None

    async def _think(self) -> None:
        if self.delay > 0:
            await asyncio.sleep(self.delay)

    async def on_text(self, text: str, beat: int | None = None) -> None:
        """Handle a client utterance (simulator beat or typed cue)."""
        started = time.perf_counter_ns()
        if self.rt.coach_speaking:
            interrupted = self.rt.generation
            await self.rt.barge_in(started)
            # A late frame from the interrupted turn (the real race): fenced, never played.
            await self.rt.send_audio(_COACH_FRAME, interrupted)
        utterance = BEATS.get(beat or 0, text)
        emit = self.rt.emit
        await emit({"type": "speech_state", "state": "SPEECH"})
        words = utterance.split()
        if len(words) > 3:  # rolling caption, replaced by the final transcript below
            await emit({"type": "interim_input_transcription", "text": " ".join(words[:3]) + "…"})
        await self.rt.transcript("client", utterance, gloss=GLOSS.get(utterance, ""))
        await emit({"type": "speech_state", "state": "NON_SPEECH"})
        # Same boundary as the real engine's send_client_content: audited, never sent anywhere.
        assert_zero_pii_outbound(
            utterance, boundary="live_client_content", session_vault=self.rt.ctx.vault
        )
        if not await self.rt.screen_client_text(utterance):
            await emit({"type": "interaction_status", "status": "IDLE"})
            return
        await emit({"type": "interaction_status", "status": "IN_PROGRESS"})
        async with self.lock:
            generation = self.rt.generation
            await self._respond(utterance, started)
            for _ in range(3):
                await self.rt.send_audio(_COACH_FRAME, generation)
            await self.rt.record_usage(*TOKENS_PER_BEAT)
        await self._sync_phase()
        await emit({"type": "interaction_status", "status": "IDLE"})

    def _ttft(self, started: int) -> float:
        return round((time.perf_counter_ns() - started) / 1e6, 2)

    async def _respond(self, text: str, started: int) -> None:
        ctx = self.rt.ctx
        if needs_escalation(text):
            await self._escalate(text, started)
        elif _SIP_CHANGE.search(text):
            await self._readback(text, started)
        elif _FEAR.search(text):
            await self._objection(
                "market fall fear anxious client", "Market fall fear", "CALM", started
            )
        elif _FD.search(text) and not _GOAL.search(text):
            await self._objection(
                "FD hi theek hai objection real return", "FD is enough", "OBJECTION_FD", started
            )
        elif _GOAL.search(text):
            await self._goal(text, started)
        else:
            await self.rt.whisper("", "no_trigger")
        ctx.ui_state.setdefault("spin_stage", "S")

    async def _goal(self, text: str, started: int) -> None:
        ctx = self.rt.ctx
        await run_tool(ctx, "crm_get_client", {"client_id_or_name": ctx.client_id})
        for stage, need in (("P", "Education goal"), ("I", "Fees rise faster than FD")):
            await run_tool(ctx, "update_session_ui", {"spin_stage": stage, "need_found": need})
        await self._think()
        amounts = [a for a in parse_inr_amounts(text) if a >= 10_000]
        years_match = _YEARS.search(text)
        target = amounts[0] if amounts else 1_400_000
        years = float(years_match.group(1)) if years_match else 15.0
        sip = await run_tool(
            ctx,
            "calc_goal_sip",
            {"target_amount_inr": target, "years": years, "expected_cagr_pct": 12.0},
        )
        await run_tool(
            ctx,
            "update_session_ui",
            {
                "spin_stage": "N",
                "need_found": f"₹{fmt_inr(target)} in {years:g} years",
                "active_prompt_card": "N",
            },
        )
        monthly = sip.get("monthly_sip_rounded_inr")
        line = (
            f"Goal layi lagbhag ₹{fmt_inr(monthly)} mahina SIP; factsheet dikhao."
            if monthly
            else "Goal di rakam te saal dobara puchho."
        )
        gloss = f"About ₹{fmt_inr(monthly)} a month SIP for the goal; show the factsheet."
        await self.rt.whisper(line, "stage_stuck", self._ttft(started), gloss if monthly else "")

    async def _objection(self, query: str, label: str, card: str, started: int) -> None:
        ctx = self.rt.ctx
        await run_tool(
            ctx,
            "update_session_ui",
            {"spin_stage": "OBJECTION", "objection_heard": label, "active_prompt_card": card},
        )
        await self._think()
        result = await run_tool(
            ctx, "search_product_playbook", {"query": query, "category": "playbook"}
        )
        lines = {
            "OBJECTION_FD": "FD di izzat karo; tax te mehngai baad asli return dasso.",
            "CALM": "Pehle darr samjho; hauli bolo, abhi koi product nahi.",
        }
        line = lines[card]
        sent = await self.rt.whisper(
            line, "objection_heard", self._ttft(started), GLOSS.get(line, "")
        )
        if sent and result.get("citations"):
            await self.rt.emit(
                {
                    "type": "citation",
                    "citations": result["citations"][:2],
                    "source_engine": result.get("source_engine"),
                }
            )

    async def _escalate(self, text: str, started: int) -> None:
        ctx = self.rt.ctx
        await run_tool(
            ctx,
            "update_session_ui",
            {
                "spin_stage": ctx.ui_state.get("spin_stage", "S"),
                "suitability_flag": "Outside MFD scope (PMS)",
                "active_prompt_card": "ESCALATE",
            },
        )
        if not ctx.escalations:  # the forced-escalation guardrail usually got there first
            await run_tool(
                ctx,
                "escalate_to_branch_head",
                {
                    "client_id": ctx.client_id,
                    "reason": "Client asked for PMS (₹50L ticket).",
                    "product_requested": "PMS",
                },
            )
        line = "PMS branch head nu saunpo; sada scope sirf mutual fund."
        await self.rt.whisper(line, "suitability_mismatch", self._ttft(started), GLOSS[line])

    async def _readback(self, text: str, started: int) -> None:
        ctx = self.rt.ctx
        match = _SIP_CHANGE.search(text)
        assert match is not None
        old, new = (int(g.replace(",", "")) for g in match.groups())
        await run_tool(
            ctx, "update_session_ui", {"spin_stage": "READBACK", "active_prompt_card": "READBACK"}
        )
        await self.rt.emit(
            {"type": "correction", "field": "sip_amount_inr", "old": old, "new": new}
        )
        if ctx.last_sip is not None:
            ctx.last_sip["agreed_sip_inr"] = new
        await self.rt.whisper(
            f"Read-back karo: ₹{fmt_inr(new)} SIP, 5 tarikh, risk dasso.",
            "readback",
            self._ttft(started),
            f"Read back: ₹{fmt_inr(new)} SIP on the 5th; state the risk.",
        )
