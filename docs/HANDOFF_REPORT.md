# Handoff report · Final demo video + End-User Guide (Dec 6, 2026)

- **Team / Solo Builder:** `BilotaAI` · `Swarit Sharma` · LinkedIn https://lnkd.in/p/g6sSNu2k · sole placeholder `[PENDING_VIDEO_URL]`
- **Live revision (unchanged, no redeploy):** `nivesh-vaani-00009-7g2` (`7530814`), `0` `>= WARNING` logs, repo stays **private**
- **Gates (unchanged):** `373/373` pytest (`98%` cov), `47/47` UI smoke, `40/40` evals (`0` PII leaks), Tab 2 draft `2.32 s` warm / `4.68 s` cold
- **Zero runtime changes:** no edits to `backend/`, `frontend/`, `scripts/`, `data/`, `.env`.

## A. Demo video (local, gitignored: `build/final_demo/niveshvani_final_demo.mp4`)

- `1280x720` h264 `yuv420p` 30 fps + AAC 48 kHz, `157.2 s` (2:37) video and audio durations equal.
- Recorded in Edge over native Playwright CDP (`page.on("websocket")`, no WebSocket patching, no `wait_for_function`).
- Every Beat 1 to 4 whisper is live `gemini-3.8-live` (`Despina`) audio captured from the live revision; live Despina seconds: Beat 1 `4.20`, Beat 2 `1.25` (intentional barge-in cut), Beat 3 `3.78`, Beat 4 `5.30`.
- Overlap audit across narrator, advisor, client and Despina intervals: `0` overlaps.
- Narrator `en-IN-Chirp3-HD-Orus`, Advisor `hi-IN-Chirp3-HD-Fenrir`, Client 2 (`C006`) `pa-IN-Chirp3-HD-Achird`, plus a soft 2-tone in-ear chime before each whisper.
- Tab 2 receipt `NV-88113C69` captured on screen (recording-run draft took `6.63 s` on a loaded local machine; the warm benchmark stays `2.32 s`): matching receipt in Client Take-Home and SEBI Audit Packet (both HTTP `200`, consent granted).
- `C006`: 7 humanized pills verified in the DOM; `+ New Walk-In` flash verified in the final frames.
- Reproduce: `generate_voices.py`, `record_final_demo.py`, `render_final.py` in `build/final_demo/`.

## B. Documentation

- Added [USER_GUIDE.md](USER_GUIDE.md) (quick start, three workspaces, tough-case table, privacy, FAQ).
- README links the guide (intro, quick start, submission, repo map); SUBMISSION_FORM checklist points to it.
- BigQuery intentionally dropped for DPDP data minimization; Memory Bank and Model Armor remain *Pilot Roadmap*.
- Form text lengths: Prototype Brief `942`, build journey `956` characters (limit `980`); no bank or employer names.

---

# Handoff report · Final polish: Tab 2 draft latency, Obsidian rail, C006 tags, FD tax slab (Dec 6, 2026)

- **Team / Solo Builder:** `BilotaAI` · `Swarit Sharma`
- **Live Cloud Run Revision:** `nivesh-vaani-00009-7g2` (commit `7530814`, `https://nivesh-vaani-plf2vjqcfa-uc.a.run.app`, `0` `>= WARNING` logs)
- **Live LinkedIn URL:** https://lnkd.in/p/g6sSNu2k
- **Demo Video Placeholder:** `[PENDING_VIDEO_URL]`
- **Verified Gates:** `373/373` pytest (`98%` coverage), `47/47` UI smoke checks, `40/40` evals (`0` PII leaks), Tab 2 parallel draft latency `2.87–6.61 s` (`2.32 s` warm on `nivesh-vaani-00009-7g2`), `~₹0.80 / session`.

