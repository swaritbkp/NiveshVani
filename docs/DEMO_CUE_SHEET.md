# Demo cue sheet · 1:50

One take, screen recording at 1440×900, browser zoom 110 %, mic on for voice-over.
Start with **Reset Demo** pressed and the Live Coach tab open. Run in live mode if the smoke test
passed tonight. If it did not, run `MOCK_LIVE=1`; every beat below works the same way.

| Time | On screen | Press / do | Voice-over (say it, don't read it) |
|---|---|---|---|
| 0:00 | Masthead, consent card | nothing | "Nivesh Vaani is an in-ear sales coach for mutual fund distributors in Punjab. Watch one client meeting." |
| 0:08 | Consent card | **Client agrees** | "DPDP first. The client is asked, and no raw audio is ever stored. If they decline, the mic stays shut and the coach goes silent." |
| 0:16 | Agent Loop drawer | **Agent Loop**, then close it | "It runs one loop: perceive, decide, ground, whisper, gate, act." |
| 0:24 | Subtitle strip, SPIN rail | **1** (Goal) | "The client speaks Punjabi. Gemini Live hears it, moves the SPIN stage to Need-payoff and works out the SIP in Python, not in the model." |
| 0:38 | Whisper card, `FS-EQ-SIP-02` in Action Log | point at the card ID | "Every whisper is 12 words or fewer and comes from a numbered prompt card, so a compliance team can audit it." |
| 0:46 | Amber badge, citation | **2** (FD objection) while the coach talks | "She interrupts. The coach stops at once. The badge shows the stale audio flushed in under a millisecond, and the answer cites playbook PB-OBJ-FD-01." |
| 1:00 | Press **T** | traffic on | "Ludhiana traffic under it. VAD is tuned for a noisy shop counter." |
| 1:06 | Suitability badge turns red | **3** (PMS ₹50L) | "₹50 lakh in PMS is outside a mutual fund distributor's licence. A guardrail forces an escalation to the branch head. No pitch." |
| 1:18 | Read-back correction | **4** (SIP ₹2,500) | "She changes the SIP to ₹2,500. The read-back catches it." |
| 1:26 | Tab 2 | **End meeting**, **Draft read-back**, **Approve & Sync** | "The summary carries ARN and EUIN and says execution, not advice. Nothing reaches the client until the distributor approves. The CRM write is HMAC-signed and idempotent." |
| 1:40 | Tab 3 | click "top objections" chip | "The branch head asks an ADK agent what objections came up this week." |
| 1:46 | Hold on the chart | nothing | "Nivesh Vaani. Built on Gemini Live and Google Cloud." |

## Before you hit record

- `curl -s $URL/readyz` shows every check `true` and `daily_budget_ok: true`.
- `GEMINI_LIVE_LANGUAGE` is empty in `.env` (native-audio models reject `language_code`).
- Pre-roll beat 1 once off camera so the first Live connect is warm, then press **Reset Demo**.
- Close other tabs; turn off OS notifications.

## If something goes wrong on camera

| Symptom | Recovery |
|---|---|
| Mode badge says "Silent Quick-Tap" | You pressed decline. **Reset Demo**, then **Client agrees**. |
| No whisper after a beat for 3 s | Press the same hotkey once more; the simulator replays the WAV. |
| Live connect fails | The badge shows the mock engine. Keep going and say "mock engine" in the voice-over. |
| Reset says a token is needed | Enter `DEMO_RESET_TOKEN` once; the browser tab remembers it. |

All clients, numbers and the fund house "Panj Darya" are synthetic.
