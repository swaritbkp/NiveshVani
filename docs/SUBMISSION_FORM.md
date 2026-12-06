# Hack2skill submission form · copy-paste entries

- **Team Name:** `BilotaAI`
- **Solo Builder:** `Swarit Sharma`
- **Live Cloud Run Revision:** `nivesh-vaani-00009-7g2` (commit `7530814`, `us-central1`)

Deadline: Sunday 6 December 2026, 11:59 PM IST (Prototype Development Phase). Every field is
required. Live Cloud Run metrics and URL below are stamped from revision `nivesh-vaani-00009-7g2`
(`7530814`). Demo video: https://www.youtube.com/watch?v=Zg141Ye9JWU.
The repo is kept `PRIVATE` until final public submission flip.

## The 6 Hack2skill Copy-Paste Fields

**1. Challenges (dropdown)**

```text
PS03 Customer & Frontline Voice Agents
```

**2. Prototype Brief (`942` characters, `952` bytes — under the `1,024`-char cap)**

```text
Nivesh Vaani is a Punjabi-first in-ear coach for mutual fund distributors in B30 towns (BilotaAI). Gemini Live API on Vertex AI (native audio, NON_BLOCKING tools, session resumption) hears Punjabi or Hinglish and whispers <=12 words; turning the laptop opens a jargon-free Client View. Deterministic wealth math computes every rupee: ₹8L in 5y becomes ₹11,75,462 (+₹8,610/mo gap), closed via ₹5,000 starter SIP + 10% yearly step-up. Two-Way Fairness adds Check-the-Math, interactive FD tax-slab toggle, 20% dip test and waiting cost. Includes 15s walk-in intake, PMS/AIF escalation, 5 live tough households (C002-C006), ADK Verifier + Anti-Gyan Critic, Zero-PII firewall, consented NV receipt and audit packet. Cloud Run, Firestore, ADK, Vertex AI Search (36/36 docs); BigQuery dropped for DPDP data minimization. Verified: 373/373 pytest (98% cov), 47/47 UI smoke, 40/40 evals (0 PII), 2.87-6.61s Tab 2 draft, ~₹0.80/session. Synthetic data.
```

**3. Working prototype link**

```text
https://nivesh-vaani-plf2vjqcfa-uc.a.run.app
```

**4. GitHub public repository link**

```text
https://github.com/swaritbkp/NiveshVani
```

**5. Demo video link**

```text
https://www.youtube.com/watch?v=Zg141Ye9JWU
```

**6. Share your build journey (`956` characters, `960` bytes — under the `1,024`-char cap)**

```text
Built solo as BilotaAI (Swarit Sharma) on GCP credits for B30 mutual fund distributors who counsel across noisy shop counters in Punjabi and Hinglish. I split the stack between us-central1 (Cloud Run, Firestore, gemini-3.8-live with tuned VAD and generation-fenced barge-in) and Vertex global (gemini-3.8-flash + Google ADK LlmAgent) plus 36/36 Vertex AI Search docs. Rather than letting LLMs guess rupee math, a deterministic wealth engine computes every SIP, tax-slab FD return and stress test. Post-meeting, an asyncio.gather multi-agent pipeline runs Gemini highlights alongside an ADK Verifier and Anti-Gyan Fairness Critic. For strict DPDP data minimization, I intentionally dropped BigQuery—keeping one Firestore audit boundary behind a Zero-PII firewall with zero raw audio stored. Hardened to 373/373 pytest (98% cov), 47/47 UI checks, 40/40 evals (0 PII leaks), 2.87-6.61s live Tab 2 drafts, ~₹0.80/session. Build post: https://lnkd.in/p/g6sSNu2k
```

---

## Prototype deck upload (PDF, max 5 MB)

`docs/NiveshVaani_Prototype_Deck.pdf` (18 slides, Build with Gemini template, QA `"ok": true`, under 5 MB). The final links are the defaults, so a rebuild needs no flags:

```bash
pip install -r requirements-dev.txt
python scripts/run_eval_suite.py --offline
python scripts/build_deck.py   # python-pptx deck, PDF via PowerPoint or LibreOffice, QA
```

## Privacy & Pilot Roadmap Architecture Note

- **BigQuery intentionally dropped:** BigQuery was deliberately removed from the live stack due to domain-based data privacy and DPDP data-minimization rules. Client meeting records stay inside a single Firestore audit boundary behind `backend/pii_vault.py` with zero analytics warehouse replication of client meeting records and zero raw audio stored.
- **Pilot Roadmap:** Vertex AI Agent Engine **Memory Bank** (cross-meeting memory beyond Firestore records) and **Model Armor** (managed template swap for the local 4-stage `backend/guardrails.py` firewall) remain clearly tagged as *Pilot Roadmap* items.

## Longer brief (about 300 words, for the video description or the README)

