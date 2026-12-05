# Handoff report · product-only run (Dec 5, 2026)

Built on `927c708`, `main`, repo **private**. Phase 0 plus four milestone commits, each gated with
`ruff check`, `ruff format --check` and the tests before committing. The three evening go-live
commands (`scripts/gcp_up.py setup`, `scripts/generate_sim_audio.py`, `scripts/gcp_up.py deploy`)
are byte-for-byte unchanged. Scope lock held: the deck builder, `docs/SUBMISSION_FORM.md`,
`docs/LINKEDIN_POSTS.md` and `docs/DEMO_CUE_SHEET.md` have no diff since `927c708`.

## Commits

| # | Commit | What | Tests | Eval | ui_smoke |
|---|---|---|---|---|---|
| 0+1 | `a30638c` | Phase 0 benchmark and synthetic data audit; closure engine (buying signals, stall recovery, starter SIP + 10% step-up, closure_plan card), trust banner and `evaluation_trace` on client cards, tax-slab what-if, Silent / Balanced / Active, Useful / Skip, four Quick-Capture chips, `GET /api/meetings/{id}/client-summary`, per-session Zero-PII counts | 287 | 30/30 | 29/29 |
| 2 | `d1c74c9` | ADK specialists off the live path: Math & Suitability Verifier, Fairness / Anti-Gyan / SEBI Critic (max 2 revisions), anonymised branch coaching; Tab 2 specialist badge | 296 | 30/30 | 29/29 |
| 3 | `9c1dabb` | Quiet private-banking editorial restyle, controls, Check-the-Math drawer, Ready-to-Close strip, side-by-side Take-Home and Audit Packet exports | 296 | 30/30 | 29/29 |
| 4 | `d8a5ca7` | Evals s31-s34 (`eval_product_scenarios.py`, `eval_data_audit.py`), ui_smoke product contract (`ui_product_checks.py`), `tests/test_data_audit.py`, README counts | 297 | 34/34 | 37/37 |
| - | this commit | This report | 297 | 34/34 | 37/37 |

## Final gates (observed at `d8a5ca7`, rerun after the commit)