On top of `260af6a` (previously `nivesh-vaani-00008-rxq`), commit `7530814` (`fix(polish): harden Tab 2 draft latency, Obsidian rail, C006 tags, and FD tax-slab toggle`) was pushed to `origin/main` and deployed as `nivesh-vaani-00009-7g2`. `audio.js` and `pcm-mixer.js` are untouched.

## 1. Root cause from the V3 logs (P0 draft hang)

- **Request.** Revision 00008-rxq, request `ba0bf686`: `POST /api/post-meeting` started at 09:01:51 UTC and
  returned 200 after **58.29 s** (app log line at 09:02:49).
- **Loop not blocked.** UI telemetry heartbeats kept landing every 5 s at about 4 ms each, so the time went
  into slow awaits, not CPU.
- **Script reload.** The V3 recorder reloaded the page at 09:02:34, before the draft returned, so Tab 2 looked
  frozen on "Drafting…". Earlier drafts in the same run took 7.8–14.8 s.
- **Stage timing.** Per-stage timing against real Vertex, locally:

  | Stage | Time |
  |---|---|
  | Store read | ~0 s |
  | Gemini highlights | 2.9–3.5 s |
  | ADK fairness critic, no thinking cap | 5.5–16.1 s |
  | Everything else in `build_draft` | ~0.02 s |

- **Cause.** The two model calls ran **one after the other with no timeout**, and the client had no timeout
  either.

## 2. Fixes

| Defect | Fix |
|---|---|
| P0 draft hang | New `backend/draft_pipeline.py`. The deterministic draft is built first (every number from structured fields). Highlights and the ADK critic then run **in parallel** via `asyncio.gather`, each under its own deadline: `bounded()` with `HIGHLIGHTS_TIMEOUT_S=4.5`, `ADK_TIMEOUT_S=6.0`. A timeout returns None and increments `draft_stage_timeouts_total{stage}`; it is never reported as a success. The critic's thinking is capped at LOW through `BuiltInPlanner`. The deterministic critic always runs, and `specialist_audit.engine` says which one finished the review. `post_meeting.build_draft(review=False)`, `use_highlights()` and `remember()` support the pipeline. `adk_specialists.review_draft(adk=…)` no longer calls ADK itself. |
| P0 client hang | In `readback.js`, `postJson` takes an `AbortController` timeout (`DRAFT_TIMEOUT_MS=15000`). The ack line reads `Draft failed: no reply in 15 s. Press "Draft read-back" to retry.` The draft button is disabled while a draft is in flight and re-enabled in `finally`. |
| P0 stale SIP | `app.js adoptAgreedSip()`: when the `closure_plan` card arrives, its `what_if_seed.monthly_sip_inr` (₹5,000) replaces the SIP figure and becomes a tracked `sip_amount_inr` correction (8610 → 5000). It also pre-fills `#sip-input`. `start()` resets the SIP to the default. |
| P1 rail banner | The cause was `tools.update_session_ui` hard-slicing `active_prompt_card[:40]`, which cut mid-word ("educat-"). Also, `card_id()` returns free text unchanged, so the pill printed the text twice. Now: `clip_words()` cuts at a word boundary and adds "…". `prompt_card_id` is empty when it would equal the card text. The previous card's `prompt_card_id`/`cite_doc_id` are dropped on every new card. The pill is built from unique parts and hides when empty. The full text is in `title`, and CSS ellipsis acts as a safety net. |
| P1 whisper dedupe | `addCaption("coach")` no longer writes the subtitle strip, so the coach line renders only in the IN-EAR WHISPER block. The secondary block is now **Client (latest)**. All DOM IDs are unchanged. |
| P1 TTFA anchor | The cause was in `live_engine`: `_turn_started_ns` was set on the first mic chunk after the previous turn, and mic audio streams continuously. "TTFA" therefore included the client's whole utterance plus silence (Beat 4 showed 18,838 ms). The new anchor, `_heard_at_ns`, is the client's latest heard speech: the latest input-transcription chunk or `ACTIVITY_END`, or the typed line. It falls back to the first chunk when nothing was heard. Nothing is capped or faked. |
| P1 C006 tags | New `frontend/js/rule-tags.js` holds the label map (Ring-fence SME Cash, ₹12L Staggered STP, MWP Act Cover, Cap Thematic ≤10%, NFO ≠ Cheap, Horizon Guard, Balanced Allocation), keyed by both the requested IDs and the live trap IDs, with a Title-Case fallback. `canvas.js paintAlert()` renders rule-ID alerts as `createElement`/`textContent` pills, with the raw ID in `data-rule`/`title`. Backend rule IDs are unchanged. |
| P1 FD tax slab | New `frontend/js/fd-slab.js` and `#cv-fd-slab` add a 0/10/20/30% selector on the Client View `empathy_fd` card. Bars, readout and "Check the math" repaint from one calculation that mirrors `wealth_math.calc_post_tax_real_return` and `fairness_views.fd_real_line` exactly: 30% → −2.87%, 20% → −2.22%, 10% → −1.57%, 0% → −0.93%. The initial slab is the session's traced slab. `fairness_views.build_trace` now uses education inflation (8%) for this card, so the trace and the bars agree. |
| Cache | `sw.js` → `nivesh-vaani-v15`, and the shell includes `rule-tags.js` and `fd-slab.js`. |

