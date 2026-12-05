# LinkedIn drafts (not posted)

Drafts only. Nothing here goes out until Swarit reads it and posts it himself. LinkedIn shows plain
text, so the posts use no Markdown. Post #1 makes no live-latency claim; Post #2 has `[STAMP]` slots
that must be filled from tonight's Cloud Run run, not from the mock.

---

## Post #1 · Saturday · build in public

```text
A mutual fund distributor in a Punjab town doesn't sell in a conference room. They sell across a shop counter, in Punjabi, with traffic outside and a client who trusts FDs and LIC more than any fund.

For the Build with Google Gemini hackathon I'm building Nivesh Vaani: an in-ear coach for that meeting, on the Gemini Live API and Google Cloud.

What I've learnt so far:

1. Two channels beat one. The distributor hears a whisper of 12 words or fewer. When it's time to show the client something, they turn the laptop and the screen shows only the client-safe half of the card: plain words, Gurmukhi with a roman line, and sliders for SIP, step-up and years.

2. The model never does the maths. A deterministic engine handles goal SIPs, risk as the lower of capacity and tolerance, and Indian product rules from FDs to SIF, PMS and AIF, plus the things a veteran checks: keeping a shop's working capital out of volatile funds, a safe SWP withdrawal rate, the "₹10 NAV is cheap" myth.

3. Client details never leave. Names, phone numbers and PAN become tokens before any call to Gemini, Vertex AI Search or ADK, and the name comes back only on the local screen.

4. Compliance sits in the loop. Ask for ₹50 lakh in PMS and the coach escalates to the branch head instead of pitching.

Offline today: 30 of 30 evaluation scenarios pass. The live run on Cloud Run is tonight, and I'll share real numbers after it. Everything in the demo is synthetic data.

Stack: Gemini Live API on Vertex AI, Google ADK, Vertex AI Search, Cloud Run, Firestore.

@Google Cloud @YourStory @Hack2skill
#BuildwithGemini
```

---

## Post #2 · Sunday · video launch

```text
Here's Nivesh Vaani in under two minutes: [STAMP: VIDEO URL]

One client meeting, in Punjabi:

1. Before she sits down, the distributor reads a three-line brief.
2. She states a goal. The coach works out a ₹[STAMP] monthly SIP in Python, and the laptop shows her the plan with sliders.
3. She cuts the coach off. It stops, drops the stale audio and answers from a cited playbook card.
4. She asks for ₹50 lakh in PMS. It escalates to the branch head instead of pitching.
5. She changes the SIP by voice. Nothing reaches the CRM until the distributor approves, and the meeting leaves a one-click audit packet.

Live on Cloud Run tonight: [STAMP: median latency] and about ₹[STAMP] per meeting. [STAMP: live eval result] scenarios pass against the deployed service, including prompt injection, a search outage and a replayed webhook.

Try it: [STAMP: CLOUD RUN URL]
Code: [STAMP: PUBLIC GITHUB URL]

Thanks @Google Cloud, @YourStory and @Hack2skill for the Build with Google Gemini programme.

#BuildwithGemini
```
