"""Words for the prototype deck, kept apart from drawing code (scripts/deck_slides.py).

Numbers here come from eval_report.json, verified Cloud Run telemetry (nivesh-vaani-00007-pg9),
and config defaults in backend/config.py. Anything pending post-recording is passed via flags.
"""

from __future__ import annotations

MARKET_STATS = (("1.69L", "B30 MFDs"), ("51%", "ARN holders"), ("+38.6L", "Tier II investors"))
MARKET_NOTE = "India B30 mutual fund distribution footprint and tier-II investor growth baseline."
MARKET_POINTS = (
    "Clients speak Punjabi or Hinglish; sales training is in English, in a classroom.",
    "The client anchors on FDs and LIC, fears a market fall and wants exact numbers now.",
    "A mutual fund distributor may only give incidental advice: PMS, AIF and RIA-style "
    "planning must go to the branch head.",
    "Nobody can read a script mid-meeting. The help has to arrive in the ear, in seconds.",
)
STEPS = (
    ("Walk-in brief", "15-second intake: three lines and agenda chips, no names"),
    ("Goal", "₹8L / 5 yr → ₹11,75,462; net gap +₹8,610/mo"),
    ("Objection", "FD fear: barge-in, then Two-Way Fairness on the client screen"),
    ("Compliance", "₹50L PMS forces branch-head escalation"),
    ("Voice confirm", "₹5,000 starter SIP + 10% step-up a year"),
    ("Receipt", "Dual-stamped NV-XXXXXXXX with consent granted"),
)
WALK_POINTS = (
    "One number path for C001: target ₹11,75,462 (46.2% funded), +₹8,610/month net gap, "
    "₹5,000 starter + 10% step-up, the same figures on card, whisper, receipt and audit packet.",
    "Two-Way Fairness on the turned laptop: Check the Math, live Tax-Slab What-If, 20% "
    "Dip Stress Test and Cost of Waiting, all from the deterministic wealth engine.",
    "Five live-testable tough households (C002 to C006): one button fires the client's "
    "multi-constraint objection and every coded trap, with zero names outbound.",
    "No microphone? Judge mode drives the same flow from simulator audio (hotkeys 1-4, T).",
)

