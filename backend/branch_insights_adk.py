"""Branch Insights agent built with Google ADK, with an offline deterministic router.

The three typed tools work over the meetings collection (40 seeded synthetic
meetings plus any meeting synced through the CRM webhook).
"""

from __future__ import annotations

import os
from collections import Counter
from datetime import date
from typing import Any

from backend.config import Settings
from backend.crm_store import CrmStore
from backend.knowledge import KnowledgeService, best_snippet
from backend.observability import get_logger

log = get_logger("branch_insights")

AGENT_INSTRUCTION = (
    "You are the Branch Insights analyst for a mutual fund distribution branch in Punjab. "
    "Answer the branch head's question using only your tools. Be brief (max 80 words), cite "
    "numbers from tool output, never invent data, never give investment advice."
)
PLAYBOOK_BY_OBJECTION = {
    "FD is enough": "pb_objection_fd",
    "Market fall fear": "pb_objection_market_fall",
    "Lock-in worry": "pb_objection_lock_in_fees",
    "Fees / commission": "pb_objection_lock_in_fees",
}


class InsightsTools:
    """Typed tool functions over a snapshot of meetings."""

    def __init__(
        self, meetings: list[dict[str, Any]], knowledge: KnowledgeService, as_of: date | None = None
    ) -> None:
        self.meetings = meetings
        self.knowledge = knowledge
        self.as_of = as_of or date.today()

    def get_top_objections(self, limit: int = 5) -> dict[str, Any]:
        """Most frequent client objections across branch meetings.

        Args:
            limit: How many objections to return (1-10).
        """
        counts: Counter[str] = Counter()
        for m in self.meetings:
            counts.update(m.get("objections", []))
        top = counts.most_common(max(1, min(int(limit), 10)))
        return {
            "objections": [{"label": k, "count": v} for k, v in top],
            "meetings_analysed": len(self.meetings),
        }

    def get_due_followups(self, overdue_only: bool = True) -> dict[str, Any]:
        """Follow-ups that are open (and overdue, by default) as of today.

        Args:
            overdue_only: If true, only follow-ups whose due date has passed.
        """
        rows = []
        for m in self.meetings:
            due = m.get("follow_up_due")
            if not due or m.get("follow_up_done"):
                continue
            is_overdue = date.fromisoformat(due) < self.as_of
            if overdue_only and not is_overdue:
                continue
            rows.append(
                {
                    "meeting_id": m.get("meeting_id"),
                    "client_id": m.get("client_id"),
                    "city": m.get("city", ""),
                    "due": due,
                    "overdue": is_overdue,
                }
            )
        rows.sort(key=lambda r: r["due"])
        return {"count": len(rows), "followups": rows[:15], "as_of": self.as_of.isoformat()}

    def get_coaching_playbook(self, objection: str) -> dict[str, Any]:
        """SPIN coaching guidance for one objection, from the grounded playbooks.

        Args:
            objection: The objection label, e.g. "FD is enough" or "Market fall fear".
        """
        doc_id = PLAYBOOK_BY_OBJECTION.get(objection)
        doc = next((d for d in self.knowledge.docs if d.doc_id == doc_id), None)
        if doc is None:
            hits = self.knowledge.index.search(objection, "playbook", 1)
            doc = hits[0][0] if hits else self.knowledge.docs[0]
        return {
            "objection": objection,
            "doc_id": doc.doc_id,
            "title": doc.title,
            "guidance": best_snippet(doc, objection + " step acknowledge reframe", 300),
        }


def route_offline(question: str, tools: InsightsTools) -> tuple[str, list[str]]:
    """Deterministic stand-in for the ADK agent when MOCK_LIVE=1."""
    q = question.lower()
    used: list[str] = []
    parts: list[str] = []
    if any(w in q for w in ("follow", "overdue", "due", "pending")):
        f = tools.get_due_followups()
        used.append("get_due_followups")
        parts.append(f"{f['count']} follow-ups are overdue as of {f['as_of']}.")
    if any(w in q for w in ("handle", "how", "coach", "playbook", "fd", "market")):
        label = "Market fall fear" if "market" in q else "FD is enough"
        p = tools.get_coaching_playbook(label)
        used.append("get_coaching_playbook")
        parts.append(f"For '{label}': {p['guidance']} [{p['doc_id']}]")
    if not parts or any(w in q for w in ("objection", "top", "common")):
        top = tools.get_top_objections(3)
        used.append("get_top_objections")
        listed = ", ".join(f"{o['label']} ({o['count']})" for o in top["objections"])
        parts.insert(0, f"Top objections across {top['meetings_analysed']} meetings: {listed}.")
    return " ".join(parts), used


def build_agent(tools: InsightsTools, settings: Settings) -> Any:
    """Construct the ADK LlmAgent (no network call happens here)."""
    from google.adk.agents import LlmAgent

    return LlmAgent(
        name="branch_insights",
        model=settings.adk_model,
        description="Branch head analytics over synthetic meetings.",
        instruction=AGENT_INSTRUCTION,
        tools=[tools.get_top_objections, tools.get_due_followups, tools.get_coaching_playbook],
    )


async def run_adk(agent: Any, question: str) -> str:  # pragma: no cover - needs Vertex AI
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    runner = InMemoryRunner(agent=agent, app_name="nivesh_vaani")
    session = await runner.session_service.create_session(
        app_name="nivesh_vaani", user_id="branch_head"
    )
    answer = ""
    async for event in runner.run_async(
        user_id="branch_head",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=question)]),
    ):
        if event.is_final_response() and event.content and event.content.parts:
            answer = "".join(p.text or "" for p in event.content.parts)
    return answer


async def answer_question(
    question: str, store: CrmStore, knowledge: KnowledgeService, settings: Settings
) -> dict[str, Any]:
    """Answer a branch-head question and return chart-ready data."""
    tools = InsightsTools(await store.list_meetings(), knowledge)
    engine = "offline_router"
    answer, used = route_offline(question, tools)
    if not settings.mock_live:  # pragma: no cover - needs Vertex AI
        os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", str(settings.use_vertexai).upper())
        if not settings.use_vertexai and settings.gemini_api_key:
            os.environ.setdefault("GOOGLE_API_KEY", settings.gemini_api_key)
        os.environ.setdefault("GOOGLE_CLOUD_PROJECT", settings.gcp_project)
        os.environ.setdefault("GOOGLE_CLOUD_LOCATION", settings.gcp_location)
        try:
            adk_answer = await run_adk(build_agent(tools, settings), question)
            if adk_answer.strip():
                answer, engine, used = adk_answer.strip(), "google_adk", ["adk_agent"]
        except Exception as exc:
            log.warning("ADK agent failed, using offline router: %s", type(exc).__name__)
    return {
        "answer": answer,
        "engine": engine,
        "tools_used": used,
        "chart": tools.get_top_objections(5)["objections"],
        "followups": tools.get_due_followups()["followups"][:8],
        "meetings_analysed": len(tools.meetings),
    }