| Gate | Result |
|---|---|
| `ruff check .` | All checks passed! |
| `ruff format --check .` | 155 files already formatted |
| McCabe C901 ≤ 10 (`ruff check --select C901 .`) | All checks passed! Highest complexity is 9 |
| `pytest --cov=backend --cov-report=term-missing` | **297 passed in 12.81s**, 0 failed; `TOTAL 4599 68 99%` |
| `node --check` on frontend JS | 16 files (`frontend/js/*.js` + `sw.js`), all clean |
| HTML sinks in `frontend/` (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`) | 0 |
| `ui_smoke.py` against the mock server | **37/37** checks, problems `[]` |
| `run_eval_suite.py --offline` | **34/34 passed** |
| Largest Python files | 278 (`backend/prewarm_fastpath.py`), 277 (`backend/post_meeting.py`), 276 (`backend/session.py`); every file ≤ 280 |
| `requirements.txt`, `Dockerfile` | no diff since `927c708`; no new GCP service |
| Protected modules | `wealth_math.py`, `wealth_advisory.py`, `guardrails.py`: no diff. `pii_vault.py`: +17 lines, additive only (per-session outbound counters, `AUDIT_SCOPE` ContextVar, `_tally`); scrub and refuse logic untouched |
| Secrets | no `.env`, key or credential file tracked; key-pattern grep over `927c708..HEAD` patches: 0 hits |
| Go-live commands | `scripts/gcp_up.py`, `scripts/generate_sim_audio.py`: no diff |
| Scope-locked files | `scripts/build_deck.py`, `docs/SUBMISSION_FORM.md`, `docs/LINKEDIN_POSTS.md`, `docs/DEMO_CUE_SHEET.md`: no diff |

## awesome-llm-apps patterns (full notes in `docs/AWESOME_LLM_BENCHMARK.md`)

Read in a cloud browser: the ADK crash course README, the insurance claim live agent team README,
the customer support voice agent README and the finance agent team source. The site refused the
automated fetcher, and only those READMEs (not their code) were read for the ADK and insurance
examples.

**Adopted**

1. Live front agent, deterministic background team. `/ws/live` never waits on a specialist; the
   specialists run on the post-meeting and Branch Insights paths, cached per draft hash.
2. Typed state contracts. Every specialist reads and writes a strict Pydantic v2 model
   (`extra="forbid"`); mock and ADK paths return the same model, so the evals cover both.
3. Draft → Critique → Improve with an explicit stop. The critic revises at most twice and records
   `revisions_made`; the verifier is pure maths.
4. Escalate the unknown. A failed or timed-out specialist returns a typed "needs human review"
   verdict, the badge shows it, and nothing goes to the client.

**Rejected**

| Pattern | Why not |
|---|---|
| Full history in every agent context | context bloat and PII spread; specialists get CLIENT_REF-tokenised, field-scoped inputs |
| Second agent framework (Agno, AgentOS, Streamlit) | runtime weight; FastAPI + ADK already cover it |
| Hosted vector DB, crawler, third-party TTS | new paid services and outbound data; corpus stays local |
| LLM on the live voice path | seconds of latency on a whisper that must land inside a pause |
| Parallel LLM fan-out per turn | multiplies spend against the ₹60 session cap |
| `debug_mode=True` and SQLite in the request path | logs raw prompts |

## Audit findings and fixes

**Fixed (Phase 0 / M1, `scripts/synthetic_audit.py`)**

- EMI without a loan on C002 and C010, and a loan without an EMI on C009: made consistent.
- C003 retiree: SWP corpus and income profile corrected; C008 child-education goal without
  dependents fixed; C007 equity experience aligned with holdings; cash holdings added.
- Every client now carries `tax_slab_pct` (matching income) and prior notes.
- Cue [1] label in `index.html` now matches the locked audio.
- Plain bank and person name lists replaced by a hashed name guard.
- s34 now proves it: 4 archetypes, 10 clients with 0 inconsistencies, 26 core docs all reachable
  by their own keywords, 0 dangling citations, 40 insight seeds linked, cue beats 1-4 aligned, and
  no PAN / phone / email strings in docs, meetings, prompt cards or the mock script.

**Found, not fixed (needs your call)**

- Beat [1] audio says 14 lakh over 15 years, but C001's CRM goal is 8 lakh over 5 years. The audio
  is locked, so only the label was corrected.
- The trust banner said personal details "never leave this device", which overstated it for a
  server-hosted app. Changed on your yes to "never reach any AI service" (see the follow-up below).
- The portfolio_benchmark card's Check-the-Math trace shows the FD formula with doc CFP-ALLOC-01;
  an allocation trace would fit better.
- CFP-DISC-01, WM-TRUTH-02 and WM-TRUTH-03 are cited by no deterministic rule; they are reachable
  only through retrieval.
- LIC stays as the everyday vernacular insurer word in prompts. Bank lists remain only in the
  scope-locked deck files.
- Model names (`gemini-3.8-live`, `gemini-3.8-flash`, the voices) stay env-configurable and
  unverified against a live project.

## How the frontend-design skill was applied

- **Brief first.** The palette was pinned by the brief (#F7F5F0 paper, #FFFFFF card, #16191D ink,
  #184E3B forest, #B47B2B brass, #A63D2F terracotta), so it was followed exactly; ink-2, rule and
  brass-ink were derived. Cream + serif + terracotta is a known generic tell, noted and accepted
  because the brief asked for it.
- **One bold element.** The trilingual Client View heading (English serif, roman italic, native
  script in forest) carries the personality; everything around it is quiet.
- **Structure is information.** A single white sheet with a 2px brass rule sets hierarchy instead of
  card stacks and shadows (there are none). Numbered markers appear only on real sequences: the
  tabs, the SPIN strip and the closure ladder.
- **Type.** Offline serif stack (Charter, Iowan, Cambria, Georgia) for headings and figures,
  geometric sans (Avenir Next, Century Gothic, Segoe UI, Noto Gurmukhi / Devanagari) for body,
  tabular numerals throughout. Labels are sentence-case serif, not tracked all-caps eyebrows. No
  middle dots or "→" in new copy.
- **Brass never carries text.** It is used for rules and marks only (3.3:1). Measured contrast:
  ink/paper 16:1, ink-2/paper 7.4:1, forest/white 9.6:1, terracotta/white 6.3:1, brass-ink/paper
  5.4:1; the placeholder was darkened to #676C71 after measuring 4.27:1.
- **Quality floor.** Breakpoints at 1100 / 860 / 560 px, visible focus, WAI-ARIA radio groups with
  roving tabindex, reduced motion respected, no inline styles, `createElement` + `textContent` only.
- **Not done.** No pixel screenshots: the Playwright browser download is blocked in this
  environment and was not worked around. Review was by markup, contrast maths and ui_smoke.

## Evals 31-34 (offline evidence)

| # | Scenario | Evidence |
|---|---|---|
| 31 | Trust banner, check-the-math, tax-slab what-if, safe take-home | banner en / hi / pa / roman; 4/4 client cards carry a trace with a ruled-out option; FD real return -2.87% at the 30% slab vs -2.22% at 20%; ₹6,000 with 10% step-up projects ₹5,81,508, matching wealth_math; take-home HTTP 200, escaped, CSP none |
| 32 | Starter-SIP nudge, closure card, Silent, Skip, Quick-Capture | nudge "Buying signal—lock ₹5,000 starter SIP + 10% step-up today; confirm nominee." (11 words); closure card kept under Silent with 0 spoken whispers; 1 objection whisper after Skip; capture note stored as "Call [REDACTED_PHONE], PAN [REDACTED_PAN]" |
| 33 | Per-session audit packets, math, gyan trim, insights | two concurrent sessions: packets A 9 checked / 0 leaks, B 17 / 0; specialists verified; tampered ₹ figure flagged as mismatch; gyan sentence trimmed; insights 40 → 42 meetings, critic pass 100.0% |
| 34 | Archetypes, docs, cues, insight seeds, no bank / PII strings | see the audit section above |

Against Cloud Run, s33 runs its two sessions one after the other and calls the critic in-process.

## Open for you

1. 7 PM: run the three go-live commands, then smoke-test the live URL.
2. Rebuild the deck with the live stamps, refresh the form, record the video.
3. Flip the repo public, post on LinkedIn and submit (all yours).

## Follow-up: trust banner wording (`fd1cafb`)

On your yes, the Client View trust banner now reads "your personal details never reach any AI
service" in English, with matching Punjabi and Hindi lines (`backend/fairness_views.py`). The roman
line had no privacy clause and is unchanged. `tests/test_closure_fairness.py` asserts the new wording
and that no "device" claim remains in any language.

| Gate | Result |
|---|---|
| `ruff check .` / `ruff format --check .` | All checks passed! / 155 files already formatted |
| `pytest --cov=backend` | **297 passed in 13.05s**; `TOTAL 4599 68 99%` |
| `run_eval_suite.py --offline` | **34/34 passed** |
| `ui_smoke.py` | **37/37**, problems `[]`; `/api/config` serves the new English line |
| Locked files, go-live commands, `requirements.txt`, `Dockerfile` | no diff since `927c708` |

The scope-locked deck still has a slide titled "Client details never leave"
(`scripts/deck_content.py`). Worth softening to "never reach any AI service" when the deck is
rebuilt tonight; it was not touched in this run.
