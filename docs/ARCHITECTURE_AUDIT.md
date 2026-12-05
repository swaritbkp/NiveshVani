# Nivesh Vaani: architecture audit and gap register

Audit of `main` at `2809783` (Dec 5, 2026), before the hardening pass. Every line number
refers to that commit. Status column shows where each gap was closed in this round.

Scope: `backend/`, `frontend/`, `scripts/`, `data/`, `Dockerfile`, `.dockerignore`,
`.gcloudignore`, `tests/`. Method: line-by-line read, `ruff --select C901`, and a
reconciliation of every Live API field against the public docs (ai.google.dev Live API
capabilities, session management and tool-use pages; Cloud Run WebSocket guide; ADK docs).

## 1. Docs reconciliation (Phase 0)

| Field / call | Repo at 2809783 | Docs say | Verdict |
|---|---|---|---|
| `speech_config.language_code` | sent, default `en-IN` (`config.py:154`, `live_config.py:65`, `gcp_up.py:110`) | not supported on native-audio Live models | **P0**: likely handshake rejection, which then triggers the minimal fallback and silently strips VAD tuning and vocabulary too |
| `thinking_config.thinking_level` | omitted by default | not supported on `gemini-3.8-live`; extended-thinking variant takes low/medium/high only | OK; README must not suggest MINIMAL |
| `gemini-4-live` | named in README.md:100 and .env.example:12 | no such model in the Gemini API changelog | **P1**: remove the claim |
| `FunctionResponse.scheduling` | SDK field (`live_config.py:207-212`) | goes inside the `response` dict as `"scheduling"` (capabilities table also spells `INTERRUPTED`: doc conflict) | **P0**: move into the response dict |
| `behavior: NON_BLOCKING` | sent | default on 3.8-live | harmless, kept |
| `send_context_update` | called with no guard (`live_engine.py:102-106`) | undocumented (exists in SDK 3.7.0); `send_client_content` is documented | **P0**: wrap, fall back to `send_client_content` |
| `input_audio_transcription.custom_vocabulary` | sent | documented, up to 1000 terms | OK |
| `proactivity` / `enable_affective_dialog` | never sent | proactive audio always on, affective dialog removed | OK |
| Session limits | resumption handle relayed to the browser | connection ~10 min, GoAway, handles valid 2 h | **P1**: persist handle + state server-side (Cloud Run affinity is best effort) |
| Cloud Run WebSockets | `--timeout 3600`, HTTP/1.1 | max 60 min request timeout, affinity best effort, no end-to-end HTTP/2 | OK |
| ADK | `Agent`, `Runner`, `InMemorySessionService`, `run_async` | same | OK |

## 2. Benchmark

| Area | Industry bar | Repo at 2809783 | Gap |
|---|---|---|---|
| **Gemini Live / GCP** | Lean system prompt, mid-session context, session resumption, context-window compression, tool responses never empty | Lean base prompt, phase-only context updates, compression 24k→12k, structured `{status, retryable, message}` | language_code, scheduling placement, unguarded context update |
| | Least-privilege runtime SA, no API keys in Cloud Run env | Vertex via ADC, `GEMINI_API_KEY` never forwarded | none |
| **Real-time voice** | Bounded jitter queues both ways with drop-oldest and a drop metric | inbound audio awaited inline (`ws_handler.py:169`), no queue, no drop metric | **P0** |
| | Barge-in race safety: monotonic turn generation, server drops stale chunks, client flushes | client flush only (`session.py:97`), `send_audio` has no generation check (`session.py:60`) | **P0** |
| | Latency budget per hop (mic→VAD→model→tool→whisper) | TTFT and tool p50/p95 tracked; flush latency not a histogram | P1 |
| | Tool timeout below turn budget | no `wait_for` around tools (`tools.py:250`) | **P0** |
| | Resumption survives instance hop | handle only in browser query param (`ws_handler.py:116`); SPIN stage and cost reset | P1 |
| | VAD tuned for noise, prefix padding | LOW/LOW, 200 ms / 800 ms, kill switch | OK |
| **Indian BFSI** | SEBI MFD vs RIA boundary, no assured returns | regex screen + escalation pattern; whisper compliance gate | OK, add PMS ₹50L forced escalation path in guardrails pipeline |
| | AMFI ARN/EUIN on every execution summary | not stamped on drafts | P1 |
| | DPDP: explicit consent, purpose limitation, no raw audio at rest | consent gate in `_pump`; audio never written | OK |
| | Cross-client isolation | `crm_get_client` blocks; `escalate_to_branch_head` silently rewrites a foreign `client_id` (`tools.py:144`) | P1: block + metric |
| | Human-in-the-loop CRM write | draft → approve → signed webhook | OK |
| **Security** | HMAC + timestamp window + idempotency with TTL | HMAC yes; `abs()` age accepts 300 s of *future* skew (`security.py:141`); idempotency keys never expire (`crm_store.py:93`) | **P0** future skew, P1 TTL |
| | SSRF guard | allowlist, no creds, private ranges blocked | OK (metadata IPs covered by link-local check) |
| | Spend guard | per-session cap + process-lifetime global cap (`security.py:206`) | **P0**: no daily cap; resets on every new instance |
| | Rate limiter eviction | clears *all* buckets at 10k keys (`security.py:88`) | P2: evict oldest only |
| **Observability** | JSON logs with trace/request/session/turn IDs | request + session only (`observability.py:47-51`) | P1 |
| | RED metrics + domain metrics | most present; missing `audio_frames_dropped_total`, `barge_in_flush_ms`, `webhook_retries_total`, `webhook_replay_rejected_total`, `total_sessions`, Prometheus `active_ws_sessions` | P1 |
| **Code quality** | McCabe ≤ 10 enforced | not in ruff select; 4 functions over (main `_register_routes` 21, smoke `live_check` 20 / `read` 16, live_engine `_handle_content` 11) | P1 |

