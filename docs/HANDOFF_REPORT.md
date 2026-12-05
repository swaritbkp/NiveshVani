# Handoff report · adoption run (Dec 5, 2026)

Built on `fd1cafb` (main was `03029c4`, a docs-only commit on top of it), `main`, repo **private**
(GitHub API `private: true` after the last push). Four milestone commits, each gated with
`ruff check`, `ruff format --check` and the tests before committing. `scripts/gcp_up.py`,
`requirements.txt` and `Dockerfile` are byte-for-byte unchanged. Scope lock held: no diff in
`scripts/build_deck.py`, `scripts/deck_*.py`, `docs/SUBMISSION_FORM.md`, `docs/LINKEDIN_POSTS.md`
or `docs/DEMO_CUE_SHEET.md`. Protected modules (`pii_vault.py`, `wealth_math.py`,
`wealth_advisory.py`, `guardrails.py`) have no diff.

## Commits

| # | Commit | What | Tests | Eval | ui_smoke |
|---|---|---|---|---|---|
| 1 | `e8b134d` | Beat [1] aligned to C001's 8 lakh / 5 year goal (mock beat, TTS line, cue label, app default, s1); allocation-drift Check-the-Math trace for portfolio_benchmark; `backend/client_proof.py` (cost of waiting, 20% dip stress test) and `POST /api/wealth/client-proof`; cost of waiting on goal cards | 309 | 34/34 | 37/37 |
| 2 | `ef7b290` | `backend/walkin_intake.py`: zero-PII walk-in (alias + figures only, memory-only overlay, C901-C999, reset clears it); NV commitment receipt (`NV-` + 8 hex of SHA-256 over 11 canonical terms) on approve, the take-home and the audit packet; take-home in en_roman / pa / hi; WhatsApp variants | 325 | 34/34 | 37/37 |
| 3 | `a5a4e60` | UI: + New Walk-In dialog, Client View script switcher, dip test and cost-of-waiting panel, receipt pill, Copy WhatsApp Recap, judge tour strip, Session X-Ray (`GET /api/session/{id}/xray`) | 327 | 34/34 | 37/37 |
| 4 | `89272ae` | Evals s35-s38 (`scripts/eval_adoption_scenarios.py`), ui_smoke adoption contract (`scripts/ui_adoption_checks.py`), walk-in record fix, service-worker shell, README counts | 330 | 38/38 | 45/45 |
| - | this commit | This report | 330 | 38/38 | 45/45 |

## Final gates (observed at `89272ae`)

