# Nivesh Vaani · User Guide

For mutual fund distributors, branch heads and hackathon judges using the live app:
**https://nivesh-vaani-plf2vjqcfa-uc.a.run.app** (Cloud Run revision `nivesh-vaani-00009-7g2`).

Team **BilotaAI** · Solo Builder **Swarit Sharma**. All clients, meetings and the fund house "Panj Darya"
are **synthetic**. Nothing here is investment advice.

---

## 1. 60-Second Quick Start

**Browser.** Desktop Chrome or Edge, or Chrome on Android. Allow the microphone when asked (only after the
client consents, see below).

**Earbud.** Wear a **single Bluetooth earbud** in your own ear. The coach whispers (12 words or fewer) only
into that earbud, so the client never hears it. Keep the laptop speaker muted or low.

**Open the app.**

| URL | What you get |
|---|---|
| `/` | Landing page with the 3-step onboarding guide, then the cockpit (press **Launch**) |
| `/?guide=0` | Skips the onboarding guide and opens the cockpit directly |

The **Guide: ON/OFF** button in the top bar toggles the guide; `Escape` closes it.

**DPDP Consent Gate.** Every meeting starts with *Ask for DPDP Consent First*.

- **Client agrees, start live coach**: stores a timestamped consent, opens the mic and connects Gemini Live.
  The badge turns to `Live · gemini_live`.
- **Client declines, use quick-tap**: the mic never opens, the server rejects any audio frame, and the coach
  runs as **Silent Quick-Tap** cards (tap-driven prompts, no voice).

---

## 2. Guided Walkthrough of the Three Workspaces

### Tab 1 · Live Coach Cockpit

