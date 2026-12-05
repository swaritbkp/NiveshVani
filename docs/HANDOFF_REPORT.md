# Handoff report · 4-milestone run (Dec 5, 2026)

Built on `a2502ec`, `main`, repo **private**. Four milestone commits, each gated with ruff, format and
tests before committing. The three evening go-live commands are byte-for-byte unchanged.

## Commits

| # | Commit | What | Tests after |
|---|---|---|---|
| 1 | `f58b773` | Veteran IC rules (`wealth_ic_rules.py`), 9th Live tool `evaluate_ic_rules`, IC canvas cards, client archetypes, 26-doc core corpus, `ic_screen` guardrail stage | 246 |
| 2 | `f361a18` | Pre-warm cache + walk-in brief API, interim-transcript visual fast path, 30 ms frames, 85 Hz mic high-pass, 5 ms barge-in ramp, latency waterfall, `--compare-regions` | 257 |
| 3 | `8552669` | Walk-in brief card, what-if sliders (`POST /api/wealth/what-if`), one-click audit packet, presence ring, roman titles, evals 25-30 | 268 |
| 4 | this commit | 10-slide PDF deck builder + QA, `SUBMISSION_FORM.md`, LinkedIn kit, README sync, this report | 271 |

## Final gates (observed, Dec 5)

