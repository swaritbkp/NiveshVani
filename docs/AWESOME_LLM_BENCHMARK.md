# awesome-llm-apps benchmark (Phase 0)

Read on 5 Dec 2026 in a cloud browser (the public GitHub pages of
`Shubhamsaboo/awesome-llm-apps`, main branch). An automated fetcher was refused by the
site's robots rules, so every line below comes from pages opened in the browser:

| Page read | What it showed |
|---|---|
| `ai_agent_framework_crash_course/google_adk_crash_course` (README) | 9 tutorials: structured output with Pydantic schemas (3.x), function/MCP tools (4.x), session memory (5.x), lifecycle/LLM/tool callbacks (6.x), plugins for error handling and logging (7), coordinator with Research → Summarize → Critique (8), Sequential (Draft → Critique → Improve), Loop (explicit stop: max iterations or an exit tool) and Parallel agents (9) |
| `voice_ai_agents/insurance_claim_live_agent_team` (README) | Gemini Live front agent + ADK background graph (normalization, classification, validation, packet generation); tools run without blocking the conversation, urgent results interrupt, others arrive when idle; the graph re-runs after finalized turns and caches by claim revision; mock records; unknown or mismatched cases route to human review; models env-configurable |
| `voice_ai_agents/customer_support_voice_agent` (README) | Doc processor agent → TTS agent; Firecrawl + Qdrant Cloud + OpenAI TTS; Streamlit UI |
| `advanced_ai_agents/multi_agent_apps/agent_teams/ai_finance_agent_team` (`finance_agent_team.py`, 45 lines) | Agno `Team` of a web agent and a finance agent (YFinance), SQLite history added to every context, `debug_mode=True`, served through AgentOS |

The code of the ADK tutorials and the insurance team was not opened, only their READMEs;
claims below are limited to what those pages state.

## Top 4 patterns adopted now

1. **Live front agent, deterministic background team (insurance claim team).** The talk
   loop never waits on the specialists. Nivesh Vaani already keeps `/ws/live` on
   deterministic tools; this run adds the three specialists in `backend/adk_specialists.py`
   only on the post-meeting and Branch Insights paths, cached per record revision.
2. **Typed state contracts between specialists (ADK 3.x structured output).** Every
   specialist reads and writes a strict Pydantic v2 model (`extra="forbid"`); the offline
   mock and the ADK path return the same model, so evals cover both.
3. **Draft → Critique → Improve with an explicit stop (ADK 9.1 / 9.2).** The fairness critic
   revises the recap at most twice and then stops with its findings recorded
   (`revisions_made`), never an open loop. The verifier is pure maths, so it cannot drift.
4. **Escalate the unknown, don't guess (insurance team routing; ADK plugins for errors).**
   A specialist that fails or times out returns a typed "needs human review" verdict
   instead of raising; the badge shows it, and nothing is sent to the client.

## Patterns rejected

| Pattern | Seen in | Why not here |
|---|---|---|
| Full conversation history added to every agent context | finance team (`add_history_to_context`) | Context bloat and PII spread; specialists get only CLIENT_REF-tokenised, field-scoped inputs |
| A second agent framework (Agno, AgentOS, Streamlit) | finance team, voice support agent | Extra runtime deps and image weight; FastAPI + ADK already cover it |
| Hosted vector DB, crawler and third-party TTS | voice support agent (Qdrant Cloud, Firecrawl, OpenAI TTS) | New paid services and outbound data; the 26-doc corpus is local, Vertex AI Search stays optional |
| LLM-in-the-loop on the live voice path (sketch/image models, avatar video) | insurance team | Adds seconds of latency and cost to a coaching whisper that must land inside a pause |
| Parallel fan-out of LLM agents per turn | ADK 9.3 | Multiplies spend against the ₹60 session cap; our specialists run once, after the meeting |
| `debug_mode=True` and SQLite stores in the request path | finance team | Logs raw prompts; not suitable for client data |