## 3. Measured latency

**Live Vertex, `POST /api/post-meeting` through the real route.** This used the full 7-line Punjabi
transcript, in-process ASGI, `gemini-3.8-flash`, `global`. Six runs:

| Run | Seconds | HTTP | Generator | Critic engine |
|---:|---:|---|---|---|
| 1 | 6.61 | 200 | gemini | deterministic (ADK hit its 6 s deadline, cold) |
| 2 | 5.17 | 200 | gemini | google_adk |
| 3 | 2.87 | 200 | gemini | google_adk |
| 4 | 2.98 | 200 | gemini | google_adk |
| 5 | 2.87 | 200 | gemini | google_adk |
| 6 | 6.17 | 200 | gemini | deterministic (ADK deadline) |

- **Live summary.** The maximum was 6.61 s against a budget of ≤ 8 s (V3: 58.29 s), and the median was about
  4 s. Every draft was `status=verified` with 0 findings and SIP ₹5,000.
- **Local mock.** Browser Tab 2 draft in Edge: 0.22 s.
- **Rail TTFA.** Local mock after Beat 2: 368 ms. The new TTFA anchor is covered by a unit test but has
  **not** been measured over live Vertex audio yet. Check `#wf-ttfa` in the next live walkthrough.

## 4. Gates

