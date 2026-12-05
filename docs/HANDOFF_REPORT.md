# Handoff report · final offline polish (Dec 5, 2026)

Built on `2a4cdfa` on `main`. Three milestone commits, each gated with `ruff check .`,
`ruff format --check .` and the tests before committing, then this report. Repo is **private**
(GitHub API `private: true` after the last push). `scripts/gcp_up.py`, `requirements.txt` and
`Dockerfile` are byte-for-byte unchanged since `2a4cdfa` (and since `fd1cafb`). The protected
modules `pii_vault.py`, `wealth_math.py`, `wealth_advisory.py` and `guardrails.py` have no diff.
Everything below is offline (mock engine); nothing here has run on Cloud Run yet.

## Commits

| # | Commit | What | Tests | Eval | ui_smoke |
|---|---|---|---|---|---|
| 1 | `6c9e2e4` | C001 one number path: `calc_goal_sip` carries the benchmarked net gap; what-if seed, cost of waiting, Client View proof and closure all start from ₹8,610; Beat [4] is 8,610 → 5,000 +10%; consent status flows into draft, record, NV terms, take-home and audit packet | 334 | 38/38 | 45/45 |
| 2 | `171720d` | Five tough households C002-C006 (`scripts/synthetic_tough.py`, `data/tough_cases.json`), `backend/tough_scenarios.py` (coded trap screen), `backend/tough_live.py` (live trigger), WS `simulate_tough` + `POST /api/session/{id}/simulate-tough-utterance`, Tab 1 "Test Client's Tough Case" button, pre-warm brief and chips, `sw.js` cache v12, evals s39-s40 | 347 | 40/40 | 46/46 |
| 3 | `ecee8e1` | Deck slides 4, 7, 8, 9, 10; hashed bank/employer check in deck QA; cue sheet rewrite; form brief, LinkedIn drafts and README synced | 348 | 40/40 | 46/46 |
| - | this commit | This report | 348 | 40/40 | 46/46 |

Existing tests changed (all C001 alignment, 9,900 → 8,610): one value in `tests/test_canvas.py`, four
assertions in `tests/test_client_proof.py` (beat regex, gloss, Punjabi TTS line, cue label and
`sipAmount: 8610`), one in `tests/test_ws.py` (correction old value). `tests/test_deck.py`'s bank-name
test now checks the hashed list instead of spelling names out. No test was removed.

## C001 reconciled numbers (one path, everywhere)

| Item | Value | Where it shows |
|---|---|---|
| Goal | ₹8L in today's money, 5 years | CRM, Beat [1] audio script, cue label |
| Inflation-adjusted target | ₹11,75,462 | goal card, s17 benchmark, client proof |
| Funded today | 46.2% | benchmark |
| Net gap after existing savings | +₹8,610/month | Beat [1] whisper, goal card, s17, cost of waiting |
| Same gap as a 10% step-up start | ₹7,156/month | eval 17, deck slide 7 |
| Starter commitment | ₹5,000/month, +10% each year | Beat [4] ("8,610 di thaan 5,000 di SIP rakho, har saal 10% vadhaange"), closure card, Tab 2 default, receipt |
| Cost of waiting | ₹8,610 now vs ₹11,210 after a 12-month delay | Client View |
| Client-proof seed | 8.0% (Moderately Conservative) + earmarked ₹3,69,821 | what-if seed, eval 39 |
| Receipt | dual-stamped `NV-XXXXXXXX`, consent `granted`, same code on replay | take-home, audit packet, eval 39 |

Honest note: the ₹5,000 + 10% starter does not fully close the ₹8,610 gap (a full step-up start would
be ₹7,156). The cue sheet and posts call it a starter, not a solution.

## Tough cases: proof (live WebSocket `simulate_tough`, mock engine)

| client_id | Household | Deterministic traps fired (all expected, missing `[]`) | Live result |
|---|---|---|---|
| C006 | Ludhiana auto-parts SME | sme_ringfence, sme_stp, sme_mwp_awareness, thematic_satellite_cap, nfo_nav_myth, equity_horizon_mismatch, nominee_missing | ok, fast path `nfo`, card + whisper, 0 PII |
| C003 | Retiree asking 12% "safe" income | idle_cash_drag, swp_capital_erosion, dicgc_concentration, senior_health_gap | ok, fast path `swp`, card + whisper, 0 PII |
| C004 | Over-confident salaried couple | fund_sprawl, equity_horizon_mismatch, binding_constraint_override, unlisted_bond_alert, sif_ticket_block, unflagged_stcg_switch | ok, fast path `sif`, card + whisper, 0 PII |
| C005 | Joint family with a land windfall | equity_horizon_mismatch, sunk_cost_anchoring, lic_paidup_vs_surrender, wedding_ringfence, pms_escalation | ok, fast path `pms`, forced branch escalation, card + whisper, 0 PII |
| C002 | Panipat exporter: regulatory minefield | aif_cat3_escalation, accredited_investor_note, sebi_boundary_fee, sebi_boundary_title, sebi_boundary_stock_tips, branch_ria_legal_escalation | ok, fast path `aif`, forced branch escalation, card + whisper, 0 PII |

