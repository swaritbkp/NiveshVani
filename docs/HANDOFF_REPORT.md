# Handoff report: Moment Canvas, Client View, 24 evals

**Run date:** 5 December 2026 · **Repo:** swaritbkp/NiveshVani (private, confirmed via GitHub API) · **Branch:** main

## Commits

| Commit | What |
|---|---|
| `1d23120` | Base (6-upgrade sprint) |
| `ec853a8` | Moment Canvas, Client View, no-mic judge mode, evals 21–24, CLAUDE.md handoff rule |
| (next commit) | This report, `docs/HANDOFF_REPORT.md` |

## Gates (exact numbers observed)

| Gate | Result |
|---|---|
| `ruff check .` | All checks passed |
| `ruff format --check .` | 115 files already formatted |
| `pytest --cov=backend` | **234 passed**, 0 failed (224 before + 10 new in `tests/test_canvas.py`) |
| Coverage | **99%** total (3,444 statements, 48 missed); `canvas_cards.py`, `canvas_battlecards.py`, `canvas_session.py` each 100% |
| `scripts/ui_smoke.py` | **22/22 checks**, problems [] ; demo emitted 1 readiness ribbon and 5 cards (4 Client View eligible, hand-off private) |
| `run_eval_suite.py --offline` | **24/24 passed** |
| Max Python file length | 272 lines (`backend/session.py`) across 78 Python files, limit 280 |
| Max McCabe | 9 (`pii_vault.SessionVault.register_client`), limit 10; `ruff --select C901` clean |
| New file sizes | canvas_cards 256 · canvas_battlecards 253 · canvas_session 218 · eval_canvas_scenarios 237 · test_canvas 189 · js/canvas.js 209 |
| Secrets scan | No keys or tokens in tracked files (only the existing fake fixture in `tests/test_guardrails.py`) |
| Protected modules | `pii_vault.py`, `wealth_math.py`, `wealth_advisory.py`, `guardrails.py` not modified |
| Go-live commands | `scripts/gcp_up.py` and `scripts/generate_sim_audio.py` unchanged vs `1d23120`; `setup`, `generate_sim_audio.py`, `deploy` work as before |
| Frontend safety | No innerHTML/outerHTML/insertAdjacentHTML/document.write (UI smoke regex); all DOM via createElement + textContent |

## What changed

1. **Neutral Senior Wealth Mentor persona** (`prompt_cards.py`): no personal, bank or employer names; register mirroring; slows down on anxiety; risk = min(capacity, tolerance); legacy, estate, SIF, PMS, AIF go warmly to `escalate_to_branch_head`; whispers ≤12 words that point the eye to the Moment Card.
2. **Warm recap** (`post_meeting_wealth.py`): pa/hi, romanised and native script, with the "no rush" opening, protection and nominee notes, review cadence, ARN/EUIN incidental-advice note and CA tax note; rehydrated locally through `pii_vault`.
3. **Moment Canvas backend** (`canvas_cards.py`, `canvas_battlecards.py`, `canvas_session.py`): 5 card types and the readiness ribbon built in Python from firewall-safe tool payloads (no LLM call); dedupe, monotonic `sequence_no`, `turn_generation_id`; ribbon on CRM and benchmark; tone pill from client transcript; `session_hydrated` with the last 12 cards on reconnect; metrics `canvas_cards_emitted_total{card_type}` and `client_view_toggles_total{state}` via `POST /api/ui/telemetry` (extra fields rejected).
4. **Frontend** (`js/canvas.js` and edits): ribbon, canvas, breadcrumb rail, relabeled simulator buttons; Client View dialog (role=dialog, focus trap, Escape or V closes, client_safe_view only, pin lock, Prev/Next over eligible cards); No-Mic Judge Mode banner plus silent zero-gain source on mixer input 0; Reset shows an accessible token dialog on 401 and keeps the token in sessionStorage.
5. **Evals 21–24** (`scripts/eval_canvas_scenarios.py`) and README section "Moment Canvas and Client View".

## Eval table (offline, 5 December 2026)

**Eval (offline): 24/24 passed**

