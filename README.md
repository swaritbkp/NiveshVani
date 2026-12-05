# Nivesh Vaani · ਨਿਵੇਸ਼ ਵਾਣੀ

Punjabi-first in-ear AI sales coach and CRM automation agent for mutual fund distributors, built on the
Gemini Live API and Google Cloud. Build with Google Gemini hackathon, problem statement PS03.

The distributor wears one earbud. While they talk to a client in Punjabi or Hinglish, Nivesh Vaani listens,
tracks the SPIN stage (Situation, Problem, Implication, Need-payoff) and whispers a cue of 12 words or fewer
only when it matters: a stalled stage, an objection, a suitability mismatch. After the meeting it drafts an
English suitability summary and a Punjabi/Hindi WhatsApp recap, takes spoken corrections ("3,000 nahi 2,500
karo"), and on approval syncs the CRM over a signed webhook. A branch head asks an ADK agent about the week.

> All clients, meetings, schemes and the fund house "Panj Darya" are **synthetic**. Nothing here refers to a
> real company, employer or person. Not investment advice.

## Demo arc (1:50)

Full script with timings and recovery steps: [docs/DEMO_CUE_SHEET.md](docs/DEMO_CUE_SHEET.md).

| Beat | Client says (simulator hotkey) | What happens |
|---|---|---|
| 1 | "15 saal baad 14 lakh chahide ne…" | `crm_get_client` → SPIN P → I → N, `calc_goal_sip` → whisper "≈ ₹3,000/month SIP" (card `FS-EQ-SIP-02`) |
| 2 | "FD hi theek hai…" | barge-in fences the old turn and flushes its audio; `search_product_playbook` cites `PB-OBJ-FD-01` |
| 3 | "PMS vich 50 lakh…" | guardrail forces `escalate_to_branch_head` (card `CMP-ESC-50L-01`), no product pitch |
| 4 | "3,000 di thaan 2,500…" | read-back correction ₹3,000 → ₹2,500, then Tab 2: approve & sync (HMAC ack + ms) |

Press **T** for Ludhiana traffic noise under any beat; hotkeys are ignored while you type in a field.
Without client consent the mic never opens and the coach runs as Silent Quick-Tap cards. The header has
**Reset Demo** (clears demo writes, keeps seed data) and an **Agent Loop** drawer showing
Perceive → Decide → Ground → Whisper → Draft & Gate → Act & Learn with model, VAD and guardrail status.
A subtitle strip shows each line with an English gloss where one is known (scripted beats), and an amber
"Interrupted · Flushed in X ms" badge appears on barge-in.

## Architecture

```
 Browser PWA (3 tabs, AudioWorklet 16 kHz PCM mixer: mic + simulator WAVs)
        │  wss://…/ws/live  (Origin allowlist, per-IP token bucket, 64 KB frame cap, consent gate,
        │                    ?resume_session=<id> restores stage, context and cost after a drop)
        ▼
 Cloud Run: nivesh-vaani  (FastAPI, Python 3.12, uid 10001, us-central1)
  ├─ ws_handler ─ inbound DropOldestQueue(64) ─▶ engine.on_audio
  │     SessionRuntime ─ outbound DropOldestQueue(256) ─ sender task (generation-fenced) ─▶ browser
  │     budget watchdog: 12 min · ₹60/session · ₹1,500/day (IST, ledger in Firestore)
  │     Engine: GeminiLiveEngine (google-genai; Vertex AI or Gemini API) | MockLiveEngine (MOCK_LIVE=1)
  │        live_config: tuned VAD · interim + final transcription · NON_BLOCKING tools · compression
  │        resumption handle · context update on macro phase change (falls back to a prompt card)
  ├─ tools: sanitize → guard (injection, cross-client) → wait_for(2.5 s) → {status, retryable, message}
  │     crm_get_client ─────────── Firestore ⇢ ResilientStore (retry + jitter) ⇢ local JSON, dead-letter log
  │     search_product_playbook ── Vertex AI Search (1.25 s, windowed circuit breaker) ⇢ local BM25
  │     calc_goal_sip (Python maths) · update_session_ui (prompt card ids) · escalate_to_branch_head
  ├─ guardrails.py: input screen → scope (forced 50L+ PMS/AIF/RIA escalation) → tool screen → output screen
  ├─ /api/post-meeting → Gemini text model (highlights) + deterministic numbers, ARN/EUIN, never auto-sent
  ├─ /api/post-meeting/approve → HMAC-SHA256 + timestamp + Idempotency-Key (TTL), SSRF guard, jittered retry
  │        └─▶ /api/mock-crm/webhook (300 s window, rejects future skew, exactly-once write)
  ├─ /api/branch-insights → Google ADK LlmAgent (3 tools) ⇢ offline router
  └─ /healthz · /readyz (real checks) · /metrics (Prometheus or ?format=json) · JSON logs with trace ids
```

The gap register behind this design is in [docs/ARCHITECTURE_AUDIT.md](docs/ARCHITECTURE_AUDIT.md).

## Run it offline (no cloud, no keys)

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
MOCK_LIVE=1 USE_LOCAL_STORE=1 uvicorn backend.main:app --port 8080
# open http://localhost:8080 , pick "Client agrees", press 1-4 and T
```

Gates:

```bash
ruff check . && ruff format --check .                    # includes McCabe C901 ≤ 10
MOCK_LIVE=1 USE_LOCAL_STORE=1 pytest --cov=backend --cov-report=term-missing
python scripts/run_eval_suite.py --offline               # 14 scenarios
python scripts/ui_smoke.py --base-url http://127.0.0.1:8080   # with the server above running
```

## Go live on Google Cloud (us-central1)

```bash
python scripts/gcp_up.py setup --project YOUR_PROJECT_ID     # auth, APIs, Firestore, secret, SA, seed data + Vertex AI Search
python scripts/generate_sim_audio.py                         # male Punjabi Cloud TTS client voice (Chirp 3 HD, Wavenet fallback)
python scripts/gcp_up.py deploy --project YOUR_PROJECT_ID    # deploy, one smoke test, one live eval (remote-safe scenarios), exit
```

`deploy` runs exactly this (WebSockets need HTTP/1.1, long timeouts and sticky sessions):

```bash
gcloud run deploy nivesh-vaani --source . --region=us-central1 \
  --service-account=nivesh-vaani-run@PROJECT.iam.gserviceaccount.com --allow-unauthenticated \
  --timeout=3600 --session-affinity --concurrency=200 --no-use-http2 \
  --min-instances=0 --max-instances=3 --cpu=1 --memory=1Gi \
  --set-env-vars=MOCK_LIVE=0,USE_LOCAL_STORE=0,GOOGLE_CLOUD_PROJECT=PROJECT,GOOGLE_CLOUD_LOCATION=us-central1,... \
  --set-secrets=WEBHOOK_SECRET=nivesh-webhook-secret:latest
```

then sets `ALLOWED_ORIGINS` and `SELF_BASE_URL` to the service URL, runs `scripts/smoke_test_live.py` and
`scripts/run_eval_suite.py --base-url <URL>` once (reports in `build/eval_history/`) and exits.
`--loop-minutes N` re-runs the eval, capped at `--max-loops 3` so a forgotten run can't drain credits.
`--location` (or `GCP_LOCATION`) picks `us-central1` (default), `asia-south1` or `us`.

**Model names are configuration, not facts.** `GEMINI_LIVE_MODEL=gemini-3.8-live`, voice `Despina`,
`GEMINI_TEXT_MODEL=gemini-3.8-flash` and the `pa-IN-Chirp3-HD-Achird` TTS voice were not verified against a live
project while building. `smoke_test_live.py` is the first thing to run; if a name is rejected, change the env var (or
`--live-model`) and redeploy. No code change needed.

## Feature matrix

"Verified" means a test or the offline eval proves it in this repo. Anything that needs a real Gemini
Live session is marked unverified until `smoke_test_live.py` passes on Cloud Run.

| Feature | Where | Status |
|---|---|---|
| SPIN stage tracking, ≤12-word whispers, numbered prompt cards | `prompt_cards.py`, `tools.py` | Verified offline |
| Goal SIP maths in Python, never in the model | `tools.calc_goal_sip` | Verified offline |
| Barge-in: generation fencing + queue flush, `barge_in_flush_ms` | `session.py`, `audio_pipeline.py` | Verified offline |
| Bounded audio queues with drop-oldest and a drop metric | `audio_pipeline.py` | Verified offline |
| Session resumption (stage, context, cost; 2 h TTL, client-bound) | `resumption.py` | Verified offline |
| Tool timeout, sanitised args, structured replies | `tools.py` | Verified offline |
| Vertex AI Search breaker + BM25 fallback < 1.5 s | `knowledge.py` | Verified offline (simulated timeout) |
| Firestore write retry, jitter, local fallback, dead-letter log | `crm_store.py` | Verified offline (simulated outage) |
| Signed webhook: HMAC, 300 s window, future-skew reject, idempotency TTL | `mock_crm_webhook.py` | Verified offline |
| Guardrails: injection, SEBI wording, 50L+ escalation, cross-client, DPDP | `guardrails.py`, `session.py` | Verified offline |
| Spend caps: per session, global, daily IST ledger | `budget.py`, `resumption.py` | Verified offline |
| Gemini Live on Vertex AI (`gemini-3.8-live`, voice Despina) | `live_engine.py` | **Unverified** until tonight's smoke test |
| Tuned VAD on noisy Punjabi audio, real TTFT | `live_config.py` | **Unverified**: needs the live eval |
| `send_context_update` | `live_engine.py` | **Unverified**: undocumented, falls back to a prompt card |
| ADK branch insights with Gemini | `branch_insights_adk.py` | Unverified live; offline router verified |

## Native Live API features (all env-switchable)

- **Dual endpoint:** Vertex AI by default (`USE_VERTEXAI=true`, `gemini-3.8-live`, voice Despina, GCP credits).
  `USE_VERTEXAI=false` + `GEMINI_API_KEY` runs the same code on the Gemini API for local latency benchmarks;
  set `GEMINI_LIVE_MODEL` to a Live model your key can use. Cloud Run always deploys on Vertex AI and never
  receives the key.
- **Tunable VAD:** LOW start/end sensitivity, 200 ms prefix, 800 ms silence for noisy shop counters
  (`LIVE_ENABLE_VAD_TUNING`, `VAD_*`). `GEMINI_LIVE_LANGUAGE` is empty by default because native-audio
  models reject `speech_config.language_code`; the model detects Punjabi and Hinglish itself.
- **Live UI signals:** speech state drives a Listening / Speech detected / Processing pill, interim input
  transcription shows as a rolling muted caption, barge-in and interaction status reach the action log.
- **Context updates:** fire only on macro phase changes (discovery → objection coaching → read-back). The
  SDK call is undocumented, so a rejection falls back to a prompt card and bumps
  `context_update_fallback_total`. Smaller SPIN steps append a prompt card.
- **Async tools:** NON_BLOCKING declarations; `scheduling` (WHEN_IDLE, or INTERRUPT for suitability warnings
  and escalations) goes inside the function response, as the docs specify, with the same
  `{status, retryable, message}` contract.
- **Fail-safe connect:** if the handshake rejects an optional field, a `live_config_fallback` warning is
  logged and the session reconnects once with a minimal config. `enable_affective_dialog` and proactive
  audio are never set.

## Security, guardrails and observability

| Area | Control |
|---|---|
| Transport | Strict CSP (no inline script), `nosniff`, `DENY` framing, referrer policy, `Permissions-Policy: microphone=(self)`, `no-store` on `/api/*`, WebSocket Origin allowlist |
| Abuse | Per-IP token buckets (oldest key evicted, not all), 64 KB audio and 4 KB control frame caps, strict Pydantic v2 models |
| Spend | 12 min and ₹60 per session, global cap, `MAX_DAILY_COST_INR` (₹1,500) per IST day; `/readyz` turns 503 when the day is spent |
| Webhook | HMAC-SHA256 over `timestamp.body`, 300 s window, future timestamps rejected (5 s skew), `Idempotency-Key` with 24 h TTL, SSRF allowlist, full-jitter retry, dead-letter log |
| Guardrails | `guardrails.py` is the local counterpart of Model Armor: input (injection, exfiltration), scope (forced escalation for 50L+ PMS/AIF/RIA), tool call (sanitised args, cross-client isolation), output (assured-return wording), summary (ARN/EUIN, execution not advice) |
| Privacy | DPDP consent gate, no raw audio stored, declined consent rejects audio frames, PII scrubbed from logs |
| Container | Multi-stage `python:3.12-slim`, non-root uid 10001, `.dockerignore` and `.gcloudignore`, graceful SIGTERM saves resumption state |
| Logs | One JSON object per line: `severity`, `message`, `trace_id`, `request_id`, `session_id`, `turn_id`, `component`, `event_type`, `latency_ms` |
| Metrics | `active_ws_sessions`, `whisper_ttft_ms`, `tool_latency_ms`, `barge_in_flush_ms` (p50/p95), `audio_frames_dropped_total{direction,reason}`, `tool_errors_total`, `guardrail_triggers_total`, `webhook_replay_rejected_total`, `webhook_retries_total`, `crm_store_fallback_total`, `circuit_breaker_open_total`, `session_resumptions_total`, `knowledge_backend_hits`, `tokens_total`, `estimated_cost_inr_total`; `METRICS_TOKEN` requires a bearer token |

## Evaluation

EVAL_TABLE_PLACEHOLDER

## Repository map

```
backend/        FastAPI app, engines, tools, guardrails, security, observability (each module ≤ 280 lines)
frontend/       PWA: index.html, styles.css, js/, worklets/pcm-mixer.js, sim/*.wav, sw.js
data/           synthetic clients.json, meetings.json, knowledge_docs/*.md (seed 42)
scripts/        gcp_up.py, smoke_test_live.py, generate_sim_audio.py, seed_gcp.py, run_eval_suite.py, ui_smoke.py
tests/          unit, API, WebSocket, security, webhook, ADK, fallback, live-engine fakes, hardening
docs/           ARCHITECTURE_AUDIT.md, DEMO_CUE_SHEET.md, LINKEDIN_POSTS.md (drafts)
```

## Roadmap (honest)

- **Memory Bank:** Vertex AI Agent Engine Memory Bank for per-client memory across meetings (today: Firestore
  records only).
- **Model Armor:** `backend/guardrails.py` is a local four-stage counterpart (input, tool call, output,
  summary). Swapping it for Model Armor templates is the next step; it is a paid service, so it is off today.
- **Practice Mode:** a role-play client so new distributors can rehearse SPIN with scored feedback.
- Rate limits are per instance. The daily spend ledger lives in Firestore, so it survives restarts, but two
  instances can each spend up to the cap between writes. A shared limiter (Memorystore) closes that gap.
- Session resumption is best effort: Cloud Run session affinity is not guaranteed, so state is kept in
  Firestore and restored on whichever instance takes the reconnect.
- A real CRM connector behind the same signed webhook.

## License

MIT. See [LICENSE](LICENSE).
