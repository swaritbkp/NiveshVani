"""Words for the prototype deck, kept apart from drawing code (scripts/deck_slides*.py).

Every figure is a verified submission number: pytest and UI smoke gates, the 40-scenario eval,
live Cloud Run telemetry on revision nivesh-vaani-00009-7g2 and config defaults in
backend/config.py. Links are passed in by scripts/build_deck.py.
"""

from __future__ import annotations

TEAM = "BilotaAI"
LEADER = "Swarit Sharma"
PROBLEM = "PS03 · Customer & Frontline Voice Agents"
REVISION = "nivesh-vaani-00009-7g2"
PITCH = (
    "A Punjabi-first, in-ear SPIN coach for mutual fund distributors. Gemini Live whispers the "
    "next move during the meeting; a fairness-checked draft and receipt follow it."
)
GATES = (
    ("373/373", "pytest passing · 98% coverage"),
    ("47/47", "UI smoke checks · 0 console or CSP errors"),
    ("40/40", "adversarial and compliance evals · 0 PII leaks"),
    ("0", "Cloud Run warnings on the live revision"),
)
LINK_ROWS = (
    ("Live prototype", "live"),
    ("Demo video", "video"),
    ("GitHub repository", "repo"),
    ("End-user guide", "guide"),
    ("LinkedIn post", "linkedin"),
)
PROBLEM_STATS = (
    ("1.69 lakh", "mutual fund distributors in B30 locations, June 2026"),
    ("51%", "of individual ARN holders now work from B30 locations"),
    ("+38.6 lakh", "new mutual fund investors in Tier II cities, FY26"),
)
PROBLEM_POINTS = (
    "Clients speak Punjabi or Hinglish; sales training happens in English, in a classroom.",
    "The client anchors on FDs and LIC, fears a market fall and wants exact numbers now.",
    "A distributor may give only incidental advice: PMS, AIF and RIA-style planning must "
    "go to the branch head.",
    "Nobody can read a script in the middle of a meeting. Help has to arrive in the ear, "
    "in seconds.",
)
EAR = (
    "Whisper of 12 words or fewer, only on a trigger",
    "SPIN stage, guardrail flags and forced escalation",
    "Walk-in brief: three lines before the client sits",
    "Obsidian rail: PRIVATE · IN-EAR ONLY",
)
SCREEN = (
    "Client View shows only the client-safe half of a card",
    "Gurmukhi or Devanagari title with a roman line",
    "Check the Math, FD tax-slab toggle, 20% dip test",
    "Coaching words on the client screen: none (eval 22)",
)
STEPS = (
    ("Consent", "DPDP gate first; no consent, no mic"),
    ("Goal", "₹8L in 5 yr → ₹11,75,462 target, +₹8,610/mo gap"),
    ("Objection", "“FD hi theek hai”: barge-in, then Two-Way Fairness"),
    ("Escalate", "₹50L PMS request goes to the branch head"),
    ("Confirm", "₹5,000 starter SIP + 10% yearly step-up"),
    ("Draft", "Tab 2 read-back, fairness critic, approval"),
    ("Receipt", "HMAC-verified NV receipt + SEBI audit packet"),
    ("Insights", "Branch Insights from anonymised aggregates"),
)
SCREENS = (
    ("01_c006_sme_tough_case.png", "Tab 1 · Live Coach",
     "C006 Ludhiana SME: 7 checks fired on one Empathy Battlecard, whisper in the private rail."),
    ("02_client_view_fd_slab.png", "Client View [V]",
     "FD after tax vs education inflation, with a live tax-slab toggle the client can test."),
    ("03_tab2_receipt.png", "Tab 2 · Read-Back & Approve",
     "Suitability summary with critic badges, voice corrections and CRM sync after approval."),
    ("04_tab3_adk_drawer.png", "Tab 3 · Branch Insights",
     "Google ADK branch agent over anonymised meetings; Agent Loop X-ray drawer on the right."),
)  # fmt: skip
ARCH = (
    ("Browser PWA", ("16 kHz AudioWorklet, 30 ms frames", "85 Hz high-pass + AEC/NS/AGC",
                     "24 kHz playHead, 5 ms barge-in fade")),
    ("Cloud Run · FastAPI", ("/ws/live with DPDP consent gate", "Tools, guardrails, budget caps",
                             "pii_vault Zero-PII firewall")),
    ("Gemini on Vertex AI", ("gemini-3.8-live · voice Despina", "gemini-3.8-flash + Google ADK",
                             "Vertex AI Search, 36/36 docs")),
    ("State · one boundary", ("Firestore CRM + audit log", "HMAC-signed idempotent webhook",
                              "No warehouse copy, no raw audio")),
)  # fmt: skip
LIVE_STATS = (
    ("113 ms", "Beat 4 time to first audio"),
    ("21 ms", "p50 pre-warm (CRM, benchmark, IC checks)"),
    ("~1 ms", "interim-transcript fast path to card"),
)
LIVE_SPECS = (
    ("Capture", "16 kHz AudioWorklet in 30 ms frames, 85 Hz high-pass, WebRTC AEC / NS / AGC"),
    ("Turn-taking", "LOW / LOW start and end sensitivity · 800 ms silence · 200 ms prefix padding"),
    ("Tools", "LIVE_ENABLE_NON_BLOCKING_TOOLS=1 keeps the voice talking during a lookup"),
    ("Back-pressure", "Bounded queues: 64 frames in, 256 frames out"),
    ("Resilience", "Session resumption with RESUME_TTL_S=7200 and context compression"),
    ("Barge-in", "24 kHz playHead with a 5 ms fade, then a flush of stale audio"),
)
DRAFT_BEFORE = ("58 s", "serial draft before the rebuild")
DRAFT_AFTER = ("2.3–6.6 s", "live Tab 2 draft on Cloud Run")
DRAFT_LANES = (
    ("Highlights", "Gemini text highlights at LOW thinking, 4.5 s deadline"),
    ("Fairness critic", "Google ADK critic at LOW thinking, 6.0 s deadline"),
    ("Fallback + receipt", "Deterministic text if a lane misses; HMAC-verified receipt"),
)
DRAFT_NOTE = (
    "draft_pipeline.py runs both model lanes together with asyncio.gather. A lane that misses "
    "its deadline falls back to deterministic text, so the distributor always gets a draft."
)
TOUGH = (
    ("C002", "Panipat exporter", "Fee, title and stock-tip asks flagged; ₹1 Cr AIF escalated"),
    ("C003", "Retiree, 12% “safe”", "SWP capital erosion; FD concentration; health-cover gap"),
    ("C004", "Over-confident couple", "Capacity overrides 9/10 appetite; SIF block; STCG"),
    ("C005", "Land windfall family", "Sunk-cost anchoring; ₹65L PMS escalated; horizon"),
    ("C006", "Ludhiana auto-parts SME", "7 checks: ring-fence SME cash, ₹12L STP, MWP Act"),
)
IC_POINTS = (
    "Binding risk = min(capacity, tolerance); every rupee comes from wealth_math.py, never "
    "from model text.",
    "SIF ₹10L at PAN level, PMS ₹50L and AIF ₹1 Cr force a branch-head hand-off.",
    "Each card cites a document ID from the bilingual corpus in Vertex AI Search.",
)
PRIVACY = (
    ("Zero-PII firewall", "pii_vault.py swaps names, phone, PAN, email, folio and address for "
     "tokens before any model, search or log call. 40/40 evals: 0 PII leaks."),
    ("Consent and audio", "DPDP consent gate opens the mic. Declined consent: the server "
     "rejects every audio frame. Zero raw audio stored, anywhere."),
    ("BigQuery intentionally dropped", "Domain data privacy and DPDP data minimisation: one "
     "Firestore audit boundary behind pii_vault.py, zero warehouse replication of meetings."),
    ("SEBI / AMFI scope", "MFD boundary enforced: forced escalation, no RIA claims, strict CSP, "
     "HMAC + timestamp window, Idempotency-Key and SSRF guard on the webhook."),
)  # fmt: skip
COST_STATS = (
    ("~₹0.80", "per session, observed live"),
    ("₹255 / ₹1,020", "per million input / output tokens, metered per session"),
)
CAPS = (
    ("720 s", "per session"),
    ("₹60", "per session"),
    ("₹1,500", "per day"),
    ("₹4,000", "global ceiling"),
)
COST_NOTE = (
    "The budget watchdog in ws_handler.py closes a session at the first cap it meets, and "
    "gcp_up.py caps deploy loops at three to protect credits."
)
ONBOARD = (
    ("Learn on the job", "A new MFD hears the next SPIN question in the meeting, so coaching "
     "starts on day one instead of after a classroom batch."),
    ("Rehearse safely", "Tough cases C002–C006 replay real objection patterns on synthetic "
     "households: practice without a live client at risk."),
    ("Less shadowing", "Senior RMs review Tab 2 drafts and Branch Insights instead of sitting "
     "in every early meeting."),
    ("Fewer early mistakes", "Suitability, escalation and tax checks fire in the ear before a "
     "new hire can promise the wrong product."),
)  # fmt: skip
ONBOARD_NOTE = (
    "Operational value for a pilot: shorter ramp-up for new MFD and wealth-desk staff, less "
    "senior time spent shadowing, and fewer early-career suitability errors to remediate."
)
ROADMAP = (
    ("Now · live", ("Gemini Live coach on Cloud Run", "Tab 2 draft + HMAC receipts",
                    "Branch Insights via Google ADK", "Tough-case rehearsal C002–C006")),
    ("Enterprise pilot roadmap", ("Memory Bank for cross-meeting memory",
                                  "Model Armor managed guardrail templates",
                                  "Native Android audio routing to the earbud",
                                  "Practice mode with a simulated client")),
    ("Phase 2 white-label", ("Tenant config per distributor house", "CAS holdings ingestion",
                             "Order-intent hand-off", "SEBI AI/ML governance export")),
)  # fmt: skip
DISCLAIMER = (
    "Mutual fund investments are subject to market risks; read all scheme related documents "
    "carefully. All clients and the fund house “Panj Darya” are synthetic."
)