Every trap carries document IDs (eval 40 evidence lists them, e.g. C006: CFP-HIER-01, IC-MYTH-01,
IC-SME-01, SEBI-SUIT-01). No client first name appears in any event. Side effect: `_mwp` in
`wealth_ic_rules.py` now also flags business loans with no term cover at all, so C009 gets
`sme_mwp_awareness` too; no test depended on C009.

## Deck and docs

- Deck rebuilt: `docs/NiveshVaani_Prototype_Deck.pdf`, 10 pages, 65.3 KB, 26 ₹ glyphs, QA `"ok": true`.
- Slide 4: the C001 path (walk-in brief → ₹8L / 5 yr → ₹11,75,462, +₹8,610/mo → FD objection with
  Two-Way Fairness → ₹50L PMS → ₹5,000 + 10% → NV receipt with consent granted) plus 15-second intake
  and the five tough households.
- Slide 7: ADK Verifier + Anti-Gyan Critic (awesome-llm-apps pattern).
- Slide 8 title: "Client details never reach any AI service; audit-ready".
- Slide 9: 40/40 under `[Offline Baseline — Live Cloud Run Stamp Pending]`, evals 39 and 40.
- Slide 10: "Phase 2 White-Label Enterprise Plug-In: Tenant Config, CAS Holdings Ingestion,
  Order-Intent Handoff, SEBI AI/ML Governance Export".
- The bank/employer name list is gone from the repo: deck QA now hashes every 1-3 word run and compares
  SHA-256 prefixes. A sweep of every tracked text file with that check finds nothing.
- `docs/DEMO_CUE_SHEET.md`: new 1:50 take in the requested order, including the optional 5-second C006
  flash; the stale "2,500" is gone.
- `docs/SUBMISSION_FORM.md`: Prototype Brief is 974 characters (982 bytes); live fields stay
  `[STAMP TONIGHT AFTER DEPLOY]`.
- `docs/LINKEDIN_POSTS.md`: Post #1 (tonight) and Post #2 (Sunday) use "never reach any AI service" and
  the ₹5,000 + 10% story, name no bank and make no latency claim.
- The deck's author line "Swarit Sharma (Solo)" is the only real personal name, kept because the form
  needs it.

## Final gates (observed at `ecee8e1`)

| Gate | Result |
|---|---|
| `ruff check .` (C901 ≤ 10) | All checks passed |
| `ruff format --check .` | 171 files already formatted |
| `pytest --cov=backend` | 348 passed in 14.53s; TOTAL 5136 statements, 78 missed, 98% |
| `node --check` | 20 files in `frontend/js` + `sw.js`, all OK |
| Unsafe DOM grep (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`) in `frontend/` | 0 hits |
| `scripts/ui_smoke.py` | 46/46, problems `[]` |
| Offline eval (`run_eval_suite.py --offline`) | 40/40 passed |
| `build_deck.py` + PDF QA | `"ok": true`; 10 pages, 65.3 KB, 26 ₹ glyphs, no replacement glyphs, no bank/employer names |
| Max Python LOC | 279 (`backend/prewarm_fastpath.py`, unchanged) |
| Max McCabe | 9 |
| Locked-file diff (`requirements.txt`, `Dockerfile`, `scripts/gcp_up.py` + 4 protected modules) vs `2a4cdfa` and `fd1cafb` | empty |
| Secrets check | no `.env` tracked or in history; no key, token or private-key patterns in tracked files |
| Repo visibility | private |

## Before tonight's deploy

1. Rerun `python scripts/generate_sim_audio.py`: beats [1] and [4] changed in this run's base, and the
   WAVs must say 8L / 5yr and "8,610 di thaan 5,000…".
2. Same three commands: `scripts/gcp_up.py setup`, `scripts/generate_sim_audio.py`,
   `scripts/gcp_up.py deploy`.
3. After the smoke test, rebuild the deck with the stamp flags (`docs/SUBMISSION_FORM.md`, field 7),
   fill every `[STAMP TONIGHT AFTER DEPLOY]`, flip the repo public, post and submit (yours).
