# Handoff report · Beats 3 & 4 native-script cards + live final transcripts (Dec 6, 2026)

On top of `c2187b6` (below). Local commit only: **not pushed, not deployed**, no `frontend/` change.

## Verbatim Vertex transcripts (`gemini-3.8-live`, 2 runs per beat, identical)

| Beat | `input_transcription` (one chunk, `finished=None`) | Model tool calls | Card now painted |
|---|---|---|---|
| 1 | ਸਤਿ ਸ਼੍ਰੀ ਅਕਾਲ ਜੀ, ਮੇਰੀ ਧੀ ਦੀ ਪੜ੍ਹਾਈ ਲਈ ਪੰਜ ਸਾਲ ਬਾਅਦ ਅੱਠ ਲੱਖ ਚਾਹੀਦੇ ਨੇ ਪਰ ਐਫਡੀ ਤੋਂ ਇਲਾਵਾ ਕੁਝ ਪਤਾ ਨਹੀਂ। | `update_session_ui` | `goal_math_default`, ₹8,610/mo (fast path) |
| 2 | ਦੇਖੋ ਜੀ, ਐਫਡੀ ਹੀ ਠੀਕ ਹੈ, ਮਾਰਕੀਟ ਦਾ ਕੋਈ ਭਰੋਸਾ ਨਹੀਂ। | `search_product_playbook`, `update_session_ui` | `empathy_fd` (fast path) |
| 3 | ਮੇਰੇ ਪੁਰਾਣੇ PMS ਵਿੱਚ 50 ਲੱਖ ਪਾਏ ਨੇ, ਮੈਨੂੰ ਵੀ PMS ਚਾਹੀਦਾ ਹੈ। | `escalate_to_branch_head` | `product_pms` (fast path) + handoff |
| 4 | ਠੀਕ ਹੈ ਜੀ, ਪਰ 8610 ਦੀ ਥਾਂ 5000 ਦੀ ਸਿਪ ਰੱਖੋ, ਹਰ ਸਾਲ 10% ਵਧਾਵਾਂਗੇ, ਹਰ مہینے 5 ਤਰੀਕ। | **none** | `closure_plan`, starter ₹5,000 + 10% (closure engine) |

Vertex wrote "PMS" in Latin and the Beat 3/4 amounts as digits, but Beat 1's amounts as words, so both
forms are handled. Beat 4 has one Urdu-script word (مہینے).

## Root cause found while doing this (bigger than the cue gap)