# Card slides: kicker, title, cards (name, lines, accent), bullets, badge, arrows.
CARD_SLIDES: dict[str, dict] = {
    "wedge": {
        "kicker": "The wedge",
        "title": "One moment, two channels: the ear coaches, the screen shows",
        "cards": (
            (
                "Ear: private to the distributor",
                (
                    "Whisper of 12 words or fewer, only when it matters",
                    "SPIN stage, guardrail flags and forced escalation",
                    "Empathy cue: Validate, Reframe, Bridge question",
                    "Walk-in brief: three lines before the client sits down",
                ),
                "forest",
            ),
            (
                "Screen: turn the laptop [V]",
                (
                    "Client View renders only the client-safe half of each card",
                    "Pin lock on one card; Prev/Next across eligible cards",
                    "Live what-if sliders: SIP, step-up, years, from the wealth engine",
                    "Gurmukhi or Devanagari title with a roman line under it",
                ),
                "amber",
            ),
        ),
        "badge": "Eval 22: coaching words on the client screen: none",
    },
    "architecture": {
        "kicker": "Google Cloud and Gemini",
        "title": "Browser to Cloud Run to Gemini, with a firewall in between",
        "arrows": True,
        "cards": (
            ("Browser PWA", ("16 kHz PCM worklet", "Three tabs", "Client View [V]"), "muted"),
            (
                "Cloud Run (FastAPI)",
                ("/ws/live with consent gate", "Tools and guardrails", "pii_vault firewall"),
                "forest",
            ),
            (
                "Gemini and Vertex AI",
                ("Live API, native audio", "Text model + Google ADK", "Vertex AI Search"),
                "amber",
            ),
        ),
        "bullets": (
            "Live session: tuned automatic VAD, interim and final transcription, NON_BLOCKING "
            "tools, context window compression, session resumption.",
            "Verified live stack: gemini-3.8-live (Despina, us-central1) + gemini-3.8-flash "
            "& Google ADK (Vertex AI global) + Cloud TTS (pa-IN-Chirp3-HD-Achird).",
            "Vertex AI Search (36/36 docs) under a 1.5 s budget with circuit breaker + BM25.",
            "Firestore CRM with local fallback; CRM writes use an HMAC-signed, idempotent webhook.",
        ),
    },
    "systems": {
        "kicker": "Systems engineering",
        "title": "Latency is a pipeline, so every stage is measured",
        "cards": (
            (
                "Audio and barge-in",
                (
                    "30 ms micro-frames (480 samples at 16 kHz)",
                    "85 Hz high-pass on the mic branch only",
                    "5 ms gain ramp: no click when the coach is cut off",
                    "Turn-generation fencing drops stale audio frames",
                    "Reconnect hydrates ribbon, last 12 cards, stage and cost",
                ),
                "forest",
            ),
            (
                "Before the model answers",
                (
                    "Pre-warm cache: CRM, benchmark and IC checks (live p50 21.09 ms)",
                    "Interim-transcript fast path draws the card; tool upgrades it (p50 2.05 ms)",
                    "Whisper TTFT on Cloud Run: p50 1,168.58 ms (p95 1,286.23 ms)",
                    "Barge-in flush p50 0.01 ms; us-central1 Live + Vertex global split",
                ),
                "amber",
            ),
        ),
        "badge": "Live Cloud Run: {latency}",
    },
    "ic_engine": {
        "kicker": "Institutional wealth wisdom",
        "title": "A deterministic Indian IC engine: no maths in the model",
        "cards": (
            (
                "Suitability",
                (
                    "Binding risk = min(capacity, tolerance)",
                    "Portfolio vs goals, ±5% bands",
                    "IPS and review cadence",
                ),
                "forest",
            ),
            (
                "Product space",
                (
                    "FD, bonds, mutual funds",
                    "SIF ₹10L at PAN level",
                    "PMS ₹50L, AIF ₹1Cr: escalate",
                ),
                "amber",
            ),
            (
                "Veteran checks",
                (
                    "SME ring-fence, STP, MWP Act",
                    "SWP withdrawal-rate check",
                    "₹10 NAV myth, sprawl",
                ),
                "terracotta",
            ),
        ),
        "bullets": (
            "Every whisper and card cites a document ID from the bilingual core corpus; "
            "ADK Verifier + Anti-Gyan Critic (awesome-llm-apps pattern) check every draft.",
            "Eval 17: target ₹11,75,462, 46.2% funded, +₹8,610/month or a ₹7,156 step-up start.",
            "Eval 29: what-if slider projection ₹13,04,046 equals the wealth engine to the rupee.",
        ),
    },
    "security": {
        "kicker": "Zero-PII and compliance",
        "title": "Client details never reach any AI service; audit-ready",
        "cards": (
            (
                "Zero-PII firewall (pii_vault)",
                (
                    "Names, phones and PAN become tokens before any model or search call",
                    "40-scenario eval + s40 5/5 tough households live on Cloud Run: 0 PII leaks",
                    "Names stay local; interim transcripts scrubbed before fast path",
                    "Zero unsafe DOM sinks (innerHTML = 0); 36/36 Vertex AI Search docs",
                ),
                "forest",
            ),
            (
                "BFSI controls",
                (
                    "DPDP consent gate; no raw audio stored",
                    "SEBI MFD boundary: forced escalation, no RIA claims",
                    "One-click audit packet: escaped HTML, strict CSP",
                    "HMAC + timestamp window, Idempotency-Key, SSRF guard",
                    "Hard caps ₹60/session, ₹1,500/day; live ~₹0.80/session (41 runs)",
                ),
                "terracotta",
            ),
        ),
        "badge": "348/348 pytest · 46/46 UI checks · 0 >= WARNING logs on live revision",
    },
}
VERIFY_POINTS = (
    "Live Cloud Run telemetry (nivesh-vaani-00007-pg9): whisper TTFT p50 1,168.58 ms "
    "(p95 1,286.23 ms), tool waterfall p50 2.05 ms, flush p50 0.01 ms, pre-warm 21.09 ms.",
    "C001 end to end (eval 39): ₹8L / 5 yr → ₹11,75,462, +₹8,610/mo gap → ₹5,000 starter "
    "+ 10% step-up → dual-stamped NV-XXXXXXXX receipt with consent granted.",
    "Five tough households (s40, C002–C006) verified live on Cloud Run with 0 PII leaks; "
    "zero >= WARNING logs on live revision; failed offline scenarios: {failed}.",
    "Observed live Cloud Run cost: {stamp}.",
)
ROADMAP = (
    "Practice mode: spar with a simulated client",
    "Snap a policy or statement through Live video frames",
    "Memory Bank and Model Armor for a multi-branch SaaS",
    "Native Android audio routing to the earbud",
    "Phase 2 White-Label Enterprise Plug-In: Tenant Config, CAS Holdings Ingestion, "
    "Order-Intent Handoff, SEBI AI/ML Governance Export",
)
DISCLAIMER = (
    "Mutual fund investments are subject to market risks; read all scheme related documents "
    "carefully. Live revision: nivesh-vaani-00007-pg9 (db536c2)."
)