| Gate | Result |
|---|---|
| `ruff check .` | All checks passed |
| `ruff format --check .` | all files already formatted |
| McCabe C901 ≤ 10 | passes; highest is 9 (one function) |
| `pytest --cov=backend` | **271 passed**, 0 failed, 0 skipped, 12.4 s; backend coverage **99%** (4,046 statements, 58 missed) |
| `node --check` on frontend JS | 15 files, all clean |
| HTML sinks in `frontend/` (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`) | 0 |
| `ui_smoke.py` (mock server) | **29/29** checks, problems `[]` |
| `run_eval_suite.py --offline` | **30/30** passed |
| `build_deck.py` + PDF QA | 10 pages · 66,028 bytes (64.5 KB) · text on all 10 pages · no U+FFFD · 15 ₹ glyphs (DejaVu Sans) · no bank/employer names · `"ok": true` |
| Largest Python file | 278 lines (`backend/prewarm_fastpath.py`); every file ≤ 280 |
| Runtime `requirements.txt`, `Dockerfile` | unchanged since `a2502ec`; `reportlab==5.1.3` and `pypdf==7.2.0` are in `requirements-dev.txt` only; `docs/` and `scripts/` are in `.dockerignore` |
| Secrets | no `.env` or key files tracked; the only key-shaped strings are fake fixtures in `tests/test_guardrails.py` |
| Go-live commands | `scripts/gcp_up.py`, `scripts/generate_sim_audio.py`: no diff since `a2502ec` |

## Evals 25-30 (offline evidence)

| # | Scenario | Evidence |
|---|---|---|
| 25 | SME ring-fence, STP, MWP | C006: ₹4,00,000 working capital in volatile products; ₹12,00,000 inflow → STP over 12 months; term cover not under MWP Act; client view jargon-free |
| 26 | NFO myth, thematic cap, 12% SWP, sprawl, anchoring | all four sub-checks ok |
| 27 | Pre-warm brief | 3 lines in 0.58 ms, no names; `prewarm_hit` true; reset → next session false |
| 28 | Fast path | card at event 6, before the first whisper at event 17 (0.382 ms); upgraded in place by the tool; interim scrubbed; stale card dropped |
| 29 | What-if | projection ₹13,04,046 = `wealth_math` to the rupee; CAGR 15 and SIP -100 → 422; CRM and outbound checks unchanged |
| 30 | Audit packet | HTTP 200 with CSP, no-store, nosniff; `<script>` escaped; (checked, leaks) = (8, 0); unknown id → 404 |

## Milestone 4 deliverables

- **Deck:** `docs/NiveshVaani_Prototype_Deck.pdf`, 16:9, 10 slides: title · frontline reality and B30 figures · ear-vs-screen wedge · 1:50 walkthrough · Google Cloud/Gemini architecture · systems and latency · IC engine · Zero-PII and compliance · verification and economics (from `eval_report.json`, badged offline) · roadmap and links.
  Code: `scripts/deck_layout.py` (154 lines), `scripts/deck_slides.py` (161), `scripts/deck_content.py` (200), `scripts/build_deck.py` (126). Flags: `--eval-json --live-url --repo-url --video-url --linkedin-url --live-latency-summary --live-cost-summary --tests-summary`. Unset stamps print `[Live Cloud Run Stamp Pending — Tonight]`. QA failure exits 1. `tests/test_deck.py` adds 3 tests (skipped if the dev libraries are missing).
- **`docs/SUBMISSION_FORM.md`:** all 7 dashboard fields, a Prototype Brief that fits the field's 1,024-character limit (953 bytes), a ~300-word long brief laid out along the 5 judging criteria, the deck rebuild command and a pre-submit checklist.
- **`docs/LINKEDIN_POSTS.md`:** Post #1 (Saturday, below) and Post #2 (Sunday) with `[STAMP]` slots. Plain text, no employer or bank names, no live latency claim.
- **README:** 30 scenarios, the 30-row eval table, 7 new feature-matrix rows, a Submission table with `[STAMP TONIGHT AFTER DEPLOY]` for live URL, video, LinkedIn URL and live latency, deck command, repo map.

## Things to know before you submit

1. **Protected modules.** `wealth_math.py` and `wealth_advisory.py` are untouched. `guardrails.py` gained a new 5th stage, `ic_screen` (+39 lines, Milestone 1); nothing existing changed. `pii_vault.py` gained only the read-only `outbound_audit_snapshot()` (+15 lines, Milestone 3).
2. **Tool count is 9 now** (`evaluate_ic_rules`), so three tests that counted 8 tools count 9.
3. **Extra modules** beyond the required list, to keep files under 280 lines: `wealth_ic_models.py`, `canvas_roman.py`, `what_if.py`, `scripts/region_probe.py`, `scripts/deck_content.py`.
4. **Slide 1 says "Swarit Sharma (Solo)"** as you wrote it. If the dashboard team has more than one member, change that line in `scripts/deck_slides.py` and rebuild.
5. **B30 figures** (1.69L B30 MFDs, 51% ARN holders, +38.6L Tier II investors) are yours; I didn't verify them, and slide 2 labels them "as supplied by the founder". Add a source if you have one.
6. **Slide 4** maps the six beats of the 1:50 Ludhiana flow. I couldn't find the official PS03 checkbox list in what I can read, so the slide doesn't claim to map it.
7. **Cost:** "< ₹50 per meeting vs ₹2,999 per seat" is a target. The code enforces ₹60 per session and ₹1,500 per day; the eval's ₹0.72 figure is the mock's estimate, not a real bill. Live cost and latency are stamps until tonight.
8. **Per-meeting Zero-PII counts** in the audit packet are deltas of process-wide counters, so parallel sessions on one instance can add to each other's numbers.
9. **Not run live:** the region comparison, every model name (`gemini-3.8-live`, `gemini-3.8-flash`, voices) and all latency. Nothing here claims live numbers.
10. **`docs/DEMO_CUE_SHEET.md`** still describes the earlier 1:50 script; it doesn't yet show the walk-in brief, what-if sliders, Client View or audit packet.

## Tonight, in order

1. `python scripts/gcp_up.py setup --project <ID>` → `python scripts/generate_sim_audio.py` → `python scripts/gcp_up.py deploy --project <ID>` (unchanged).
2. Copy the live URL, eval result and median latency from `build/eval_history/`.
3. Rebuild the deck with the flags in `docs/SUBMISSION_FORM.md`; check `"ok": true`.
4. Replace every `[STAMP TONIGHT AFTER DEPLOY]` in README, the form and Post #2.
5. Flip the repo to public, then submit the form before Sun 6 Dec, 11:59 PM IST.

## LinkedIn Post #1 (ready to post)

A mutual fund distributor in a Punjab town doesn't sell in a conference room. They sell across a shop counter, in Punjabi, with traffic outside and a client who trusts FDs and LIC more than any fund.

For the Build with Google Gemini hackathon I'm building Nivesh Vaani: an in-ear coach for that meeting, on the Gemini Live API and Google Cloud.

What I've learnt so far:

1. Two channels beat one. The distributor hears a whisper of 12 words or fewer. When it's time to show the client something, they turn the laptop and the screen shows only the client-safe half of the card: plain words, Gurmukhi with a roman line, and sliders for SIP, step-up and years.

2. The model never does the maths. A deterministic engine handles goal SIPs, risk as the lower of capacity and tolerance, and Indian product rules from FDs to SIF, PMS and AIF, plus the things a veteran checks: keeping a shop's working capital out of volatile funds, a safe SWP withdrawal rate, the "₹10 NAV is cheap" myth.

3. Client details never leave. Names, phone numbers and PAN become tokens before any call to Gemini, Vertex AI Search or ADK, and the name comes back only on the local screen.

4. Compliance sits in the loop. Ask for ₹50 lakh in PMS and the coach escalates to the branch head instead of pitching.

Offline today: 30 of 30 evaluation scenarios pass. The live run on Cloud Run is tonight, and I'll share real numbers after it. Everything in the demo is synthetic data.

Stack: Gemini Live API on Vertex AI, Google ADK, Vertex AI Search, Cloud Run, Firestore.

@Google Cloud @YourStory @Hack2skill
#BuildwithGemini