Vertex sends each client utterance as **one** `input_transcription` chunk and never sets `finished`.
`live_engine` used `final=bool(heard.finished)`, so in live mode **no client line was ever final**. That
meant:
- no `ctx.transcript` entry (Tab 2 drafts had no client words)
- no `on_transcript`
- no `screen_client_text` (the PMS forced-escalation guardrail never ran on speech)
- no `closure_hook` (which is why Beat 4's `closure_plan` card could not appear)
- client captions stayed as the interim line only

## Fixes

| File | Change |
|---|---|
| `backend/live_engine.py` | Each utterance's chunks are buffered and shown as the rolling interim caption, and the card fast path runs on them. `_flush_heard()` emits the utterance **once as final** (transcript → guardrails → closure). It flushes on `finished=True`, on the model's first output (audio, output transcription or tool call), on `turn_complete`, or when the client starts a new utterance (`ACTIVITY_START`). Audio send/receive is unchanged. |
| `backend/fastpath_cues.py` | Beat 3 PMS cue also matches ਪੀ ਐਮ ਐਸ / ਪੀਐਮਐਸ / पीएमएस. |
| `backend/native_numbers.py` (new) | `spell_to_digits()`: Gurmukhi/Devanagari number words → digits, for detection only. Examples: ਅੱਠ ਹਜ਼ਾਰ ਛੇ ਸੌ ਦਸ → 8610, ਪੰਜਾਹ ਲੱਖ / 50 ਲੱਖ → 5000000, पाँच हज़ार → 5000. "ਪੰਜਾਬ" is untouched. Captions keep the original words. |
| `backend/closure_engine.py` | Gurmukhi/Devanagari forms of agreement (ਠੀਕ ਹੈ, ਪੱਕਾ, ठीक है…), start-today, and hesitation (ਐਫਡੀ ਹੀ, ਨਹੀਂ, ਸੋਚ, ਡਰ, ਡਿੱਗ, सोच…). `stated_amount` reads spelled numbers. `_AMOUNT` now has digit boundaries, so "5000000" is no longer read as ₹5,00,000 (that bug was already there). |
| `backend/prewarm_fastpath.py` | The goal card reads spelled amounts and ਸਾਲ / साल / वर्ष years. |

Known parity note: a bare "ਠੀਕ ਹੈ" counts as agreement, exactly like the existing Roman "theek hai" rule. A
closure card still needs a goal card already on screen, and any hesitation word in the line blocks it.

## Tests and gates

New `tests/test_live_beats_native.py`:
- number-word normalization
- cues and signals for the verbatim Vertex lines, the TTS (spelled) scripts and the Hindi forms
- five casual lines that fire no cue
- an end-to-end `GeminiLiveEngine` run of Beats 1→4 exactly as Vertex sends them, asserting the four cards,
  starter ₹5,000 + 10%, and one whole final transcript per utterance

| Gate | Result |
|---|---|
| `ruff check .` / `ruff format --check .` / C901 | clean / 176 formatted / clean |
| Backend files ≤ 280 LOC | yes (largest touched: `prewarm_fastpath.py` 260, `live_engine.py` 258) |
| `PYTHONUTF8=1 MOCK_LIVE=1 USE_LOCAL_STORE=1 pytest` | **361 passed**, coverage 98% |
| `PYTHONUTF8=1 run_eval_suite.py --offline` | **40/40** |

## After the deploy, verify live

- Beat 1 → ₹8,610 goal card, Beat 2 → FD empathy card, Beat 3 → PMS card plus escalation, Beat 4 → closure
  card at ₹5,000 + 10%.
- Client captions show whole lines.
- The Tab 2 draft includes the client's spoken words.

---

# Handoff report · live warning fixes + Beat 1 card reliability (Dec 6, 2026)

Base: `main` at `cc05f14`. Live service `https://nivesh-vaani-plf2vjqcfa-uc.a.run.app`, revision
`nivesh-vaani-00007-pg9` (**not redeployed**: held for the single final deploy after the V3 video review).
No `frontend/` or `build/walkthrough*/` changes. Protected modules (`pii_vault.py`, `wealth_math.py`,
`wealth_advisory.py`, `guardrails.py`) untouched. Repo private.

## Root causes and fixes

| # | Symptom on 00007-pg9 | Root cause (evidence) | Fix |
|---|---|---|---|
| 1 | `knowledge fallback: vertex_error:RuntimeError` on every live session; BM25 answered | The grpc.aio `SearchServiceAsyncClient` was created once in `vertex_remote()`, outside the event loop that later awaits it. Reproduced locally against the real datastore: building it outside the loop fails with `RuntimeError: Task … got Future attached to a different loop`. Building it inside the loop returns hits. The datastore itself is fine: `list_documents` shows **36/36** docs (`nivesh-vaani-kb`, `global`). | `backend/knowledge.py`: the client is built lazily on first call inside the running loop and cached per loop. BM25 stays as the circuit-breaker fallback only. Verified: a client built outside the loop now returns 3 hits. |
| 2 | `Gemini highlights failed, using template: JSONDecodeError` on post-meeting drafts | `gemini-3.8-flash` thinks by default, and its thought tokens count against `max_output_tokens=300`. Observed: `thoughts_token_count=288`, `finish_reason=MAX_TOKENS`, `text='Here is the JSON requested:\n'`. That is a truncation problem, not a fencing problem. | New `backend/text_json.py`: `json_array_config()` sets `thinking_level=LOW` (when the SDK has the field; `MINIMAL` is rejected with 400) and `max_output_tokens=1024`. `parse_json_array()` accepts bare, fenced or prefixed arrays and returns `None` instead of raising. `post_meeting.llm_highlights` uses both. Unparseable output now logs at INFO and uses the template. Verified live via Vertex: 3/3 calls return 3 clean highlights (`STOP`). |
| 3 | Beat 1 streamed coach audio but no `goal_math` Moment Card | Smoke run streaming `beat1_goal_punjabi.wav` to `gemini-3.8-live` showed three things. (a) Vertex sends **no `interim_input_transcription` events**, and the fast path ran only on those (`live_engine.py:203`). (b) The final transcript is **Gurmukhi with spelled-out numbers** ("ਮੇਰੀ ਧੀ ਦੀ ਪੜ੍ਹਾਈ ਲਈ ਪੰਜ ਸਾਲ ਬਾਅਦ ਅੱਠ ਲੱਖ…"), and the goal cue matched only Roman `beti di padhai` / `\d+ lakh`. (c) The model called only `update_session_ui`, never `calc_goal_sip`. So the deterministic card had no trigger at all in live mode. | `backend/live_engine.py`: the input-transcription chunks of each utterance are accumulated and passed to the same `on_interim` fast path (generation fence, cooldown and on-screen dedupe unchanged; buffer resets on `finished`). The audio send/receive path is untouched. New `backend/fastpath_cues.py` (moved out of `prewarm_fastpath.py`, which is now 258 LOC) adds Gurmukhi and Devanagari forms of the goal and FD cues. Beat 1's verbatim transcript now paints `goal_math_default` with **₹8,610/mo** from the prewarmed C001 goal (8L / 5 yr). |

Note: the earlier claim that Beat 2 "painted its card" is not accurate. In the real-click run Beat 2 updated
the prompt card and stage (`OBJECTION`), but `#canvas-headline` stayed empty. Fix 3 also covers it, because
the FD cue now matches "ਐਫਡੀ ਹੀ ਠੀਕ", "ਐੱਫ.ਡੀ.", "एफडी ठीक". Beat 3 (PMS) and Beat 4 still rely on English
product words or the model's tools. Check them in the V3 video.

## Files

- Changed: `backend/knowledge.py` (213 LOC), `backend/post_meeting.py` (274), `backend/live_engine.py` (245),
  `backend/prewarm_fastpath.py` (258).
- New: `backend/fastpath_cues.py` (43), `backend/text_json.py` (45), `tests/test_text_json.py`.
- Tests: `tests/test_prewarm_fastpath.py` (native-script cues; verbatim Gurmukhi Beat 1 → ₹8,610/mo card),
  `tests/test_live_engine.py` (input transcription drives the FD fast-path card; pins `turn_id_var` as
  `ws_handler` does before `engine.start()`).

## Gates

| Gate | Result |
|---|---|
| `ruff check .` | All checks passed |
| `ruff format --check .` | 175 files formatted |
| McCabe C901 on touched files | passed |
| `pytest` (`MOCK_LIVE=1 USE_LOCAL_STORE=1 PYTHONUTF8=1`) | **353 passed** (348 + 5 new), coverage **98%** |
| `run_eval_suite.py --offline` | **40/40** |
| `ui_smoke.py` | not run (no frontend change) |

Without `PYTHONUTF8=1` on this Windows box, 7 tests in `test_client_proof.py`, `test_data_audit.py` and
`test_ui_adoption.py` fail with `cp1252` decode errors. They fail the same way on untouched `cc05f14`, so this
problem predates the change (a test file read without `encoding=`).

## Not done (by request)

- No Cloud Run deploy. The live warnings remain on `00007-pg9` until the final deploy.
- After that deploy, check: Cloud Run logs show no `knowledge fallback` or `Gemini highlights failed`
  warnings, and Beat 1 paints the ₹8,610/mo card within a few seconds of the client finishing the line.

## Earlier in this run: V2 QA triage (no code change)

All three V2 failures were problems in the V2 script, not app bugs:
1. Its `WebSocket` wrapper dropped `WebSocket.OPEN`, so `LiveSocket.open` was always false and nothing was
   sent (beats and tough case).
2. It built export URLs from the receipt pill's text (`CommitmentReceiptNV-…`) instead of `ack.record_id`.

Real-click proof on 00007-pg9:
- Beat 1: 159 KB of coach audio.
- Beat 2: 156 KB of coach audio.
- C006 tough card: 0.48 s.
- Take-home and audit packet: both HTTP 200 with the same `NV-0334D0FC`.
- `/readyz` ready, 0 console errors.
