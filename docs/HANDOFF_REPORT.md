# Handoff report · live Cloud Run & documentation stamp (Dec 6, 2026)

Built on `main` through `db536c2` (deployed to Cloud Run revision `nivesh-vaani-00007-pg9` at
`https://nivesh-vaani-plf2vjqcfa-uc.a.run.app`, region `us-central1`, project `niveshvani`). Repo
remains **private** (keep private until submission). Protected modules `pii_vault.py`, `wealth_math.py`,
`wealth_advisory.py` and `guardrails.py` are verified intact; no `backend/` or `frontend/` runtime code
is modified in this documentation and deck-stamp step.

## Commits

| # | Commit | What | Tests | Eval | ui_smoke |
|---|---|---|---|---|---|
| 1 | `6c9e2e4` | C001 one number path: `calc_goal_sip` carries the benchmarked net gap; Beat [4] 8,610 → 5,000 +10%; consent status flows into draft, record, NV terms, take-home and audit packet | 334 | 38/38 | 45/45 |
| 2 | `171720d` | Five tough households C002–C006, `tough_scenarios.py`, `tough_live.py`, Tab 1 "Test Client's Tough Case", pre-warm brief and chips, evals s39–s40 | 347 | 40/40 | 46/46 |
| 3 | `ecee8e1` | Offline deck polish, hashed bank/employer check in deck QA, cue sheet rewrite, submission docs synced | 348 | 40/40 | 46/46 |
| 4 | `709c9b4`–`db536c2` | Vertex `VERTEX_TEXT_LOCATION=global` split, live smoke probe, toggleable first-page Landing & Interactive User Guide (`Guide: ON/OFF`, `?guide=0`), PCM worklet sink & 96 kHz resampling, private-wealth UI upgrade & live Cloud Run verification (`nivesh-vaani-00007-pg9`) | 348 | 40 (s40 5/5 live) | 46/46 |
| - | this commit | Live metrics stamping, PDF deck rebuild, documentation sweep (`README.md`, `SUBMISSION_FORM.md`, `HANDOFF_REPORT.md`, `LINKEDIN_POSTS.md`) | 348 | 40 (s40 5/5 live) | 46/46 |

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

- Deck rebuilt: `docs/NiveshVaani_Prototype_Deck.pdf`, 10 pages, QA `"ok": true`.
- Slide 1 & Slide 10: stamped with live Cloud Run URL `https://nivesh-vaani-plf2vjqcfa-uc.a.run.app`;
  Slide 10 leaves `[PENDING_VIDEO_URL]` and `[PENDING_LINKEDIN_URL]` and removes duplicate footer text.
- Slide 2: crisp India B30 distribution footprint baseline (removed awkward founder-supplied phrasing).
- Slides 5, 6, 8, 9: stamped with verified live stack (`gemini-3.8-live` Despina `us-central1` +
  `gemini-3.8-flash` & Google ADK on Vertex AI `global`, Cloud TTS `pa-IN-Chirp3-HD-Achird`,
  Vertex AI Search `36/36` docs + local BM25 circuit breaker) and live Cloud Run telemetry
  (`whisper_ttft_ms` p50 `1,168.58 ms` / p95 `1,286.23 ms`, `tool_latency_ms` p50 `2.05 ms`,
  `barge_in_flush_ms` p50 `0.01 ms`, `prewarm_ms` p50 `21.09 ms`, live cost `~₹0.80 / session`
  across 41 live sessions, `348/348` pytest, `46/46` UI checks, `40` eval scenarios, `s40` 5/5 live
  with `0` PII leaks, `0` unsafe DOM sinks, `0` `>= WARNING` logs).
- `README.md`, `docs/SUBMISSION_FORM.md`, `docs/LINKEDIN_POSTS.md`, and this report aligned to the
  live Cloud Run revision `nivesh-vaani-00007-pg9` (`db536c2`), keeping only `[PENDING_VIDEO_URL]` and
  `[PENDING_LINKEDIN_URL]` for post-recording fill.
- The deck's author line "Swarit Sharma (Solo)" is the only real personal name, kept because the form
  needs it.

## Final gates & live Cloud Run verification (`nivesh-vaani-00007-pg9`, `db536c2`)

| Gate | Result |
|---|---|
| `ruff check .` (C901 ≤ 10) | All checks passed |
| `ruff format --check .` | Clean |
| `pytest` (`MOCK_LIVE=1 USE_LOCAL_STORE=1`) | 348/348 passed |
| Unsafe DOM grep (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`) in `frontend/` | 0 hits |
| `scripts/ui_smoke.py` | 46/46, problems `[]` |
| Eval harness (`run_eval_suite.py --offline`) | 40/40 passed |
| Live Cloud Run (`nivesh-vaani-00007-pg9`, `db536c2`) | `whisper_ttft_ms` p50 `1,168.58 ms` (p95 `1,286.23 ms`); `tool_latency_ms` p50 `2.05 ms`; `barge_in_flush_ms` p50 `0.01 ms`; `prewarm_ms` p50 `21.09 ms`; `~₹0.80/session` (41 sessions); `s40` 5/5 live (`0` PII leaks); `0` `>= WARNING` logs |
| `build_deck.py` + PDF QA | `"ok": true`; 10 pages, < 5 MB, ₹ glyphs rendered cleanly, no replacement glyphs, no bank/employer names |
| Secrets & visibility | Private repo; no `.env` tracked; zero real bank/employer names |

## Remaining post-recording steps

1. Record the 1:50 demo video using `docs/DEMO_CUE_SHEET.md` and upload it (`[PENDING_VIDEO_URL]`).
2. Publish the LinkedIn post (`docs/LINKEDIN_POSTS.md`) and grab its URL (`[PENDING_LINKEDIN_URL]`).
3. Rebuild the deck with `--video-url` and `--linkedin-url`, replace `[PENDING_VIDEO_URL]` and `[PENDING_LINKEDIN_URL]` in `README.md` / `docs/`, flip repo public, and submit.