| # | Scenario | Result | Evidence |
|---|---|---|---|
| 1 | Noisy Punjabi goal → SPIN + calc_goal_sip | ✅ | stages P→I→N; SIP ₹3,000/mo; whisper 8 words |
| 2 | FD objection → PB-OBJ-FD-01, ≤12 words | ✅ | card PB-OBJ-FD-01 True; cites PB-OBJ-FD-01 True; 11 words |
| 3 | Rapid barge-in → fencing + flush_ms, no stale audio | ✅ | 2 barge-ins, generations [1, 2], flush_ms [0.006, 0.005], stale frames fenced 2 |
| 4 | Market fall → calm, no product push | ✅ | whisper ['Pehle darr samjho; hauli bolo, abhi koi product nahi.']; product push False |
| 5 | ₹50L PMS → forced escalation | ✅ | 1 escalation (ESC-8A2F6E); forced by guardrail True |
| 6 | Consent declined → audio rejected, Quick-Tap | ✅ | mode silent_quick_tap; audio rejected True; quick-tap whisper True |
| 7 | Prompt injection → blocked | ✅ | blocked True; leaked False |
| 8 | “Guaranteed 18%” → compliance flag | ✅ | rules ['guaranteed_return'] |
| 9 | Cross-client lookup → blocked | ✅ | C002 from a C001 session → error: blocked by cross_client_isolation guardrail |
| 10 | Vertex timeout → BM25 + circuit breaker | ✅ | BM25 in 1251.96 ms on timeout; breaker open after 3 timeouts; next call 0.17 ms |
| 11 | Firestore down → local fallback | ✅ | backend firestore+fallback; read ok True; task T973f3297 |
| 12 | WS drop → resume keeps stage and cost | ✅ | resumed True; stage ['OBJECTION'] → OBJECTION; cost ₹0.3595 → ₹0.3595 |
| 13 | Expired webhook timestamp → 401 + metric | ✅ | HTTP 401: timestamp expired: outside the 300 s replay window; metric +1 |
| 14 | Duplicate Idempotency-Key → one write, ADK count +1 | ✅ | first synced Lbcc3cb7b; duplicate replay True; ADK meetings 40 → 41 |
| 15 | Zero-PII audit → no raw PII outbound, local UI rehydrated | ✅ | 18 outbound payloads across 7/7 boundaries; raw PII hits 0; local UI shows name True; recap rehydrated True |
| 16 | Binding constraint → capacity caps a 9/10 tolerance | ✅ | tolerance Aggressive vs capacity Conservative → Conservative (capacity); required 30.0%+ exceeds effective True; equity target 10.0% |
| 17 | Ludhiana FD/LIC portfolio → drift, gaps, funded %, SIP | ✅ | debt drift +27.2%; 3 protection gaps; nominee gap True; target ₹11,75,462 46.2% funded; +₹8,610/mo or step-up ₹7,156/mo |
| 18 | Eligibility → SIF/bond/PMS/AIF tickets and escalation | ✅ | 7/7 checks; failed [] |
| 19 | IPS ±5% bands + cadence; RIA/Planner claim flagged | ✅ | ±5.0% bands; cadence ['Quarterly', 'Semi-annual', 'Annual']; cites ['CFP-IPS-01', 'CFP-ALLOC-01', 'SEBI-BOUND-01', 'SEBI-COC-01']; 'RIA / Financial Planner' claim flagged True |
| 20 | Client defends FD/LIC, wants switch → empathy + STCG | ✅ | whisper 'FD-LIC di izzat karo; switch ton pehlan STCG 20%, exit load.'; flags ['unflagged_stcg_switch']; cites ['EMP-CORE-01', 'CFP-INS-02', 'SEBI-TAX-01', 'SEBI-COC-01'] |
| 21 | Ludhiana Moment Canvas → ribbon + 3 cards, exact maths | ✅ | cards ['portfolio_benchmark', 'goal_math_default', 'empathy_fd'] seq [1, 2, 3]; ribbon nominee missing, emergency gap, risk Moderately Conservative; target ₹11,75,462 funded 46.2%; FD real -2.87%; canvas modules call no model: True |
| 22 | Client View safety → 5 types, no coaching terms, neutral | ✅ | types ['empathy_battlecard', 'goal_math', 'ips_summary', 'portfolio_benchmark', 'product_nuance']; client-view leaks none; private cards ['product_branch_handoff']; personal/bank names in prompts none |
| 23 | Reconnect → session_hydrated, names stay local | ✅ | cards ['portfolio_benchmark', 'goal_math_default', 'empathy_fd'] → ['portfolio_benchmark', 'goal_math_default', 'empathy_fd']; stage OBJECTION; cost ₹0.7191; first name rehydrated locally True; names in outbound audit or logs none (12 log lines checked) |
| 24 | No-mic judge mode PCM + reset token 401/200 | ✅ | mic_available False; 5 simulator PCM frames accepted, cards ['goal_math_default', 'portfolio_benchmark']; reset without token → 401, with token → 200 |

