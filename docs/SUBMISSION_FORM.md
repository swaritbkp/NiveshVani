# Hack2skill submission form · copy-paste entries

Deadline: Sunday 6 December 2026, 11:59 PM IST (Prototype Development Phase). Every field is
required. Anything in `[STAMP TONIGHT AFTER DEPLOY]` must come from tonight's Cloud Run run, not
from the mock. The repo is still private; it has to be public before field 4 is submitted.

## The 7 fields

**1. Challenges (dropdown)**

Customer & Frontline Voice Agents

**2. Prototype Brief (max 1024 characters; this text is 974 characters, 982 bytes)**

```text
Nivesh Vaani is a Punjabi-first in-ear coach for mutual fund distributors in B30 towns. Gemini Live API (Vertex AI, native audio, NON_BLOCKING tools, session resumption) hears Punjabi or Hinglish and whispers a cue of 12 words or fewer; turning the laptop shows the client a jargon-free Client View. A deterministic wealth engine does all maths: an ₹8L goal in 5 years becomes a ₹11,75,462 target and a +₹8,610/month gap, closed with a ₹5,000 starter SIP and a 10% yearly step-up. Two-Way Fairness lets the client check the math, see FD returns at their tax slab, a 20% dip stress test and the cost of waiting. A 15-second walk-in intake, guardrails that send PMS/AIF to the branch head, five live-testable tough households and an ADK Verifier plus Anti-Gyan Critic. A Zero-PII firewall means client details never reach any AI service. Approval gives a consented NV receipt and audit packet. Cloud Run, Firestore, Google ADK. Offline: 40/40 evals, 348 tests. Synthetic data.
```

**3. Working prototype link**

`[STAMP TONIGHT AFTER DEPLOY]` (the Cloud Run URL printed by `scripts/gcp_up.py deploy`)

**4. GitHub PUBLIC repository link**

https://github.com/swaritbkp/NiveshVani (flip to public before submitting)

**5. Demo video link (1-2 minutes)**

`[STAMP TONIGHT AFTER DEPLOY]`

**6. Share your build journey (LinkedIn post URL)**

`[STAMP TONIGHT AFTER DEPLOY]` (Post #1 or #2 from [LINKEDIN_POSTS.md](LINKEDIN_POSTS.md))

**7. Upload prototype deck (PDF, max 5 MB)**

`docs/NiveshVaani_Prototype_Deck.pdf` (10 slides, about 65 KB, QA `"ok": true`). Rebuild it with tonight's links:

```bash
pip install -r requirements-dev.txt
python scripts/run_eval_suite.py --offline
python scripts/build_deck.py --live-url "<Cloud Run URL>" --video-url "<video URL>" \
  --linkedin-url "<post URL>" --live-latency-summary "<median from tonight>" \
  --live-cost-summary "<₹ per meeting from tonight>"
```

## Longer brief (about 300 words, for the video description or the README)

Mutual fund distributors in B30 towns sell in Punjabi or Hinglish, across a shop counter, to clients
who trust FDs and LIC and fear a market fall. Their training is in English, in a classroom. Nivesh
Vaani puts the help where the meeting happens: in one earbud and on the laptop screen.

**Use case.** The distributor hears a whisper of 12 words or fewer, only when it matters: a stalled
SPIN stage, an objection, a suitability problem. A three-line walk-in brief is ready before the client
sits down, and a 15-second walk-in intake covers a prospect who is not in the CRM yet. Turning the
laptop (press V) shows the client a jargon-free card in Gurmukhi or Devanagari with a roman line, and
Two-Way Fairness: Check the Math, a live tax-slab what-if, a 20% dip stress test and the cost of
waiting. In the demo, an ₹8L goal in 5 years becomes a ₹11,75,462 target and a +₹8,610/month gap; the
client starts at ₹5,000 with a 10% yearly step-up and leaves with a consented NV receipt.

**Gemini and Google Cloud.** The Gemini Live API on Vertex AI handles native audio with tuned VAD,
interim transcription, NON_BLOCKING tool calls, context compression and session resumption. A Gemini
text model drafts the post-meeting summary, an ADK Verifier and Anti-Gyan Critic check every draft, a
Google ADK agent answers the branch head, Vertex AI
Search grounds every cue in a cited document, and Cloud Run and Firestore run the service.

**Product quality.** No maths goes to the model: a deterministic engine computes binding risk as
min(capacity, tolerance), goal SIPs, ±5% drift bands, SIF, PMS and AIF ticket rules, SME ring-fencing
and SWP withdrawal rates. Guardrails force PMS and AIF requests to the branch head. Five tough
households (C002 to C006) can be fired live to show every trap. A Zero-PII firewall tokenises names,
phones and PAN, so client details never reach any AI service. Barge-in fences stale audio by
turn generation, and an interim-transcript fast path draws the card before the model replies.

**Trust.** DPDP consent gate, no raw audio stored, HMAC-signed idempotent CRM writes and a one-click
audit packet with consent, risk trace, voice-edit diff and citations.

**Evidence.** Offline baseline: 40/40 evaluation scenarios, 348 tests, 98% backend coverage. Live
latency and cost per meeting: `[STAMP TONIGHT AFTER DEPLOY]`. All data is synthetic.

## Pre-submit checklist

- [ ] `scripts/gcp_up.py setup`, `scripts/generate_sim_audio.py`, `scripts/gcp_up.py deploy` ran cleanly.
- [ ] `curl -s <URL>/readyz` shows every check true.
- [ ] `python scripts/run_eval_suite.py --base-url <URL>` run; live numbers copied into the stamps.
- [ ] Demo video recorded (1-2 min) from [DEMO_CUE_SHEET.md](DEMO_CUE_SHEET.md) and uploaded.
- [ ] Deck rebuilt with tonight's links; QA prints `"ok": true`; file under 5 MB.
- [ ] LinkedIn post published by you, tagging Google Cloud, YourStory and Hack2skill, with #BuildwithGemini.
- [ ] Repo switched to public and checked for secrets (`.env` is not tracked).
- [ ] Every `[STAMP TONIGHT AFTER DEPLOY]` in this file, the README and the posts replaced.
- [ ] The B30 market figures on slide 2 have a source you are happy to cite.