## 3. Gap register

| ID | Pri | Where (at 2809783) | Gap | Fix |
|---|---|---|---|---|
| G01 | P0 | `config.py:154`, `live_config.py:65`, `scripts/gcp_up.py:110`, `.env.example:15` | `language_code=en-IN` on a native-audio model | default empty; only sent when set |
| G02 | P0 | `live_config.py:207-212` | `scheduling` as SDK field | put `"scheduling"` in the response dict |
| G03 | P0 | `live_engine.py:102-106` | undocumented `send_context_update` unguarded | try/except → `send_client_content` fallback, log + metric |
| G04 | P0 | `ws_handler.py:145-169` | no inbound backpressure | bounded `asyncio.Queue`, drop-oldest, `audio_frames_dropped_total{direction}` |
| G05 | P0 | `session.py:60`, `session.py:97` | stale audio after barge-in | `turn_generation_id`; server drops old-generation chunks; `barge_in_flush_ms` |
| G06 | P0 | `tools.py:250` | tools can hang a turn | `asyncio.wait_for` with `TOOL_TIMEOUT_S`, retryable timeout payload |
| G07 | P0 | `security.py:195-207` | no daily spend cap | `MAX_DAILY_COST_INR`, IST-day bucket |
| G08 | P0 | `security.py:141` | future-dated webhook accepted | reject `ts > now + 5 s`, `webhook_replay_rejected_total` |
| G09 | P1 | `ws_handler.py:116` | resumption state lost across instances | `ResumptionStore` keyed by session ID with TTL, restores stage, ui_state, cost |
| G10 | P1 | `mock_crm_webhook.py:69-70`, `crm_store.py:93` | backoff without jitter, no DLQ, idempotency no TTL | full-jitter backoff, dead-letter log, TTL'd keys, `webhook_retries_total` |
| G11 | P1 | `knowledge.py` `CircuitBreaker` | consecutive-failure breaker | time-windowed failure count |
| G12 | P1 | `crm_store.py:184-195` | Firestore write failure silently lands in memory | bounded retry with jitter before fallback, dead-letter log on writes |
| G13 | P1 | `tools.py:144` | foreign `client_id` silently rewritten | guardrail blocks any tool arg naming another client |
| G14 | P1 | `observability.py:47-51` | no trace_id / turn_id | add both fields |
| G15 | P1 | `main.py:166-172`, `observability.py` | missing metrics | add the six series listed above |
| G16 | P1 | `pyproject.toml:14` | C901 not enforced | add C901, max 10, refactor the four |
| G17 | P1 | `README.md:100`, `.env.example:12` | `gemini-4-live` claim | remove |
| G18 | P1 | `post_meeting.py` | no ARN/EUIN, no "Distributor-Reviewed Suitability & Execution Summary" framing | stamp both |
| G19 | P2 | `security.py:88` | limiter wipes every bucket at cap | evict oldest |
| G20 | P2 | `prompt_cards.py` | cards lack IDs, few-shots, speaker attribution, noise/silence rules | add IDs (FS-TERM-01, FS-EQ-SIP-02, PB-OBJ-FD-01), few-shots, rules |
| G21 | P2 | `frontend/` | no Agent Loop drawer, subtitles, barge-in badge, simulator hotkeys | Phase 3 |
| G22 | P2 | `scripts/run_eval_suite.py` | 8 scenarios | 14 scenarios |