| Gate | Result |
|---|---|
| `ruff check .` | All checks passed! |
| `ruff format --check .` | 165 files already formatted |
| McCabe C901 ≤ 10 (`ruff check --select C901 .`) | All checks passed! Highest complexity is **9** (one function) |
| `pytest --cov=backend --cov-report=term-missing` | **330 passed in 13.65s**, 0 failed; `TOTAL 4929 72 99%` |
| `node --check` | 21 files (`frontend/js/*.js` + `sw.js`), all clean |
| HTML sinks in `frontend/` (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`) | 0 |
| `ui_smoke.py` against the mock server | **45/45** checks, problems `[]` |
| `run_eval_suite.py --offline` | **38/38 passed** |
| Largest Python files | 279 (`backend/prewarm_fastpath.py`), 277 (`backend/post_meeting.py`), 276 (`backend/session.py`); every file ≤ 280 |
| `requirements.txt`, `Dockerfile`, `scripts/gcp_up.py` | no diff since `fd1cafb` |
| `scripts/generate_sim_audio.py` | one line changed in M1: the Beat [1] TTS text now says 8 lakh in 5 years, as the spec asked. Rerun it tonight so the WAV matches |
| Scope-locked files, protected modules | no diff since `fd1cafb` |
| Secrets | no `.env`, key or credential file tracked; key-pattern grep over `fd1cafb..HEAD` patches: 0 hits |

## Sample: client proof for Gurpreet's ₹8L / 5-year goal

`POST /api/wealth/client-proof` with 8% inflation, 12% assumed CAGR, ₹5,000 SIP and a 10% step-up:

| Output | Value |
|---|---|
| Inflation-adjusted target | ₹11,75,462 |
| Start today | ₹14,494/mo |
| Wait 12 months | ₹19,266/mo (+₹4,772/mo; ₹55,128 more paid in overall) |
| Steady path corpus | ₹4,84,590 |
| 20% dip in year 2 | ₹4,28,909 |
| Worst month vs steady | -20.1% |
| Extra units bought in the dip | +28.4% |
| Glide path | last 18 months moved to debt |

Client View line: "Start Today ₹14,494/mo vs Wait 12 Months ₹19,266/mo (+₹4,772/mo)". Every result
carries "Illustrative only, at an assumed return…". The call makes no LLM call and reads no client
record: s36 shows the outbound-check and cost counters unchanged.

## Sample: one NV receipt across the Take-Home and the Audit Packet

C001, ₹5,000 SIP, "Daughter's education", 8 lakh over 5 years, approved in-process:

| Surface | Receipt |
|---|---|
| Approve response | `NV-A359E9ED` |
| Take-home `?lang=en_roman` | `NV-A359E9ED` |
| Take-home `?lang=pa` (ਵਚਨ ਰਸੀਦ) | `NV-A359E9ED` |
| Take-home `?lang=hi` (प्रतिबद्धता रसीद) | `NV-A359E9ED` |
| Audit packet | `NV-A359E9ED` |

Terms in the audit packet: agreed SIP 5000, step-up 10, goal "Daughter's education", 5 years, target
1175462, tax slab 30, binding risk "Moderately Conservative", cited CFP-ALLOC-01, CFP-IPS-01,
SEBI-BOUND-01, SEBI-COC-01, fs_flexi_cap, ruled out "Waiting for the full amount before starting",
consent not_recorded, approved 2026-12-05T06:09:51+00:00. No name, phone, PAN or address is in the
terms. Changing any term changes the code; replaying the approval keeps the same code (tested).

## Evals 35-38 (offline)

| # | Scenario | Evidence |
|---|---|---|
| 35 | Beat [1], CRM and cue label agree on 8L/5y; drift trace | beat [1] (8, 5) in CRM, mock beat, TTS script and cue label; portfolio trace "Outside the ±5% band: Equity -17.6%, Debt +27.2%…", no FD formula; goal card "₹11,75,462 needed in 5 years" with cost of waiting |
| 36 | Client proof | figures above; 4 bad bodies (CAGR 14.5, dip 50, years 0, a `pan` field) → 422; counters unchanged |
| 37 | Walk-in round trip | C901 "Prospect K"; pan / phone → 422; pre-warm cached; benchmark +₹20,859/mo; live mock run 4 cards; packet 13 checked / 0 leaks; alias → CLIENT_REF; reset 200 and C901 gone |
| 38 | Receipt, recap, X-Ray | one receipt on 3 take-homes and the packet; CSP none, no-store, `<b>` in the goal escaped; 3 WhatsApp variants pass the critic with 0 revisions; X-Ray 11 checked / 0 leaks for the live session, packet 13 / 0 (it adds the 2 post-meeting drafting checks) |

s37 and s38 run the walk-in vault check and the critic in-process. s37 resets the demo, so against
Cloud Run it needs `EVAL_DEMO_RESET_TOKEN`.

## Found and fixed this run

- s37 caught a real bug: drafting a meeting for a walk-in failed with `KeyError: 'risk_profile'`.
  Walk-in records now carry `risk_profile` (same labels as the CRM), occupation and zero cover / EMI
  fields; a test drafts and approves a walk-in end to end.
- The service worker shell did not list the five new modules; added, cache bumped to v9.
- The sample alias was "SME Prospect", which would have tokenised the word "SME" in outbound text;
  now "Prospect K".

## Open for you

1. **Beat [4] (needs your call).** With Beat [1] at 8L / 5y the whisper suggests about ₹9,900/mo, but
   Beat [4] still confirms "3,000 di thaan 2,500" and its label says SIP 2500. Say the word and I'll
   move Beat [4], its TTS line, label and tests to a matching figure; otherwise it stays as a
   deliberate "starter SIP" story.
2. The walk-in brief shows "FD above DICGC ₹5L at one bank" because the single FD row has no issuer
   split. Accepted as a conservative flag.
3. Tonight: rerun `scripts/generate_sim_audio.py` (Beat [1] text changed), then deploy and smoke-test.
   Soften the deck slide "Client details never leave" at the rebuild.
4. Flip the repo public, post on LinkedIn and submit (all yours).
