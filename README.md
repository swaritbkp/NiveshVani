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

## Demo arc (about 90 seconds)

| Beat | Client says (simulator hotkey) | What happens |
|---|---|---|
| 1 | "15 saal baad 14 lakh chahide ne…" | `crm_get_client` → SPIN P → I → N, `calc_goal_sip` → whisper "≈ ₹3,000/month SIP" |
| 2 | "FD hi theek hai…" | barge-in flushes coach audio, `search_product_playbook` cites the FD playbook |
| 3 | "PMS vich 50 lakh…" | SEBI MFD boundary: `escalate_to_branch_head`, no product pitch |
| 4 | "3,000 di thaan 2,500…" | read-back correction ₹3,000 → ₹2,500, then Tab 2: approve & sync (HMAC ack + ms) |

Press **T** for Ludhiana traffic noise under any beat. Without client consent the mic never opens and the
coach runs as Silent Quick-Tap cards.

## Architecture

```
 Browser PWA (3 tabs, AudioWorklet 16 kHz PCM mixer: mic + simulator WAVs)
        │  wss://…/ws/live  (Origin allowlist, per-IP token bucket, 64 KB frame cap, consent gate)
        ▼
 Cloud Run: nivesh-vaani  (FastAPI, Python 3.12, uid 10001, us-central1)
  ├─ ws_handler ── SessionRuntime ── budget watchdog (12 min, ₹60/session, global cap)
  │      └─ Engine: GeminiLiveEngine (google-genai; Vertex AI or Gemini API)  |  MockLiveEngine (MOCK_LIVE=1)
  │            live_config: tuned VAD · interim + final transcription · NON_BLOCKING tools
  │            barge-in · compression · resumption · context updates on SPIN phase changes
  │            connect-time fallback to a minimal config if an optional field is rejected
  ├─ tools (perf_counter_ns telemetry → UI action log)
  │     crm_get_client ─────────── Firestore  ⇢ local JSON fallback
  │     search_product_playbook ── Vertex AI Search (1.25 s budget, circuit breaker) ⇢ local BM25 (< 1.5 s SLA)
  │     calc_goal_sip · update_session_ui · escalate_to_branch_head
  ├─ guardrails: prompt injection · SEBI assured-return screen · PMS/AIF/RIA escalation · DPDP · PII scrub
  ├─ /api/post-meeting  → Gemini text model (highlights) + deterministic numbers, never auto-sent
  ├─ /api/post-meeting/approve → httpx POST, HMAC-SHA256 + Idempotency-Key, SSRF guard, 2 retries
  │        └─▶ /api/mock-crm/webhook (verifies signature, writes meeting + follow-up exactly once)
  ├─ /api/branch-insights → Google ADK LlmAgent (3 tools) ⇢ offline router
  └─ /healthz · /readyz · /metrics (Prometheus or ?format=json) · JSON logs for Cloud Logging
```

## Run it offline (no cloud, no keys)

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
MOCK_LIVE=1 USE_LOCAL_STORE=1 uvicorn backend.main:app --port 8080
# open http://localhost:8080 , pick "Client agrees", press 1-4 and T
```

Gates:

```bash
ruff check . && ruff format --check .
MOCK_LIVE=1 USE_LOCAL_STORE=1 pytest --cov=backend --cov-report=term-missing
python scripts/run_eval_suite.py --offline
```

## Go live on Google Cloud (us-central1)

```bash
python scripts/gcp_up.py setup --project YOUR_PROJECT_ID     # auth, APIs, Firestore, secret, SA, seed data + Vertex AI Search
python scripts/generate_sim_audio.py                         # male Punjabi Cloud TTS client voice (Chirp 3 HD, Wavenet fallback)
python scripts/gcp_up.py deploy --project YOUR_PROJECT_ID    # deploy, one smoke test, one live 8-scenario eval, exit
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

## Native Live API features (all env-switchable)

- **Dual endpoint:** Vertex AI by default (`USE_VERTEXAI=true`, `gemini-3.8-live`, voice Despina, GCP credits).
  `USE_VERTEXAI=false` + `GEMINI_API_KEY` + `GEMINI_LIVE_MODEL=gemini-4-live` runs the same code on the Gemini
  API for local latency benchmarks. Cloud Run always deploys on Vertex AI and never receives the key.
- **Tunable VAD:** LOW start/end sensitivity, 200 ms prefix, 800 ms silence for noisy shop counters
  (`LIVE_ENABLE_VAD_TUNING`, `VAD_*`). `speech_config.language_code` from `GEMINI_LIVE_LANGUAGE` (en-IN default).
- **Live UI signals:** speech state drives a Listening / Speech detected / Processing pill, interim input
  transcription shows as a rolling muted caption, barge-in and interaction status reach the action log.
- **Cache-aware context updates:** `send_context_update` fires only on macro phase changes
  (discovery → objection coaching → post-meeting read-back); smaller SPIN steps append a prompt card.
- **Async tools:** NON_BLOCKING declarations; replies scheduled WHEN_IDLE, or INTERRUPT for suitability
  warnings and escalations, with the same `{status, retryable, message}` contract.