## 4. What was already sound

Multi-stage non-root Dockerfile (uid 10001, `PYTHONUNBUFFERED`, `PYTHONDONTWRITEBYTECODE`),
strict CSP and security headers on every response, WebSocket Origin allowlist, frame-size
close (1009), per-IP token buckets for HTTP and WS, PII scrubber on every log line, consent
gate before any audio reaches the model, deterministic SIP maths, BM25 fallback under a
strict SLA, signed and idempotent CRM sync, ADK Branch Insights over the same store, and
graceful shutdown that closes every live socket with a resumption handle.

## Resolution (5 December 2026)

Every gap above is closed in code; each line names the proof.

| Gap | Fixed in | Proof |
|---|---|---|
| G01 | `config.py`, `live_config.py`, `gcp_up.py` | `GEMINI_LIVE_LANGUAGE` empty by default; `test_live_upgrade` asserts no `language_code` |
| G02 | `live_config.function_response` | `scheduling` inside the response dict; `test_live_upgrade` |
| G03 | `live_engine._context_update` | fallback to a prompt card + `context_update_fallback_total`; `test_hardening::test_context_update_falls_back` |
| G04 | `audio_pipeline.py`, `ws_handler.py` | inbound `DropOldestQueue(64)`; `test_drop_oldest_queue_sheds_and_counts` |
| G05 | `session.py` | generation checked under the send lock; eval 3, `test_barge_in_fences_stale_generation` |
| G06 | `tools.run_tool` | `wait_for(TOOL_TIMEOUT_S)`, retryable timeout; `test_tool_timeout_is_retryable` |
| G07 | `budget.py`, `resumption.py` | `MAX_DAILY_COST_INR`, IST ledger in the store; `test_daily_cap_and_rollover`, `/readyz` 503 |
| G08 | `security.timestamp_problem` | expired and future rejected; eval 13, `test_webhook_replay_window` |
| G09 | `resumption.py` | per-session state with TTL and client binding; eval 12 |
| G10 | `mock_crm_webhook.py`, `crm_store.py` | full jitter, dead-letter log, idempotency TTL; eval 14 |
| G11 | `knowledge.CircuitBreaker` | 60 s failure window; eval 10, `test_windowed_circuit_breaker` |
| G12 | `crm_store.ResilientStore` | write retry before fallback, dead-letter log; eval 11 |
| G13 | `guardrails.screen_tool_call` | eval 9, `test_tool_call_guardrails` |
| G14 | `observability.py`, `main.py` | `trace_id`, `turn_id` on every log line; `test_log_lines_carry_trace_and_turn` |
| G15 | `observability.py`, `routes_ops.py` | metric names listed in the README table |
| G16 | `pyproject.toml` | C901 enforced at 10; highest function complexity now 8 |
| G17 | `README.md`, `.env.example`, `smoke_test_live.py` | no `gemini-4-live` anywhere |
| G18 | `post_meeting.py` | ARN and EUIN from `DISTRIBUTOR_ARN`/`DISTRIBUTOR_EUIN` in the summary header |
| G19 | `security.TokenBucketLimiter` | evicts the oldest key; `test_limiter_evicts_one_key_not_all` |
| G20 | `prompt_cards.py` | card IDs, two few-shots per stage, attribution, silence, noise and pacing rules |
| G21 | `frontend/js/demo-ui.js` | Agent Loop, subtitles, barge-in badge, Reset Demo; `scripts/ui_smoke.py` |
| G22 | `scripts/eval_scenarios.py` | 14/14 offline |

Still open, by design: shared rate limits across instances and Model Armor (both on the roadmap), and
everything that needs a live Gemini session to prove.