Mutual fund distributors in B30 towns sell in Punjabi or Hinglish, across a shop counter, to clients
who trust FDs and LIC and fear a market fall. Their training is in English, in a classroom. Nivesh
Vaani puts the help where the meeting happens: in one earbud and on the laptop screen.

**Use case.** The distributor hears a whisper of 12 words or fewer, only when it matters: a stalled
SPIN stage, an objection, a suitability problem. A three-line walk-in brief is ready before the client
sits down, and a 15-second walk-in intake covers a prospect who is not in the CRM yet. Turning the
laptop (press V) shows the client a jargon-free card in Gurmukhi or Devanagari with a roman line, and
Two-Way Fairness: Check the Math, an interactive FD tax-slab toggle (`0% / 10% / 20% / 30%`), a 20% dip
stress test and the cost of waiting. In the demo, an ₹8L goal in 5 years becomes a ₹11,75,462 target
and a +₹8,610/month gap; the client starts at ₹5,000 with a 10% yearly step-up and leaves with a
consented NV receipt.

**Gemini and Google Cloud.** The Gemini Live API on Vertex AI (`us-central1`) handles native audio
with tuned VAD, interim transcription, NON_BLOCKING tool calls, context compression and session
resumption. On Vertex `global`, `gemini-3.8-flash` and a Google ADK `LlmAgent` draft the post-meeting
summary and run the ADK Verifier + Anti-Gyan Critic in parallel (`draft_pipeline.py`), Vertex AI Search
(`36/36` docs) grounds every cue in a cited document, and Cloud Run and Firestore run the service.
BigQuery was intentionally dropped for DPDP data minimization (single Firestore audit boundary behind
`pii_vault.py`, zero raw audio stored); Memory Bank and Model Armor are Pilot Roadmap items.

**Product quality.** No maths goes to the model: a deterministic engine computes binding risk as
min(capacity, tolerance), goal SIPs, ±5% drift bands, SIF, PMS and AIF ticket rules, SME ring-fencing
and SWP withdrawal rates. Guardrails force PMS and AIF requests to the branch head. Five tough
households (C002 to C006) can be fired live to show every trap. A Zero-PII firewall tokenises names,
phones and PAN, so client details never reach any AI service. Barge-in fences stale audio by
turn generation, and an interim-transcript fast path draws the card before the model replies.

**Trust.** DPDP consent gate, no raw audio stored, HMAC-signed idempotent CRM writes and a one-click
audit packet with consent, risk trace, voice-edit diff and citations.

**Evidence.** Quality gates: `373/373` automated pytest suite (`98%` backend coverage), `47/47` UI
smoke checks, `40`-scenario eval harness (`40/40` offline; `s40` 5/5 tough households C002–C006 verified
live on Cloud Run with `0` PII leaks), `0` unsafe DOM sinks (`innerHTML = 0`), `0` `>= WARNING` logs
on live revision `nivesh-vaani-00009-7g2` (`7530814`). Live Tab 2 parallel draft latency: `2.87–6.61 s`
(`2.32 s` warm on `nivesh-vaani-00009-7g2`), `whisper_ttft_ms` p50 `1,168.58 ms` (p95 `1,286.23 ms`),
`tool_latency_ms` waterfall p50 `2.05 ms`, `barge_in_flush_ms` p50 `0.01 ms`, `prewarm_ms` p50
`21.09 ms`, live cost `~₹0.80 / session` (hard caps `₹60 / session`, `₹1,500 / day`). All data is synthetic.

## Pre-submit checklist

- [x] Team `BilotaAI` · Solo Builder `Swarit Sharma` aligned across all submission docs.
- [x] `scripts/gcp_up.py setup`, `scripts/generate_sim_audio.py`, `scripts/gcp_up.py deploy` ran cleanly (`nivesh-vaani-00009-7g2`, `7530814`).
- [x] `https://nivesh-vaani-plf2vjqcfa-uc.a.run.app/readyz` and live Tab 2 / Tab 3 / Edge checks verified (`0` `>= WARNING` logs).
- [x] Live telemetry & `s40` 5/5 tough-case verification stamped into README, deck, and submission docs.
- [x] LinkedIn build-in-public post published at `https://lnkd.in/p/g6sSNu2k`.
- [x] Demo video rendered locally (`build/final_demo/niveshvani_final_demo.mp4`, gitignored); uploaded to https://www.youtube.com/watch?v=Zg141Ye9JWU. Reviewer manual: [USER_GUIDE.md](USER_GUIDE.md).
- [x] Deck rebuilt (18 slides) with the final video and LinkedIn URLs; QA prints `"ok": true`; file under 5 MB.
- [ ] Repo switched to public right before final portal submit and checked for secrets (`.env` is not tracked).
- [x] Demo video URL stamped across README, `docs/` and the deck.