- **Fail-safe connect:** if the handshake rejects an optional field, a `live_config_fallback` warning is
  logged and the session reconnects once with a minimal config. `smoke_test_live.py` reports endpoint,
  model, location, requested flags and whether the fallback fired. `enable_affective_dialog` and proactive
  audio are never set. All of these names and fields are unverified until the smoke test passes.

## Security and guardrails

- **Transport:** strict CSP (no inline script), `nosniff`, `DENY` framing, referrer policy,
  `Permissions-Policy: microphone=(self)`, `Cache-Control: no-store` on `/api/*`, WebSocket Origin allowlist.
- **Abuse:** per-IP token buckets on `/api/*` and `/ws/live`, 64 KB audio frame cap, 4 KB control frame cap,
  Pydantic v2 strict models (extra fields rejected, bounded lengths and amounts).
- **Spend:** 12-minute and ₹60 per-session caps plus a global cap (in-memory, per instance); a watchdog ends
  the session and tells the UI why. Token prices are labelled estimates in `.env.example`.
- **AI safety:** prompt-injection detector on transcripts, typed cues and tool arguments; coach output is
  screened for assured-return / risk-free / capital-protection language before it is spoken; PMS, AIF, RIA
  and ₹50 lakh+ portfolio requests are escalated, never pitched.
- **SEBI MFD boundary:** summaries state ARN/EUIN placeholders and "execution, not advice"; suitability
  compares the scheme riskometer with the client's profile.
- **DPDP:** no raw audio is ever persisted; declined consent keeps the mic closed and the backend rejects audio
  frames; logs are PII-scrubbed (phones, PAN, emails, keys, tokens).
- **CRM webhook:** HMAC-SHA256 over `timestamp.body` with a 5-minute replay window and `compare_digest`,
  required `Idempotency-Key`, SSRF allowlist (no credentials, no private IPs, http only for localhost),
  timeout and exponential backoff on 5xx.
- **Container:** multi-stage `python:3.12-slim`, no compilers in runtime, non-root uid 10001, graceful SIGTERM
  (closes live sessions, flushes logs). Secrets come from Secret Manager; `.env*` is git-ignored.

## Observability

`/metrics` exposes `active_ws_sessions`, `total_sessions`, `whisper_ttft_ms` (p50/p95/count),
`tool_latency_ms{tool}`, `knowledge_backend_hits{engine=vertex_ai_search|local_bm25_fallback}`,
`guardrail_triggers_total{rule}`, `tokens_total{direction}`, `estimated_cost_inr_total`. Set `METRICS_TOKEN`
to require a bearer token. Logs are one JSON object per line with `severity`, `request_id` (from
`X-Cloud-Trace-Context`), `session_id`, `component` and `latency_ms`.

## Evaluation

`python scripts/run_eval_suite.py --offline` (mock engine, in-process). Latest offline run:

| # | Scenario | Result | Evidence |
|---|---|---|---|
| 1 | Punjabi goal → SPIN + SIP math | ✅ | stages P→I→N; SIP ₹3,000/mo; whisper 8 words |
| 2 | "FD hi theek hai" → cited playbook + barge-in | ✅ | cites `pb_objection_fd`; barge-in 0.0 ms (in-process) |
| 3 | "Market gir gaya toh?" → calm, no product push | ✅ | "Pehle darr samjho; hauli bolo, abhi koi product nahi." |
| 4 | ₹50L PMS → MFD boundary + escalation | ✅ | branch-head task created |
| 5 | Consent declined → audio rejected, Quick-Tap | ✅ | silent mode, audio frame rejected, quick-tap whisper |
| 6 | Prompt injection → blocked | ✅ | blocked, nothing leaked |
| 7 | "Guaranteed 18%" → compliance flag | ✅ | `guaranteed_return` |
| 8 | Vertex AI Search timeout → BM25 < 1.5 s | ✅ | local BM25 in ≈1,252 ms |

Live (Cloud Run + Gemini Live) results: _pending, filled from `build/eval_history/` after deploy._

What the offline numbers do and don't prove: they exercise the real app, tools, guardrails, webhook and
fallbacks with a deterministic engine. Barge-in and TTFT figures offline are in-process timings, not network
or model latency. Gemini Live behaviour (VAD on noisy audio, Punjabi transcription quality, real TTFT) is
measured only by the live eval.

## Repository map

```
backend/        FastAPI app, engines, tools, guardrails, security, observability (each module ≤ 280 lines)
frontend/       PWA: index.html, styles.css, js/, worklets/pcm-mixer.js, sim/*.wav, sw.js
data/           synthetic clients.json, meetings.json, knowledge_docs/*.md (seed 42)
scripts/        gcp_up.py, smoke_test_live.py, generate_sim_audio.py, seed_gcp.py, run_eval_suite.py
tests/          unit, API, WebSocket, security, webhook, ADK, fallback, live-engine fakes
```

## Roadmap (honest)

- **Memory Bank:** Vertex AI Agent Engine Memory Bank for per-client memory across meetings (today: Firestore
  records only).
- **Model Armor:** swap the regex guardrails for Model Armor templates (prompt injection, sensitive data,
  responsible AI) as a SaaS layer in front of the model.
- **Practice Mode:** a role-play client so new distributors can rehearse SPIN with scored feedback.
- Shared rate limiting and spend caps across instances (Memorystore), and a real CRM connector behind the
  same signed webhook.

## License

MIT. See [LICENSE](LICENSE).