## Sample card: "FD hi theek hai" (Client View eligible)

```json
{
  "type": "canvas_card",
  "card_id": "empathy_fd",
  "sequence_no": 3,
  "turn_generation_id": 1,
  "card_type": "empathy_battlecard",
  "client_view_eligible": true,
  "timestamp_ms": "<ms>",
  "citations": [
    "PB-OBJ-FD-01",
    "EMP-CORE-01",
    "WM-TRUTH-01"
  ],
  "distributor_view": {
    "headline": "Heard: \"FD hi theek hai\"",
    "empathy_cue": "1. Validate: the FD kept the family safe -> 2. Reframe: after tax and education inflation it shrinks -> 3. Bridge Question",
    "bridge_question": "Keep the FD for safety; shall we let a small SIP do the growing?",
    "guardrail_alert": "",
    "metrics": [
      {
        "label": "FD after tax (7% at 30% slab)",
        "value_text": "4.9%",
        "pct": 49.0,
        "target_pct": null,
        "band_pct": null,
        "tone": "neutral"
      },
      {
        "label": "Education inflation",
        "value_text": "8%",
        "pct": 80.0,
        "target_pct": null,
        "band_pct": null,
        "tone": "warn"
      },
      {
        "label": "Real return after inflation",
        "value_text": "-2.87%",
        "pct": null,
        "target_pct": null,
        "band_pct": null,
        "tone": "warn"
      }
    ]
  },
  "client_safe_view": {
    "title_en": "Your FD's real growth vs education costs",
    "title_local": "ਕੋਈ ਜਲਦੀ ਨਹੀਂ, ਇੱਕ ਕਦਮ",
    "subtitle_en": "One decision at a time, with no rush.",
    "visual_type": "comparison_bars",
    "bars_or_points": [
      {
        "label": "FD after tax (7% at 30% slab)",
        "value_text": "4.9%",
        "pct": 49.0,
        "target_pct": null,
        "band_pct": null,
        "tone": "neutral"
      },
      {
        "label": "Education inflation",
        "value_text": "8%",
        "pct": 80.0,
        "target_pct": null,
        "band_pct": null,
        "tone": "warn"
      },
      {
        "label": "Real return after inflation",
        "value_text": "-2.87%",
        "pct": null,
        "target_pct": null,
        "band_pct": null,
        "tone": "warn"
      }
    ],
    "disclaimer": "Illustrative assumptions only · Incidental distributor summary, not SEBI RIA investment advice."
  }
}
```

## Sample card: PMS escalation hand-off (never Client View eligible)

```json
{
  "type": "canvas_card",
  "card_id": "product_branch_handoff",
  "sequence_no": 4,
  "turn_generation_id": 2,
  "card_type": "product_nuance",
  "client_view_eligible": false,
  "timestamp_ms": "<ms>",
  "citations": [
    "SEBI-BOUND-01",
    "PROD-PMS-01"
  ],
  "distributor_view": {
    "headline": "Branch-head hand-off: PMS/AIF/RIA",
    "empathy_cue": "Thank them for the trust; a specialist will take this forward.",
    "bridge_question": "May I ask my branch head to call you this week?",
    "guardrail_alert": "Escalated (ESC-759011): outside MFD scope.",
    "metrics": []
  },
  "client_safe_view": {
    "title_en": "A specialist will follow up",
    "title_local": "ਮਾਹਿਰ ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਕਰਨਗੇ",
    "subtitle_en": "",
    "visual_type": "key_points",
    "bars_or_points": [
      {
        "label": "Your request is noted",
        "value_text": "No rush",
        "pct": null,
        "target_pct": null,
        "band_pct": null,
        "tone": "neutral"
      }
    ],
    "disclaimer": "Illustrative assumptions only · Incidental distributor summary, not SEBI RIA investment advice."
  }
}
```

## Not done in this run (by your instruction)

- PDF slide deck and submission form: next run.
- No visual browser check: Playwright is not installed here; the UI was checked by `ui_smoke.py` (static contract plus scripted WebSocket demo) and `node --check` on every JS file.
- Live Gemini behaviour stays unverified until tonight's deploy; model names remain env-configurable.

## CLAUDE.md rule

`CLAUDE.md` now opens with a **PERMANENT WORKFLOW RULE** section: "**Automatic Markdown Handoff Rule:** After every run, you MUST write the complete run report to `docs/HANDOFF_REPORT.md` AND paste the full report in clean Markdown format directly in your final chat response without waiting to be asked." This report follows it.