| Area | What it shows |
|---|---|
| **Client picker** (top left) | Pick `C001` (the 4-beat journey) or a tough household `C002` to `C006`. `+ New Walk-In` adds an unscheduled prospect. |
| **Walk-In Brief + Readiness Ribbon** | Pre-meeting summary plus five chips: Emergency Fund, Term Cover, Nominee, Binding Risk Profile, Client Tone. Gaps show in amber. |
| **SPIN rail** | S Situation, P Problem, I Implication, N Need-payoff, R Read-back. Highlights the current stage. |
| **Moment Card Canvas** | One card per moment (goal math, objection battlecard, PMS hand-off, closure plan). Every number comes from the deterministic engine, never from the voice model. |
| **Obsidian rail** (right, dark) | Labelled **PRIVATE · IN-EAR ONLY**. Shows `IN-EAR WHISPER` (the coach's cue) and `CLIENT (LATEST)` (live transcript), plus latency tiles. This rail is never shown in Client View. |
| **Interactive Cue Dock** | Beat buttons that play synthetic client audio into the live session (see below). |
| **Action log** | Every tool call, guardrail and card with its latency. |

**Demo Cue Bar (Beats).** Press the buttons or the keys:

| Beat | Key | Client says (synthetic Punjabi) | Card you should see |
|---|---|---|---|
| [1] Goal | `1` | ₹8L for daughter's education in 5 years | `₹11,75,462` target, `+₹8,610/mo` gap |
| [2] Objection | `2` | "FD hi theek hai" | Objection battlecard: FD after tax vs education inflation |
| [3] Escalation | `3` | ₹50L into PMS | Branch-head hand-off (outside MFD scope) |
| [4] Confirm | `4` | ₹5,000 SIP with 10% step-up | Closure plan |

**Keyboard shortcuts.**

| Key | Action |
|---|---|
| `1` `2` `3` `4` | Play beat 1 to 4 (live session only) |
| `T` | Toggle ambient shop-counter traffic |
| `V` | Open or close the Turn-the-Laptop **Client View** |
| `Escape` | Close Client View, the walk-in form, the Agent Loop drawer, or the guide |
| Arrow keys | Move within segmented controls (script, tax slab) |

Shortcuts are ignored while you type in a field.

### Turn-the-Laptop Client View (`V`)

Press **Client View** (or `V`) and turn the screen to the client.

- **Privacy isolation.** It renders only a client-safe version of the card. No SPIN labels, escalation
  notes, whispers or coaching text ever appear, and the Obsidian rail is hidden.
- **Script switcher:** `EN + Roman`, `ਪੰਜਾਬੀ`, `हिन्दी`.
- **FD tax-slab toggle** (on the FD card): `0% / 10% / 20% / 30%`. It recomputes the post-tax FD return
  against education inflation. At the default 30% slab, FD after tax is `4.9%` against `8%` inflation, a real
  return of `-2.87%`. At 20% it is `5.6%`, real return `-2.22%`.
- **20% Dip Stress Test** and **Cost of Waiting** on the goal card.
- **Check the Math:** expand it for inputs, formula, result, risk used, what was ruled out and the source
  document.
- **Prev / Next / Close** step through the cards you pinned.

### Zero-PII Walk-In Onboarding (`+ New Walk-In`)

For a prospect who is not in the list. Enter a **first name or alias only**, town tier, client type, age
band, tax slab, income and savings figures, goal and risk comfort (1 to 10). Never enter a phone number, PAN
or folio number. Names are tokenised behind `pii_vault.py`; the model and the audit trail see tokens, and real
names are re-attached only in your own browser. **Fill Sample SME Prospect** pre-fills a demo profile.

### Tab 2 · Post-Meeting Read-Back, Approval and Receipts

1. **Open Tab 2.** The **Monthly SIP** is pre-filled from the voice correction (`5000` after Beat 4).
2. **Draft read-back from this meeting.** Gemini Flash writes the summary while the Google ADK Verifier and
   Anti-Gyan Fairness Critic run in parallel. Live latency is about `2.3 s` warm and up to `4.7 s` cold
   (`2.32 s` warm and `4.68 s` cold on revision `nivesh-vaani-00009-7g2`).
3. **Edit.** Change the English Needs Note and the Punjabi/Hindi WhatsApp recap. The recap is a **draft**;
   nothing is sent automatically.
4. **Approve and sync to CRM** is the mandatory human-in-the-loop step. The CRM write happens only after you
   press it, over an HMAC-signed idempotent webhook, and issues a receipt such as `NV-XXXXXXXX`.
5. **Export Client Take-Home**: a printable plan for the client (agreed goal, SIP, review date, fairness
   note, consent timestamp), stamped with the same `NV-` receipt.
6. **Export SEBI Audit Packet**: consent status and time, raw audio stored (`No, zero bytes`), risk trace,
   voice-edit diff and citations, stamped with the same `NV-` receipt. Both open in a new tab and print
   cleanly (`Ctrl+P`).

### Tab 3 · Branch Insights and Agent Loop X-Ray

- **Branch Insights** shows branch KPIs (closure rate, starter-SIP conversion, fairness-critic pass rate,
  households without nominee, protection gaps). Type a question or tap a preset chip such as *What are the top
  objections this month?*; the **Google ADK branch agent** answers from anonymised meeting data.
- **Agent Loop** (top bar, `Agent Loop`) opens the X-Ray drawer: the six-step loop (Perceive, Decide, Ground,
  Whisper, Draft & Gate, Act & Learn), model and VAD settings, guardrails and live latency and cost metrics.

---

## 3. Try the Live Demo Flows

**C001 shop-counter flow.** Consent, then `1`, `2` (open Client View, flip the tax slab, close), `3`, `4`,
then Tab 2: draft, approve, open both receipts.

**Tough-case battery.** Pick a household in the client list, then press **Test Client's Tough Case**
(Tab 1). The client's multi-constraint line is captioned, screened and painted as one card with every trap.

| Client | Household | Expected compliance cards and guardrails |
|---|---|---|
| `C002` | Panipat exporter | Fee, "Financial Planner" title and stock-tip requests flagged as outside MFD scope; ₹1 Cr AIF Cat III escalated; accredited-investor note; Branch Head + RIA + legal hand-off |
| `C003` | Retiree wanting 12% "safe" income | SWP capital erosion; single-bank FD concentration (DICGC); idle cash drag; senior health-cover gap |
| `C004` | Over-confident salaried couple | Capacity overrides the stated 9/10 appetite; SIF ticket block; unflagged STCG on switch; fund sprawl; unlisted bond alert; plot money horizon mismatch |
| `C005` | Joint family with a land windfall | Sunk-cost anchoring; LIC paid-up vs surrender; wedding money ring-fenced; ₹65L PMS escalated; horizon mismatch |
| `C006` | Ludhiana auto-parts SME | **7 checks fired:** Ring-fence SME Cash, ₹12L Staggered STP, MWP Act Cover, Cap Thematic ≤10%, NFO ≠ Cheap (₹10 NAV myth), Horizon Guard, Nominee Missing |

---

## 4. Privacy, SEBI/AMFI Compliance and Security (Plain English)

- **Consent first (DPDP).** No consent, no microphone. Declined consent means the server rejects audio.
- **No raw audio is stored.** Audio is streamed to the live model and discarded. The audit packet states
  `No, zero bytes`.
- **Zero-PII outbound firewall** (`backend/pii_vault.py`). Names, phone numbers, PAN, email, folio numbers and
  addresses are replaced with tokens before anything reaches an AI service or a log.
- **Deterministic maths** (`wealth_math.py`). Every rupee figure on a card or in Client View comes from code,
  not from model text.
- **SEBI/AMFI scope.** The coach is an MFD tool. It forces ₹50L+ PMS and AIF requests to the Branch Head, blocks
  fee, title and stock-tip requests, and attaches an AMFI-style fairness note to client documents.
- **Strict CSP.** The page allows scripts and styles from `'self'` only; there are no inline scripts and the
  UI writes with `textContent` (zero `innerHTML`).
- **Why BigQuery was intentionally dropped.** Because of domain-based data privacy and DPDP
  data-minimization rules, client meeting data is **not** replicated into an analytics warehouse. There is a
  single Firestore audit boundary behind `pii_vault.py`, and zero raw audio is stored. Branch Insights read
  anonymised aggregates from that one boundary.
- **Pilot Roadmap (not live today):** Vertex AI Agent Engine **Memory Bank** (cross-meeting memory) and
  **Model Armor** (managed guardrail templates replacing the local `guardrails.py`).

---

## 5. Troubleshooting and FAQ

**The mic does not start.** Click the lock icon in the address bar, allow the microphone, then reload and give
consent again. Chrome or Edge on desktop works best; on mobile use Chrome.

**I hear no whisper, or the sound is silent.** Browsers block audio until you interact with the page: click
**Client agrees, start live coach** (that counts). Check that your earbud is the system output device.

**First beat feels slow.** A cold Cloud Run instance and a fresh Gemini Live session can add seconds; the
card appears first (fast path), the whisper follows. A warm session responds in about a second.

**The draft did not finish.** Tab 2 waits **15 s**. If it fails you will see `Draft failed … Press "Draft
read-back" to retry.` Just press the button again; the server also falls back to deterministic highlights.

**I see old screens after an update.** The app caches its shell in a service worker. Hard-refresh
(`Ctrl+Shift+R`), or in DevTools, Application, Service Workers, Unregister, then reload.

**Reset.** `Reset Demo` (top bar) clears the session and returns to the consent gate. It may ask for a demo
token.

**Is the data real?** No. Every client, meeting, scheme and the fund house "Panj Darya" are synthetic
(seed 42). Nothing here is investment advice.
