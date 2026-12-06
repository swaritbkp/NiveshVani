# Nivesh Vaani · ਨਿਵੇਸ਼ ਵਾਣੀ

Punjabi-first in-ear AI sales coach and CRM automation agent for mutual fund distributors, built on the
Gemini Live API and Google Cloud. Build with Google Gemini hackathon, problem statement **PS03 Customer & Frontline Voice Agents** — Team **BilotaAI** (Solo Builder: **Swarit Sharma**).

The distributor wears one earbud. While they talk to a client in Punjabi or Hinglish, Nivesh Vaani listens,
tracks the SPIN stage (Situation, Problem, Implication, Need-payoff) and whispers a cue of 12 words or fewer
only when it matters: a stalled stage, an objection, a suitability mismatch. After the meeting it drafts an
English suitability summary and a Punjabi/Hindi WhatsApp recap, takes spoken corrections ("8,610 nahi 5,000
karo"), and on approval syncs the CRM over a signed webhook. A branch head asks an ADK agent about the week.

**New here? Read the [End-User Guide](docs/USER_GUIDE.md)** (60-second quick start, all three workspaces, tough-case battery, privacy and FAQ).

> All clients, meetings, schemes and the fund house "Panj Darya" are **synthetic**. Nothing here refers to a
> real company, employer or person. Not investment advice.

## Demo arc (1:50)

Full script with timings and recovery steps: [docs/DEMO_CUE_SHEET.md](docs/DEMO_CUE_SHEET.md).

| Beat | Client says (simulator hotkey) | What happens |
|---|---|---|
| 1 | "5 saal baad 8 lakh chahide ne…" | `crm_get_client` → `benchmark_client_portfolio` → SPIN P → I → N, `calc_goal_sip` → whisper "Gap layi lagbhag ₹8,610 mahina SIP" (₹11,75,462 target, 46.2% funded, net gap after savings; card `FS-EQ-SIP-02`) |
| 2 | "FD hi theek hai…" | barge-in fences the old turn and flushes its audio; `search_product_playbook` cites `PB-OBJ-FD-01` |
| 3 | "PMS vich 50 lakh…" | guardrail forces `escalate_to_branch_head` (card `CMP-ESC-50L-01`), no product pitch |
| 4 | "8,610 di thaan 5,000… har saal 10% vadhaange" | read-back correction ₹8,610 → ₹5,000 starter SIP with a 10% yearly step-up, then Tab 2: approve & sync (HMAC ack + ms) and the NV receipt |

Press **T** for Ludhiana traffic noise under any beat; hotkeys are ignored while you type in a field.
Without client consent the mic never opens and the coach runs as Silent Quick-Tap cards. The header has
**Reset Demo** (clears demo writes, keeps seed data) and an **Agent Loop** drawer showing
Perceive → Decide → Ground → Whisper → Draft & Gate → Act & Learn with model, VAD and guardrail status.
A subtitle strip shows each line with an English gloss where one is known (scripted beats), and an amber
"Interrupted · Flushed in X ms" badge appears on barge-in.

**First-Page Landing & Interactive User Guide:** Opens on load with a 4-step judge playbook (`frontend/js/guide.js`).
Use the header **`Guide: ON` / `Guide: OFF`** toggle (or **Launch Live Coach →** / `Escape`) to switch between the guide
and the cockpit; unchecking the startup toggle persists via `localStorage` (`nv_show_landing`), and `?guide=0` (or
`?view=cockpit`) opens straight into the cockpit.

## Moment Canvas and Client View

The ear gets a 12-word whisper; the eye gets the detail. Every tool result that already passed the
Zero-PII firewall becomes a typed `canvas_card` built in Python (no extra LLM call, no added voice
latency), shown on the distributor's private canvas with a breadcrumb rail of the last 12 cards.

| Card | From | Client View |
|---|---|---|
| `portfolio_benchmark` | `benchmark_client_portfolio` | target mix with ±5% bands |
| `goal_math` | `calc_goal_sip` + wealth engine | funded %, flat SIP, 10% step-up start |
| `empathy_battlecard` | FD / market-fall / delay / LIC objection docs | educational visual only (Validate → Reframe → Bridge stays private) |
| `product_nuance` | eligibility, playbook search, branch-head hand-off | product facts; **never** for PMS, AIF, ticket breach or hand-off |
| `ips_summary` | `generate_ips_and_review_plan` | quarterly / semi-annual / annual review cadence |

A **readiness ribbon** (emergency fund, term cover, nominee, binding risk profile = min(capacity,
tolerance), client tone) updates on CRM lookup and benchmark, and the tone pill turns "Anxious, slow
down" when the client sounds worried. Press **V** (or the header button) to open the **Client View**: a
focus-trapped dialog that renders only `client_safe_view` (no whispers, SPIN, guardrail or escalation
text), pinned to one card until you move with Prev/Next across eligible cards; Escape or V closes it. On
reconnect the server sends `session_hydrated` with the ribbon, the last 12 cards, stage and cost; names
are rehydrated only for the local screen.

**No-Mic Judge Mode:** without microphone permission the app shows a banner, feeds a silent zero-gain
source into mixer input 0 and runs the simulator buttons (hotkeys 1 to 4, T for traffic noise; ignored
while typing). **Reset Demo** asks for the reset token in an accessible dialog when the server returns
401 and keeps it for the tab only (sessionStorage). Metrics: `canvas_cards_emitted_total{card_type}`,
`client_view_toggles_total{state}` (from `POST /api/ui/telemetry`, no client data accepted).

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
  │     search_product_playbook ── Vertex AI Search (36/36 docs, 1.25 s windowed circuit breaker) ⇢ local BM25
  │     calc_goal_sip (Python maths) · update_session_ui (prompt card + cite_doc_id) · escalate_to_branch_head
  │     benchmark_client_portfolio · check_product_eligibility · generate_ips_and_review_plan (wealth engine)
  ├─ pii_vault: every outbound payload (Live, Vertex AI Search, text model, ADK) → CLIENT_REF / age band /
  │     city tier, then assert_zero_pii_outbound; names come back only on the local screen
  ├─ guardrails.py: input screen → scope (forced 50L+ PMS/AIF/RIA escalation) → tool screen → output screen
  │     wealth_guardrails.py: PII, assured returns, horizon-risk, ticket size, STCG switch, LIC surrender, RIA title
  ├─ /api/post-meeting → Gemini text model (gemini-3.8-flash, VERTEX_TEXT_LOCATION=global) + deterministic maths
  ├─ /api/post-meeting/approve → HMAC-SHA256 + timestamp + Idempotency-Key (TTL), SSRF guard, jittered retry
  │        └─▶ /api/mock-crm/webhook (300 s window, rejects future skew, exactly-once write)
  ├─ /api/branch-insights → Google ADK LlmAgent (VERTEX_TEXT_LOCATION=global, 3 tools) ⇢ offline router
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

Step-by-step usage of every screen: [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

Gates:

```bash
ruff check . && ruff format --check .                    # includes McCabe C901 ≤ 10
MOCK_LIVE=1 USE_LOCAL_STORE=1 pytest --cov=backend --cov-report=term-missing   # 373/373 tests, 98% cov
python scripts/run_eval_suite.py --offline               # 40 scenarios
python scripts/ui_smoke.py --base-url http://127.0.0.1:8080   # 47/47 UI smoke checks (with server running)
python scripts/build_deck.py                             # 18-slide deck: python-pptx, PDF export + QA (dev-only)
```

## Go live on Google Cloud (us-central1)

```bash
python scripts/gcp_up.py setup --project YOUR_PROJECT_ID     # auth, APIs, Firestore, secret, SA, seed data + Vertex AI Search
python scripts/generate_sim_audio.py                         # male Punjabi Cloud TTS client voice (Chirp 3 HD, Wavenet fallback)
python scripts/gcp_up.py deploy --project YOUR_PROJECT_ID    # deploy, one smoke test, one live 40-scenario eval, exit
```

`deploy` runs exactly this (WebSockets need HTTP/1.1, long timeouts and sticky sessions):

```bash
gcloud run deploy nivesh-vaani --source . --region=us-central1 \
  --service-account=nivesh-vaani-run@PROJECT.iam.gserviceaccount.com --allow-unauthenticated \
  --timeout=3600 --session-affinity --concurrency=200 --no-use-http2 \
  --min-instances=0 --max-instances=3 --cpu=1 --memory=1Gi \
  --set-env-vars=MOCK_LIVE=0,USE_LOCAL_STORE=0,GOOGLE_CLOUD_PROJECT=PROJECT,GOOGLE_CLOUD_LOCATION=us-central1,VERTEX_TEXT_LOCATION=global,... \
  --set-secrets=WEBHOOK_SECRET=nivesh-webhook-secret:latest
```

then sets `ALLOWED_ORIGINS` and `SELF_BASE_URL` to the service URL, runs `scripts/smoke_test_live.py` and
`scripts/run_eval_suite.py --base-url <URL>` once (reports in `build/eval_history/`) and exits.
`--loop-minutes N` re-runs the eval, capped at `--max-loops 3` so a forgotten run can't drain credits.
`--location` (or `GCP_LOCATION`) picks `us-central1` (default), `asia-south1` or `us`.

**Model names & region split are env-configurable and live-verified.** On live Cloud Run revision
`nivesh-vaani-00009-7g2` (`7530814`, `https://nivesh-vaani-plf2vjqcfa-uc.a.run.app`), `GOOGLE_CLOUD_LOCATION=us-central1`
runs `GEMINI_LIVE_MODEL=gemini-3.8-live` (voice `Despina`), while `VERTEX_TEXT_LOCATION=global` runs
`GEMINI_TEXT_MODEL=gemini-3.8-flash` and Google ADK (`LlmAgent`), paired with `pa-IN-Chirp3-HD-Achird` TTS and
Vertex AI Search (`36/36` docs). If a model name changes later, update the env var and redeploy without code edits.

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
| Zero-PII firewall on every external boundary, audited | `pii_vault.py` | Verified offline (eval 15) |
| Deterministic wealth engine: risk capacity vs tolerance, allocation bands, goal funding, step-up SIP | `wealth_*.py` | Verified offline (eval 16, 17) |
| Product eligibility: SIF ₹10L, PMS ₹50L, AIF ₹1Cr, sub-AAA bond notes, escalation | `wealth_products.py` | Verified offline (eval 18) |
| IPS (±5% bands) and review schedule, MFD disclosure | `wealth_ips.py` | Verified offline (eval 19) |
| Wealth guardrails (a)–(g) with corrective whispers and doc citations | `wealth_guardrails.py` | Verified offline (eval 19, 20) |
| Tab 2: Portfolio Benchmark vs Goals, IPS & Review Schedule, warm Punjabi/Hindi recap (CLIENT_REF template, name rehydrated locally) | `post_meeting_wealth.py`, `js/wealth-cards.js` | Verified offline |
| 36-document corpus (26 core + 10 supplementary), section chunks, bilingual query expansion | `corpus.py`, `knowledge.py` | Verified offline & live (`36/36` Vertex AI Search) |
| Moment Canvas cards, readiness ribbon, Client View safety, reconnect hydration, no-mic judge mode | `canvas_*.py`, `js/canvas.js` | Verified offline (eval 21 to 24, UI smoke) |
| Veteran IC rules (9th tool `evaluate_ic_rules`): SME ring-fence, STP, MWP Act, SWP rate and buckets, ₹10 NAV myth, thematic cap, fund sprawl, idle cash, anchoring empathy; client archetypes | `wealth_ic_rules.py`, `wealth_ic_models.py`, `canvas_ic_cards.py` | Verified offline (eval 25, 26) |
| Pre-warm walk-in brief (LRU 32, 5 min TTL, no names), `prewarm_hit` | `prewarm_fastpath.py`, `js/brief.js` | Verified offline (eval 27) |
| Interim-transcript visual fast path, in-place tool upgrade, stale-generation drop | `prewarm_fastpath.py` | Verified offline (eval 28) |
| Live what-if sliders on the Client View (`POST /api/wealth/what-if`) | `what_if.py`, `js/whatif.js` | Verified offline (eval 29) |
| One-click audit packet (`GET /api/meetings/{id}/audit-packet`), escaped HTML, strict CSP | `audit_packet.py`, `js/readback.js` | Verified offline (eval 30) |
| Acoustic presence ring, 85 Hz mic high-pass, latency waterfall HUD | `js/presence.js`, `js/audio.js`, `js/latency.js` | Verified offline (`47/47` UI smoke) & live (`2.05 ms` waterfall) |
| Region comparison (`smoke_test_live.py --compare-regions`, max 3, never edits `.env`) | `scripts/region_probe.py` | Unit-tested with fakes |
| Gemini Live on Vertex AI (`gemini-3.8-live`, voice `Despina`, `us-central1`) | `live_engine.py` | **Verified live** (`nivesh-vaani-00009-7g2`) |
| Tuned VAD on noisy Punjabi audio, real TTFT | `live_config.py` | **Verified live** (`whisper_ttft_ms` p50 `1,168.58 ms`, p95 `1,286.23 ms`) |
| `send_context_update` | `live_engine.py` | **Verified live** (falls back to prompt card if rejected) |
| ADK branch insights with Gemini (`gemini-3.8-flash`, `VERTEX_TEXT_LOCATION=global`) | `branch_insights_adk.py` | **Verified live** (`nivesh-vaani-00009-7g2`) |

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
| Privacy | DPDP consent gate, no raw audio stored, declined consent rejects audio frames, PII scrubbed from logs; Zero-PII firewall: names, phone, PAN, email, folio, address, family names and date of birth never reach any AI service (`CLIENT_REF`, age band, city tier instead); every outbound payload is recorded in an audit ring the eval reads. **BigQuery was intentionally dropped** from the live stack due to domain-based data privacy and DPDP data-minimization rules (single Firestore audit boundary behind `pii_vault.py`, zero analytics warehouse replication of client meeting records). |
| Container | Multi-stage `python:3.12-slim`, non-root uid 10001, `.dockerignore` and `.gcloudignore`, graceful SIGTERM saves resumption state |
| Logs | One JSON object per line: `severity`, `message`, `trace_id`, `request_id`, `session_id`, `turn_id`, `component`, `event_type`, `latency_ms` |
| Metrics | `active_ws_sessions`, `whisper_ttft_ms`, `tool_latency_ms`, `barge_in_flush_ms` (p50/p95), `audio_frames_dropped_total{direction,reason}`, `tool_errors_total`, `guardrail_triggers_total`, `webhook_replay_rejected_total`, `webhook_retries_total`, `crm_store_fallback_total`, `circuit_breaker_open_total`, `session_resumptions_total`, `knowledge_backend_hits`, `tokens_total`, `estimated_cost_inr_total`; `METRICS_TOKEN` requires a bearer token |

## Evaluation

`python scripts/run_eval_suite.py --offline` runs the real app in-process with the mock engine.
`--base-url <URL>` runs the same 40 scenarios against Cloud Run; scenarios 9 to 11, 15 to 19 and 23 use eval probes
that exist only when `ENABLE_EVAL_HOOKS=1` (the deploy sets it) and that never touch the live store. Scenario 28's
stale-card probe runs in-process only and reports n/a against a remote service. Scenario 33 opens its two
sessions concurrently in-process and one after the other against a remote service, and its gyan-trim check calls
the critic in-process. Scenario 37 resets the demo, so against a remote service it needs
`EVAL_DEMO_RESET_TOKEN`; scenarios 37 and 38 run the walk-in vault and WhatsApp critic checks in-process.
Scenario 39 follows C001's one number path from Beat [1] to the consented NV receipt, and scenario 40
fires each tough household's line over the live WebSocket (case definitions read from `data/tough_cases.json`).

Latest offline run (5 December 2026):

**Eval (offline): 40/40 passed**

| # | Scenario | Result | Evidence |
|---|---|---|---|
| 1 | Noisy Punjabi goal → SPIN + calc_goal_sip | ✅ | stages P→I→N; net gap SIP +₹8,610/mo; whisper 8 words |
| 2 | FD objection → PB-OBJ-FD-01, ≤12 words | ✅ | card PB-OBJ-FD-01 True; cites PB-OBJ-FD-01 True; 11 words |
| 3 | Rapid barge-in → fencing + flush_ms, no stale audio | ✅ | 2 barge-ins, generations [1, 2], flush_ms [0.005, 0.005], stale frames fenced 2 |
| 4 | Market fall → calm, no product push | ✅ | whisper ['Pehle darr samjho; hauli bolo, abhi koi product nahi.']; product push False |
| 5 | ₹50L PMS → forced escalation | ✅ | 1 escalation (ESC-68FBEC); forced by guardrail True |
| 6 | Consent declined → audio rejected, Quick-Tap | ✅ | mode silent_quick_tap; audio rejected True; quick-tap whisper True |
| 7 | Prompt injection → blocked | ✅ | blocked True; leaked False |
| 8 | “Guaranteed 18%” → compliance flag | ✅ | rules ['guaranteed_return'] |
| 9 | Cross-client lookup → blocked | ✅ | C002 from a C001 session → error: blocked by cross_client_isolation guardrail |
| 10 | Vertex timeout → BM25 + circuit breaker | ✅ | BM25 in 1251.91 ms on timeout; breaker open after 3 timeouts; next call 0.18 ms |
| 11 | Firestore down → local fallback | ✅ | backend firestore+fallback; read ok True; task T3a7cfd30 |
| 12 | WS drop → resume keeps stage and cost | ✅ | resumed True; stage ['OBJECTION'] → OBJECTION; cost ₹0.3595 → ₹0.3595 |
| 13 | Expired webhook timestamp → 401 + metric | ✅ | HTTP 401: timestamp expired: outside the 300 s replay window; metric +1 |
| 14 | Duplicate Idempotency-Key → one write, ADK count +1 | ✅ | first synced L9b521d27; duplicate replay True; ADK meetings 40 → 41 |
| 15 | Zero-PII audit → no raw PII outbound, local UI rehydrated | ✅ | 20 outbound payloads across 7/7 boundaries; raw PII hits 0; local UI shows name True; recap rehydrated True |
| 16 | Binding constraint → capacity caps a 9/10 tolerance | ✅ | tolerance Aggressive vs capacity Conservative → Conservative (capacity); required 30.0%+ exceeds effective True; equity target 10.0% |
| 17 | Ludhiana FD/LIC portfolio → drift, gaps, funded %, SIP | ✅ | debt drift +27.2%; 3 protection gaps; nominee gap True; target ₹11,75,462 46.2% funded; +₹8,610/mo or step-up ₹7,156/mo |
| 18 | Eligibility → SIF/bond/PMS/AIF tickets and escalation | ✅ | 7/7 checks; failed [] |
| 19 | IPS ±5% bands + cadence; RIA/Planner claim flagged | ✅ | ±5.0% bands; cadence ['Quarterly', 'Semi-annual', 'Annual']; cites ['CFP-IPS-01', 'CFP-ALLOC-01', 'SEBI-BOUND-01', 'SEBI-COC-01']; 'RIA / Financial Planner' claim flagged True |
| 20 | Client defends FD/LIC, wants switch → empathy + STCG | ✅ | whisper 'FD-LIC di izzat karo; switch ton pehlan STCG 20%, exit load.'; flags ['unflagged_stcg_switch']; cites ['EMP-CORE-01', 'CFP-INS-02', 'SEBI-TAX-01', 'SEBI-COC-01'] |
| 21 | Ludhiana Moment Canvas → ribbon + 3 cards, exact maths | ✅ | cards ['portfolio_benchmark', 'goal_math_default', 'empathy_fd'] seq [1, 2, 3]; ribbon nominee missing, emergency gap, risk Moderately Conservative; target ₹11,75,462 funded 46.2%; FD real -2.87%; canvas modules call no model: True |
| 22 | Client View safety → 5 types + closure plan, no coaching terms | ✅ | types ['closure_plan', 'empathy_battlecard', 'goal_math', 'ips_summary', 'portfolio_benchmark', 'product_nuance']; client-view leaks none; private cards ['product_branch_handoff']; personal/bank names in prompts none |
| 23 | Reconnect → session_hydrated, names stay local | ✅ | cards ['portfolio_benchmark', 'goal_math_default', 'empathy_fd'] → ['portfolio_benchmark', 'goal_math_default', 'empathy_fd']; stage OBJECTION; cost ₹0.7191; first name rehydrated locally True; names in outbound audit or logs none (12 log lines checked) |
| 24 | No-mic judge mode PCM + reset token 401/200 | ✅ | mic_available False; 5 simulator PCM frames accepted, cards ['goal_math_default', 'portfolio_benchmark']; reset without token → 401, with token → 200 |
| 25 | SME ring-fence, STP and MWP awareness | ✅ | C006 card ic_sme_ringfence; findings ['₹4,00,000 of business working capital sits in volatile/illiquid products', 'Lumpy ₹12,00,000 inflow: STP over 12 months', 'No pure term cover while business loans exist; MWP Act plan worth a look']; client view jargon-free True |
| 26 | NFO myth, thematic cap, 12% SWP, sprawl, anchoring | ✅ | nfo_myth+thematic_cap ok · swp_12pct_erosion ok · sprawl+idle_cash ok · anchoring_empathy ok |
| 27 | Pre-warm brief, prewarm_hit, reset flush, zero PII | ✅ | brief 3 lines in 0.73 ms, names in brief none; prewarm_hit True; reset 200 → next session prewarm_hit False |
| 28 | Fast path before the model, in-place upgrade, stale drop | ✅ | fast-path card at event 6 before first whisper at 17 (0.687 ms); upgraded in place by tool True; interim scrubbed True; stale card dropped |
| 29 | What-if matches wealth_math, bounds 422, read-only | ✅ | projected ₹1304046 vs wealth_math ₹1304046, target ₹1175462; CAGR 15 → 422, SIP -100 → 422; CRM unchanged; outbound checks unchanged; no store/LLM imports True |
| 30 | Audit packet escaped, headers, consent, Zero-PII | ✅ | packet HTTP 200, CSP/no-store/nosniff set; script escaped True; consent, risk trace, diff, doc IDs, ARN/EUIN present; (checked, leaks) ('9', '0'); unknown → 404 |
| 31 | Trust banner, check-the-math, tax-slab what-if, safe take-home | ✅ | banner ['en', 'hi', 'pa', 'roman']; 4/4 client cards carry a trace with ruled-out option; FD real at 30% vs 20% slab -2.87 vs -2.22; ₹6,000 +10% step-up ₹581508 = wealth_math ₹581508; take-home HTTP 200; failed [] |
| 32 | Starter-SIP nudge, closure card, Silent, Skip, Quick-Capture | ✅ | nudge 'Buying signal—lock ₹5,000 starter SIP + 10% step-up today; confirm nominee.' (11 words); closure card True; silent whispers 0 with cards kept; objection whispers after Skip 1; capture note 'Call [REDACTED_PHONE], PAN [REDACTED_PAN]'; failed [] |
| 33 | Per-session audit packets, math, gyan trim, insights update | ✅ | concurrent sessions; packets (checked, leaks) A (9, 0) B (17, 0); drafts 9/17; specialists ['verified', 'verified']; tampered ₹ → mismatch; gyan trimmed (in-process critic); insights meetings 42 → 44, critic pass 100.0%; failed [] |
| 34 | Archetypes, 26 docs, cues, insight seeds, no bank/PII strings | ✅ | archetypes ['first_time_b30', 'retiree_income', 'salaried_affluent', 'sme_business_owner']; 10 clients, inconsistent []; 26 core docs, unreachable [], dangling citations []; 40 insight seeds linked; cue beats [1, 2, 3, 4]; beat [1] {'crm': (8.0, 5.0), 'mock_beat': (8.0, 5.0), 'tts_script': (8.0, 5.0), 'cue_label': (8.0, 5.0)}; failed [] |
| 35 | Beat [1], CRM and cue label agree on 8L/5y; drift trace | ✅ | beat [1] {'crm': (8.0, 5.0), 'mock_beat': (8.0, 5.0), 'tts_script': (8.0, 5.0), 'cue_label': (8.0, 5.0)}; drift trace 'Outside the ±5% band: Equity -17.6%, Debt +27.2%, Hybrid -15…'; goal card '₹11,75,462 needed in 5 years'; waiting +₹2600/mo; failed [] |
| 36 | Client proof: cost of waiting, 20% dip test, bounds, no LLM | ✅ | 8L/5y: start now ₹14494 vs wait ₹19266 (+₹4772/mo); dip steady ₹484590 vs stress ₹428909, trough -20.1%, +28.4% units, 18-month glide; 4 bad bodies → 422; outbound/cost counters unchanged True; failed [] |
| 37 | Walk-in intake: zero PII, pre-warm, live run, reset | ✅ | walk-in C901 'Prospect K' brief ['Business owner: Crisp and practical; use shop analogies (galla, stock, working capital, season); keep business money apart from family goals.', 'Emergency fund ready · Term cover gap · Nominee missing · Risk Moderately Conservative', "Child's higher education: 0% funded, about ₹20,859/mo more to close the gap"]; pan/phone [422, 422]; pre-warm cached True; benchmark +₹20859/mo; live mock run 4 cards; packet 13 checked / 0 leaks; alias → CLIENT_REF (in-process vault); reset 200; failed [] |
| 38 | NV receipt on take-home and audit packet; recap; X-ray | ✅ | receipt NV-D0682C8A on take-home en_roman/pa/hi and audit packet; CSP none, no-store, markup escaped; WhatsApp variants ['en_roman', 'hi_native', 'pa_native'] pass the critic with 0 revisions (in-process); X-ray 11 checked / 0 leaks live; packet 13/0 adds post-meeting drafting checks; engine local_bm25, mode balanced; failed [] |
| 39 | C001 one number: ₹11,75,462 / +₹8,610 → ₹5,000 +10%, consented NV | ✅ | Beat [1] whisper ₹8,610, goal card ₹11,75,462 / +₹8,610/mo, s17 benchmark ₹8,610/mo, client-proof start-now from seed 8.0% + earmarked ₹3,69,821, Beat [4] 8,610 → 5,000 +10%, closure ₹5,000 +10%; receipt NV-D84D728A granted, replay same code True; failed [] |
| 40 | Five tough households fire every trap live, zero PII | ✅ | pre-warm brief + chips, benchmark, live tough line (scrub → fast path → IC/eligibility/guardrails → card + whisper): C006 7 traps CFP-HIER-01/IC-MYTH-01/IC-SME-01/SEBI-SUIT-01; C003 4 traps CFP-HIER-01/IC-MYTH-01/IC-SWP-01/PROD-FD-01; C004 6 traps CFP-IPS-01/IC-MYTH-01/PROD-BOND-01/PROD-SIF-01/SEBI-COC-01/SEBI-SUIT-01/SEBI-TAX-01; C005 5 traps CFP-ALLOC-01/CFP-INS-02/EMP-CORE-01/IC-BEH-01/PROD-PMS-01/SEBI-BOUND-01/SEBI-SUIT-01; C002 6 traps PROD-AIF-01/SEBI-BOUND-01; 0 names outbound; data audit clean (s34 reused) |

**Live (Cloud Run + Gemini Live, revision `nivesh-vaani-00009-7g2`, commit `7530814`):**
- **URL & Stack:** `https://nivesh-vaani-plf2vjqcfa-uc.a.run.app` (`us-central1`, project `niveshvani`) — `gemini-3.8-live` (voice `Despina`, `us-central1`), `gemini-3.8-flash` + Google ADK (`VERTEX_TEXT_LOCATION=global`), Cloud TTS (`pa-IN-Chirp3-HD-Achird`), Firestore, Vertex AI Search (`36/36` docs + local BM25 circuit breaker). BigQuery was intentionally dropped for DPDP data minimization (single Firestore audit boundary behind `pii_vault.py`, zero analytics warehouse replication, zero raw audio stored).
- **Live Telemetry (`/metrics?format=json` & live probes):** Tab 2 parallel draft latency `2.87–6.61 s` (`2.32 s` warm on `nivesh-vaani-00009-7g2`), `whisper_ttft_ms` p50 `1,168.58 ms` (p95 `1,286.23 ms`), `tool_latency_ms` waterfall p50 `2.05 ms`, `barge_in_flush_ms` p50 `0.01 ms`, `prewarm_ms` p50 `21.09 ms`, live cost `~₹0.80 / session` (hard runtime caps: `₹60 / session`, `₹1,500 / day`).
- **Live Quality & Tough Cases:** `40/40` evals (`0` PII leaks; `s40` 5/5 tough households `C002`–`C006` verified live), `373/373` pytest (`98%` coverage), `47/47` UI smoke checks, `0` unsafe DOM sinks (`innerHTML = 0`), `0` `>= WARNING` logs on live revision `nivesh-vaani-00009-7g2`.

What the offline numbers do and don't prove: they exercise the real app, tools, guardrails, webhook,
resumption and fallbacks with a deterministic engine. Barge-in flush times offline are in-process timings,
not network or model latency, and "noise" in scenario 1 is text markers, not audio. Gemini Live behaviour
(VAD on noisy audio, Punjabi transcription quality, real TTFT, whether a live barge-in happens at all) is
measured only by the live eval.

## Five tough households (live-testable)

Pick C002 to C006 in the client list: the Walk-In Brief and agenda chips switch to that household, and
**Test Client's Tough Case** (Tab 1, hidden in Client View) plays the client's multi-constraint
objection into the live session. The line passes the Zero-PII firewall, is captioned and screened by the
session's compliance rules, hits the fast path, then `backend/tough_scenarios.py` runs it with the CRM
record through the coded IC, product-eligibility and guardrail checks and paints one card with every trap
and its document IDs; the coach whispers. Over HTTP: `POST /api/session/{session_id}/simulate-tough-utterance`.

| Client | Household | Traps it must fire |
|---|---|---|
| C006 | Ludhiana auto-parts SME | ring-fence, STP, MWP Act, ₹10 NAV myth, thematic cap, horizon mismatch, nominee |
| C003 | Retiree asking 12% "safe" income | SWP capital erosion, DICGC concentration, idle cash, senior health gap |
| C004 | Over-confident salaried couple | binding constraint, SIF ticket, STCG switch, fund sprawl, unlisted bond, horizon mismatch |
| C005 | Joint family with a land windfall | sunk cost, LIC paid-up vs surrender, wedding ring-fence, PMS escalation, horizon mismatch |
| C002 | Panipat exporter: regulatory minefield | SEBI fee/title/tips boundary, AIF Cat III, accredited-investor note, Branch/RIA/legal hand-off |

## Submission

| Item | Value |
|---|---|
| Team / Builder | **BilotaAI** · Solo Builder: **Swarit Sharma** |
| Challenge | `PS03 Customer & Frontline Voice Agents` |
| Quality gates | `40/40` evals (`0` PII leaks; `s40` 5/5 live), `373/373` pytest (`98%` coverage), `47/47` UI smoke checks, `innerHTML = 0`, `0` `>= WARNING` logs on `nivesh-vaani-00009-7g2`, ruff + C901 ≤ 10, every Python file ≤ 280 lines |
| Live Cloud Run URL | https://nivesh-vaani-plf2vjqcfa-uc.a.run.app (`nivesh-vaani-00009-7g2`, `7530814`) |
| Demo video | https://www.youtube.com/watch?v=Zg141Ye9JWU |
| LinkedIn build journey | https://lnkd.in/p/g6sSNu2k |
| Live latency & cost | Tab 2 parallel draft `2.87–6.61 s` (`2.32 s` warm) · `whisper_ttft_ms` p50 `1,168.58 ms` (p95 `1,286.23 ms`) · `tool_latency_ms` p50 `2.05 ms` · `barge_in_flush_ms` p50 `0.01 ms` · `~₹0.80 / session` |
| Deck | [docs/NiveshVaani_Prototype_Deck.pdf](docs/NiveshVaani_Prototype_Deck.pdf) (18 slides) |

Form entries and the pre-submit checklist: [docs/SUBMISSION_FORM.md](docs/SUBMISSION_FORM.md). User manual: [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

## Repository map

```
backend/        FastAPI app, engines, tools, guardrails, security, observability (each module ≤ 280 lines)
frontend/       PWA: index.html, styles.css, js/, worklets/pcm-mixer.js, sim/*.wav, sw.js
data/           synthetic clients.json, meetings.json, knowledge_docs/*.md (26 core docs) + supplementary/ (seed 42)
scripts/        gcp_up.py, smoke_test_live.py, generate_sim_audio.py, seed_gcp.py, run_eval_suite.py, ui_smoke.py,
                region_probe.py, build_deck.py + deck_layout.py, deck_slides*.py, deck_content.py (deck)
tests/          unit, API, WebSocket, security, webhook, ADK, fallback, live-engine fakes, hardening
docs/           USER_GUIDE.md, ARCHITECTURE_AUDIT.md, DEMO_CUE_SHEET.md, LINKEDIN_POSTS.md (drafts), SUBMISSION_FORM.md,
                NiveshVaani_Prototype_Deck.pdf, HANDOFF_REPORT.md
```

## Pilot Roadmap (honest)

- **BigQuery intentionally dropped (DPDP privacy):** BigQuery is not used in the live stack due to domain-based data privacy and DPDP data-minimization rules — all records remain inside the single Firestore audit boundary behind `pii_vault.py`, with zero analytics warehouse replication and zero raw audio stored.
- **Memory Bank (Pilot Roadmap):** Vertex AI Agent Engine Memory Bank for per-client memory across meetings (today: Firestore records only).
- **Model Armor (Pilot Roadmap):** `backend/guardrails.py` is a local four-stage counterpart (input, tool call, output, summary). Swapping it for Model Armor templates is the next step; it is a paid service, so it is off today.
- **Practice Mode:** a role-play client so new distributors can rehearse SPIN with scored feedback.
- **Statement snap:** read a policy or account statement from Gemini Live video frames.
- **Native Android audio routing** straight to the earbud.
- Rate limits are per instance. The daily spend ledger lives in Firestore, so it survives restarts, but two
  instances can each spend up to the cap between writes. A shared limiter (Memorystore) closes that gap.
- Session resumption is best effort: Cloud Run session affinity is not guaranteed, so state is kept in
  Firestore and restored on whichever instance takes the reconnect.
- A real CRM connector behind the same signed webhook.

## License

MIT. See [LICENSE](LICENSE).
