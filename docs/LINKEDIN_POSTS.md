# LinkedIn posts · Team BilotaAI (Solo Builder: Swarit Sharma)

Post #1 is live at https://lnkd.in/p/g6sSNu2k. Post #2 is a draft ready for launch once `[PENDING_VIDEO_URL]`
is filled right after recording. LinkedIn shows plain text, so the posts use no Markdown.

---

## Post #1 · Saturday evening · build in public

```text
A mutual fund distributor in a Punjab town doesn't sell in a conference room. They sell across a shop counter, in Punjabi, with traffic outside and a client who trusts FDs and LIC more than any fund.

For the Build with Google Gemini hackathon I'm building Nivesh Vaani: an in-ear coach for that meeting, on the Gemini Live API and Google Cloud.

What I've learnt so far:

1. Two channels beat one. The distributor hears a whisper of 12 words or fewer. When it's time to show the client something, they turn the laptop and the screen shows only the client-safe half: plain words, Gurmukhi with a roman line, and the maths behind every number.

2. The model never does the maths. In the demo, a client wants ₹8 lakh in five years. A deterministic engine turns that into a ₹11,75,462 target and a gap of ₹8,610 a month. She isn't ready for that, so she starts at ₹5,000 and raises it 10% every year, and she can check every step herself.

3. Fairness runs both ways. On the client's screen: her FD return after tax at her slab, what a 20% market dip would do, and what waiting a year would cost.

4. Client details never reach any AI service. Names, phone numbers and PAN become tokens before any call to Gemini, Vertex AI Search or ADK, and the name comes back only on the local screen.

5. Compliance sits in the loop. Ask for ₹50 lakh in PMS and the coach hands over to the branch head instead of pitching. Five deliberately tough households, from a retiree wanting 12% "safe" income to an exporter asking for stock tips, can be fired live to test it.

Offline today: 40 of 40 evaluation scenarios pass. The live run on Cloud Run is tonight. Everything in the demo is synthetic data.

Stack: Gemini Live API on Vertex AI, Google ADK, Vertex AI Search, Cloud Run, Firestore.

@Google Cloud @YourStory @Hack2skill
#BuildwithGemini
```

---

## Post #2 · Sunday · video launch

```text
Here's Nivesh Vaani in under two minutes: [PENDING_VIDEO_URL]

One client meeting, in Punjabi:

1. Before she sits down, the distributor reads a three-line brief and an agenda.
2. She wants ₹8 lakh in five years. The coach works out a ₹11,75,462 target and a ₹8,610 monthly gap in Python, not in the model.
3. She cuts the coach off with "FD hi theek hai". It stops and answers from a cited playbook card.
4. The laptop turns to her: tax at her slab, a 20% dip test, the cost of waiting, and the formula behind each number.
5. She asks for ₹50 lakh in PMS. It hands over to the branch head instead of pitching.
6. She confirms by voice: ₹5,000 a month to start, 10% more each year. Nothing reaches the CRM until the distributor approves, and she leaves with a take-home carrying the same receipt code as the audit packet.

Client details never reach any AI service. 40 evaluation scenarios offline + all 5 tough households (s40) verified live on Cloud Run with zero PII leaks (~₹0.80/session).

Try it: https://nivesh-vaani-plf2vjqcfa-uc.a.run.app
Code: https://github.com/swaritbkp/NiveshVani

Thanks @Google Cloud, @YourStory and @Hack2skill for the Build with Google Gemini programme.

#BuildwithGemini
```