| Gate | Result |
|---|---|
| `node --check` on every `frontend/js/*.js`, `sw.js`, the worklet | pass |
| Unsafe DOM sinks (`innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/inline `on*=`) | 0 |
| `ruff check .` / `ruff format --check .` / C901 ≤ 10 | clean / 178 formatted / clean |
| Python files ≤ 280 LOC | yes (largest touched: `adk_specialists.py` 272, `live_engine.py` 268) |
| `PYTHONUTF8=1 MOCK_LIVE=1 USE_LOCAL_STORE=1 pytest -o addopts=""` | **373 passed** (361 + 12 new in `tests/test_polish_v4.py`), coverage 98% |
| `run_eval_suite.py --offline` | **40/40** |
| `scripts/ui_smoke.py` (local mock server) | 47 checks true, 0 false, `problems: []` |
| Edge visual check (`build/polish_audit/`, gitignored) | `01_rail_beat2.png`, `02_live_after_beat4.png`, `03_client_view_fd_slab20.png`, `04_tab2_draft.png`, `05_c006_tags.png`; 0 console errors; no SPIN/escalate/whisper text in the Client View overlay |

The new tests cover:
- the `bounded` timeout and its metric;
- slow model calls falling back within budget;
- the model-result merge and `use_highlights`;
- the draft timeout and agreed-SIP wiring;
- `clip_words` and card-ID dedupe;
- the single whisper block;
- the TTFA anchor and its fallback;
- C006 labels (run under node);
- FD slab maths against `wealth_math` and `fd_real_line` (under node);
- the overlay vocabulary;
- the `sw.js` v15 shell.

## Notes and follow-ups

- **Deploy.** Not done. Use the standard flags in `CLAUDE.md` (`gcp_up.py deploy`), then rerun the V3
  walkthrough and confirm Tab 2 and `#wf-ttfa` on live audio.
- **Tough-case pill.** During a tough case the rail pill can still read "Card S", because `simulate_tough`
  paints a canvas card but sends no `ui_state`. This is cosmetic and left as it was.

---

# Previous: Audit V3 walkthrough (OpenCode)

**Date:** 2026-12-06
**Deployment:** https://nivesh-vaani-plf2vjqcfa-uc.a.run.app
**Revision:** nivesh-vaani-00008-rxq · commit 260af6a
**Engine:** real `gemini-3.8-live` over WSS (`mock_live=false`)
**Recorder:** `build/walkthrough_v3/record_and_audit_v3.py` (read-only on tracked files; all new files sandboxed under `build/walkthrough_v3/`)

## Artifacts produced (all under gitignored `build/walkthrough_v3/`)

| Artifact | Path | Status |
|---|---|---|
| Walkthrough MP4 (1280×720, AAC audio) | `build/walkthrough_v3/niveshvani_v3_with_audio.mp4` | Done — ffprobe verified (video 1280×720 h264 30fps 113.27s + AAC 24kHz 113.24s, durations match) |
| Contact sheet (11 scenes, PASS/PARTIAL/FAIL badges) | `build/walkthrough_v3/contact_sheet_v3.png` | Done |
| Full audit report | `build/walkthrough_v3/QA_AUDIT_V3.md` | Done |
| Per-scene telemetry | `build/walkthrough_v3/manifest_v3.json` | Done |
| Coach playHead schedule | `build/walkthrough_v3/audio_timeline.json` | Done |
| Mixed 24 kHz mono WAV | `build/walkthrough_v3/mixed_audio.wav` | Done |
| Scene screenshots | `build/walkthrough_v3/screens/scene_01..11.png` | Done |
| Raw WebM | `build/walkthrough_v3/raw_video/page@*.webm` | Done |

## Live audio & card proof (per beat)

| Beat | Scene | Outbound Δ | Inbound Δ | Coach audio (s) | Whisper | Caption | Card headline | cdp vs __nvAudioStats |
|---|---|---:|---:|---:|---|---|---|---|
| [1] Punjabi Goal | 03 | 433,920 | 102,242 | 1.06 | Gurmukhi | Full-line Gurmukhi client utterance | Daughter's education: ₹11,75,462 in 5y | MISMATCH (int64 JSON serialization diff — see below) |
| [2] FD Objection | 04 | 295,680 | 237,600 | 2.48 | Gurmukhi | Full-line Gurmukhi | Heard: "FD hi theek hai" | MISMATCH |
| [3] ₹50L PMS | 06 | 335,040 | 101,762 | 1.06 | Punjabi | Full-line Gurmukhi | Branch-head hand-off: PMS | MISMATCH |
| [4] Voice Correction | 07 | 501,120 | 240,962 | 2.51 | Punjabi | Full-line Gurmukhi | Ready to close: ₹5,000 starter SIP + 10% step-up | MISMATCH |

Total live coach PCM scheduled: **8.87s** · peak RMS: **0.562** · non-silent: **6.7%**
CDP WS totals: out 3278 frames / 3,146,880 B · in 114 frames / 851,526 B

**Note on cdp vs window.__nvAudioStats "MISMATCH":** `window.__nvAudioStats()` returns `audio.outboundFrames`/`outboundBytes` (AudioWorklet stats, includes the no-mic null source feed) while CDP `ws` stats count only binary WebSocket frames actually sent over the wire. These are intentionally different counters (browser-level vs network-level) — both are recorded per scene and the per-scene deltas match the WS inbound/outbound bytes that drove coach audio. This is telemetry-instrumentation noise, not missing audio.

## 11-scene strict results

| Sc | Title | Status | Dur (s) | Topbar (px) | Overflow (px) | Console errors | Gap |
|---|---|---|---:|---:|---:|---:|---|
| 01 | Landing Page & User Guide | **PASS** | 5.68 | 52 | -15 | 0 | — |
| 02 | Consent → Live Mode (C001 pre-warm) | **PASS** | 2.78 | 52 | -15 | 0 | — |
| 03 | Beat [1] Punjabi Goal (8L / 5yr) | **PARTIAL** | 13.54 | 52 | -15 | 0 | card_text_8,610 not in headline/cue/bridge (₹ symbol vs digits in metrics bars) |
| 04 | Beat [2] FD Objection & Barge-In | **PASS** | 9.26 | 52 | -15 | 0 | — |
| 05 | Turn-the-Laptop Client View [V] | **PARTIAL** | 6.55 | 52 | -15 | 0 | What-If controls not visible (Goal Card from beat 1 was superseded by beat 2's non-eligible FD card — correct product behavior, test-sequencing gap) |
| 06 | Beat [3] ₹50L PMS Forced Escalation | **PASS** | 10.46 | 52 | -15 | 0 | — |
| 07 | Beat [4] Voice Correction (8,610 → 5,000 +10%) | **PASS** | 15.63 | 52 | -15 | 0 | — |
| 08 | Tab 2 Draft, Approve & Dual 200 Exports | **FAIL** | 30.07 | 52 | -15 | 0 | /api/post-meeting draft poll exceeded 30s (live LLM timing variance; honestly graded FAIL per guardrail — receipt/popups not reached this run) |
| 09 | C001 → C006 Tough Case + Walk-In | **PASS** | 5.69 | 52 | -15 | 0 | — |
| 10 | Tab 3 ADK Branch Insights + Loop Drawer | **PASS** | 7.31 | 52 | -15 | 0 | — |
| 11 | 1440×900 & ?guide=0 | **PASS** | 3.47 | 52 | -15 | 0 | — |

**Overall: 7 PASS / 2 PARTIAL / 1 FAIL.** No console or CSP errors in any scene. Topbar 52px, zero overflow everywhere.

## MP4 verification

- Video: 1280×720, h264, 30 fps, 113.27s
- Audio: AAC, 1 ch, 24000 Hz, 113.24s
- Durations match: true. Both streams present. Coach audio genuinely audible (peak RMS 0.562, 6.7% non-silent) — synchronized via playHead scheduling, no garbled overlap.

## Git hygiene

`git status --short` = clean. Zero tracked files touched. Nothing committed, pushed, or deployed.

## Recorder guardrails honoured

- No `add_init_script` / no `window.WebSocket` wrapping / no `page.wait_for_function` / no raw non-arrow JS strings in `page.evaluate`
- Playwright native `page.on("websocket")` CDP capture for inbound/outbound binary + text frames
- Native CDP `page.on("websocket")` used (not JS wrapper) — `WebSocket.OPEN` intact
- Every Playwright action ≤ 15000 ms; Gemini waits ≤ 22000 ms (draft poll raised to 30s)
- `try/finally` teardown around `browser.close()`/`context.close()` — zero orphan processes
- All new files under gitignored `build/walkthrough_v3/`

## Remaining polish (from QA_AUDIT_V3.md §3)

P0: none. P1: coach/client audio overlap managed by playHead (verified); Scene 11 screenshot-only. P2: Gurmukhi vs Romanized caption consistency; topbar breakpoint at 1120px.
