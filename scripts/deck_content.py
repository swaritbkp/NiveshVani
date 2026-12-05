"""Words for the prototype deck, kept apart from drawing code (scripts/deck_slides.py).

Numbers here are copied from the offline eval report (evals 15, 17, 22, 27, 28, 29), from
config defaults in backend/config.py, or are the founder's market figures. Anything that
needs tonight's Cloud Run run is filled in by build_deck.py from its stamp flags.
"""

from __future__ import annotations

MARKET_STATS = (("1.69L", "B30 MFDs"), ("51%", "ARN holders"), ("+38.6L", "Tier II investors"))
MARKET_NOTE = "Market figures as supplied by the founder."
MARKET_POINTS = (
    "Clients speak Punjabi or Hinglish; sales training is in English, in a classroom.",
    "The client anchors on FDs and LIC, fears a market fall and wants exact numbers now.",
    "A mutual fund distributor may only give incidental advice: PMS, AIF and RIA-style "
    "planning must go to the branch head.",
    "Nobody can read a script mid-meeting. The help has to arrive in the ear, in seconds.",
)
STEPS = (
    ("Consent", "DPDP gate; declined = Silent Quick-Tap, mic shut"),
    ("Goal", "Punjabi goal, SPIN stage, SIP maths in Python"),
    ("Objection", "Barge-in flushes old audio; cites PB-OBJ-FD-01"),
    ("Compliance", "₹50L PMS forces branch-head escalation"),
    ("Draft & approve", "Voice edit 3,000 to 2,500; HMAC CRM sync"),
    ("Branch insights", "Google ADK agent answers the branch head"),
)
WALK_POINTS = (
    "Before the meeting: pre-warm builds a three-line walk-in brief with no names in it.",
    "During: Moment Canvas cards (benchmark, goal maths, empathy, product nuance, IPS) "
    "with a readiness ribbon.",
    "After: audit packet with consent, risk trace, voice-edit diff, citations and ARN/EUIN.",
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
            "Models are set by environment (GEMINI_LIVE_MODEL, GEMINI_TEXT_MODEL); tonight's "
            "live run confirms the names.",
            "Vertex AI Search under a 1.5 s budget with a circuit breaker, then local BM25.",
            "Firestore CRM with a local fallback; CRM writes use an HMAC-signed, idempotent "
            "webhook.",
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
                    "Pre-warm cache: CRM, benchmark and IC checks, 5 min TTL",
                    "Interim-transcript fast path draws the card; the tool upgrades it",
                    "Latency waterfall: network RTT, model first audio, tool or fast path, flush",
                    "Offline: fast-path card 0.382 ms, brief 0.58 ms (evals 27, 28)",
                ),
                "amber",
            ),
        ),
        "badge": "Live median latency: {latency}",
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
            "26-document bilingual core corpus; every whisper and card cites a document ID.",
            "Eval 17: target ₹11,75,462, 46.2% funded, +₹8,610/month or a ₹7,156 step-up start.",
            "Eval 29: what-if slider projection ₹13,04,046 equals the wealth engine to the rupee.",
        ),
    },
    "security": {
        "kicker": "Zero-PII and compliance",
        "title": "Client details never leave; every meeting leaves an audit trail",
        "cards": (
            (
                "Zero-PII firewall (pii_vault)",
                (
                    "Names, phones and PAN become tokens before any model or search call",
                    "Eval 15: 18 outbound payloads, 7/7 boundaries, raw PII hits 0",
                    "Names come back only on the local screen",
                    "Interim transcripts are scrubbed before the fast path reads them",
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
                    "Non-root container; ₹60 per session and ₹1,500 per day caps",
                ),
                "terracotta",
            ),
        ),
    },
}
VERIFY_POINTS = (
    "Failed scenarios: {failed}. The same suite runs against the deployed service with --base-url.",
    "Prometheus /metrics: whisper TTFT, tool latency, barge-in flush, fast-path hits, tokens "
    "and estimated cost.",
    "Hard caps in code: ₹60 per session, ₹1,500 per day. Live cost per meeting: {stamp}.",
)
ROADMAP = (
    "Practice mode: spar with a simulated client",
    "Snap a policy or statement through Live video frames",
    "Memory Bank and Model Armor for a multi-branch SaaS",
    "Native Android audio routing to the earbud",
)
DISCLAIMER = (
    "Synthetic data only. Mutual fund investments are subject to market risks; read all scheme "
    "related documents carefully."
)
