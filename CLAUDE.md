# CLAUDE.md · working notes for agents in this repo

## PERMANENT WORKFLOW RULE

**Automatic Markdown Handoff Rule:** After every run, you MUST write the complete run report to
`docs/HANDOFF_REPORT.md` AND paste the full report in clean Markdown format directly in your final
chat response without waiting to be asked.

Nivesh Vaani: Punjabi-first in-ear SPIN coach for mutual fund distributors. One Cloud Run service
(`nivesh-vaani`, us-central1) = FastAPI backend + static PWA. See README.md for the product story.

## Commands

```bash
pip install -r requirements-dev.txt
MOCK_LIVE=1 USE_LOCAL_STORE=1 uvicorn backend.main:app --port 8080 --reload   # offline dev server
ruff check . && ruff format --check .                                          # lint gate (zero errors)
MOCK_LIVE=1 USE_LOCAL_STORE=1 pytest --cov=backend --cov-report=term-missing   # tests, keep ≥ 85%
python scripts/run_eval_suite.py --offline                                     # must stay 24/24
python scripts/run_eval_suite.py --base-url https://<service-url>              # live eval
python scripts/smoke_test_live.py [--audio]                                    # endpoint/model/flags/fallback report
python scripts/generate_sim_audio.py [--offline]                               # simulator WAVs (16 kHz mono)
python scripts/seed_gcp.py [--dry-run|--create-datastore]                      # Firestore + Vertex AI Search
python scripts/gcp_up.py setup|deploy --project P [--location us-central1]      # bring-up + deploy (runs once)
```

## Cloud Run deploy flags (do not drop any)

`--region=us-central1 --timeout=3600 --session-affinity --concurrency=200 --no-use-http2
--min-instances=0 --max-instances=3 --set-secrets=WEBHOOK_SECRET=nivesh-webhook-secret:latest`.
WebSockets need HTTP/1.1 (`--no-use-http2`), long request timeouts and sticky sessions for resumption.
After deploy set `ALLOWED_ORIGINS` and `SELF_BASE_URL` to the service URL (gcp_up.py does this).

## Layout and boundaries

- `backend/config.py` is the only place that reads env vars (`get_settings()`, lru-cached; tests call
  `get_settings.cache_clear()`).
- Engines implement the `Engine` protocol in `session.py`: `GeminiLiveEngine` (google-genai, Vertex AI) and
  `MockLiveEngine` (deterministic, MOCK_LIVE=1). `ws_handler.py` owns the socket, consent and budget watchdog.
- Tools live in `tools.py` and always run through `run_tool()` (injection screen on args, telemetry event,
  metrics). Add a tool = function + `TOOLS` entry + `FUNCTION_DECLARATIONS` entry + test.
- Every number shown to a client comes from structured fields or `goal_sip()`, never from model text.
- Guardrails (`guardrails.py`) screen client text, tool args and coach output. Keep new rules there.
- External calls have a local fallback: Firestore ⇢ `LocalJsonStore`, Vertex AI Search ⇢ BM25 within
  `SEARCH_SLA_S`, ADK ⇢ offline router, Gemini text ⇢ deterministic highlights.

## Gemini Live config rules

`backend/live_config.py` builds the config and client (Vertex AI by default, Gemini API when
`USE_VERTEXAI=false`). AUDIO modality, input + output transcription, tuned automatic activity detection,
context-window compression and session resumption are on. **Never set `enable_affective_dialog` or
proactivity.** Every optional field has a kill switch (`LIVE_ENABLE_VAD_TUNING`, `LIVE_ENABLE_CONTEXT_UPDATES`,
`LIVE_ENABLE_NON_BLOCKING_TOOLS`, `LIVE_CUSTOM_VOCABULARY`, empty `GEMINI_LIVE_LANGUAGE` / `GEMINI_THINKING_LEVEL`)
and `open_live_session` retries once with a minimal config on a rejection. `send_context_update` runs only on
macro phase changes (`prompt_cards.MACRO_PHASES`); other stages append a prompt card with `send_client_content`.
Whispers: ≤ 12 words, only on the triggers in `prompt_cards.WHISPER_TRIGGERS`.

Model and voice names (`gemini-3.8-live`, `Despina`, `gemini-3.8-flash`, `pa-IN-Chirp3-HD-Achird`) are env-configurable
and were **not verified** against a live project when written. Run `smoke_test_live.py` before trusting them.
Input transcription gets `custom_vocabulary` (domain terms) only when the SDK has the field and
`LIVE_CUSTOM_VOCABULARY=1`. Every tool response carries `status` (ok/no_results/error), `retryable` and `message`.
`gcp_up.py deploy` runs once by default; looping is capped by `--max-loops` (3) to protect credits.

## Non-negotiables

- Synthetic data only (seed 42, fund house "Panj Darya"). No real company, employer or person.
- Never commit `.env`, keys, service-account JSON or tokens. `WEBHOOK_SECRET` lives in Secret Manager.
- No raw audio persisted anywhere. Declined consent = no audio frames accepted.
- WhatsApp recaps are drafts; nothing is auto-sent. CRM writes only after explicit approval.
- Python modules ≤ 280 lines, full type hints, concise docstrings, conventional commits.
- Frontend: no inline scripts or styles (CSP), DOM writes via `textContent`, keyboard reachable, aria-live
  on whisper, captions and action log.
- Moment Canvas (`backend/canvas_cards.py`, `frontend/js/canvas.js`): cards are built from tool payloads with
  zero extra LLM calls; rehydrated names go only to the browser WebSocket and local session state. The
  Client View renders `client_safe_view` only. No personal, employer or bank names in prompts or client views.
