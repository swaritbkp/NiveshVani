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
