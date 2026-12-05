# Demo cue sheet · 1:50

One take, screen recording at 1440×900, browser zoom 110 %, mic on for voice-over.
Start with **Reset Demo** pressed, client **C001** picked and the Live Coach tab open. Run in
live mode if the smoke test passed tonight. If it did not, run `MOCK_LIVE=1`; every beat below
works the same way. The C001 numbers are one path end to end: ₹8L in 5 years becomes a
₹11,75,462 target, the net gap is +₹8,610/month, and the client starts at ₹5,000 with a 10%
step-up each year.

| Time | On screen | Press / do | Voice-over (say it, don't read it) |
|---|---|---|---|
| 0:00 | Walk-In Brief, agenda chips | nothing | "Nivesh Vaani is an in-ear coach for mutual fund distributors in Punjab. Before the client sits down, it builds a three-line brief and an agenda, with no names sent to any AI service." |
| 0:10 | Consent card | **Client agrees** | "DPDP first. No raw audio is stored. If the client declines, the mic stays shut." |
| 0:16 | Fast-Path Moment Card, whisper | **1** (Goal 8L / 5yr) | "She wants ₹8 lakh in five years. Python, not the model, works it out: a ₹11,75,462 target and a gap of ₹8,610 a month. The card is drawn from the interim transcript." |
| 0:30 | Amber badge, citation | **2** (FD objection) while the coach talks | "She interrupts: FD hi theek hai. The coach stops at once, and the answer cites playbook PB-OBJ-FD-01." |
| 0:40 | Turn the laptop: **V** (Client View) | point at the AI Trust Banner, then the script switcher (EN + Roman, ਪੰਜਾਬੀ, हिन्दी) | "Now the client's side. The banner says plainly that her details never reach any AI service, in her script." |
| 0:50 | Tax slab, 20% Market-Dip Stress Test, Cost of Waiting, Check the math | tap **30%**, drag the SIP slider, open **Check the math** | "Two-Way Fairness: her FD after tax at her slab, what a 20% fall does, what a year's wait costs, and the formula behind every number." |
| 1:04 | Back to the coach (**V**), suitability badge red | **3** (PMS ₹50L) | "₹50 lakh in PMS is outside a distributor's licence. A guardrail forces an escalation to the branch head. No pitch." |
| 1:12 | Read-back | **4** (Confirm) | "She confirms by voice: start at ₹5,000 and raise it 10% a year. The read-back catches the change." |
| 1:22 | Tab 2 | **End meeting**, **Approve and sync to CRM**, then **Export Client Take-Home**, **Export SEBI Audit Packet**, **Copy WhatsApp Recap** | "Nothing reaches the client until the distributor approves. The take-home and the audit packet carry the same NV receipt code, and the packet records consent as granted." |
| 1:38 | Tab 3 | click "What are the top objections this month?" | "The branch head asks an ADK agent what came up this week." |
| 1:44 | Optional, 5 s: Tab 1, client **C006**, **Test Client's Tough Case** | one click | "And any judge can fire a tough household live: here, every trap for a Ludhiana SME owner." |
| 1:49 | Hold | nothing | "Nivesh Vaani. Built on Gemini Live and Google Cloud." |

## Before you hit record

- `curl -s $URL/readyz` shows every check `true` and `daily_budget_ok: true`.
- `GEMINI_LIVE_LANGUAGE` is empty in `.env` (native-audio models reject `language_code`).
- `python scripts/generate_sim_audio.py` has been rerun since this morning, so beats [1] and [4]
  say 8L / 5yr and "8,610 di thaan 5,000 di SIP rakho, har saal 10% vadhaange".
- Pre-roll beat 1 once off camera so the first Live connect is warm, then press **Reset Demo**.
- Close other tabs; turn off OS notifications.

## If something goes wrong on camera

| Symptom | Recovery |
|---|---|
| Mode badge says "Silent Quick-Tap" | You pressed decline. **Reset Demo**, then **Client agrees**. |
| No whisper after a beat for 3 s | Press the same hotkey once more; the simulator replays the WAV. |
| Live connect fails | The badge shows the mock engine. Keep going and say "mock engine" in the voice-over. |
| Reset says a token is needed | Enter `DEMO_RESET_TOKEN` once; the browser tab remembers it. |
| Tough-case button greyed out | Pick C002 to C006 in the client list first; it is off for C001. |

All clients, numbers and the fund house "Panj Darya" are synthetic.
