# LinkedIn drafts (not posted)

Drafts only. Nothing here goes out until Swarit reads it and posts it himself. Check two things
before posting: the repo link (the repo stays private until the live run passes) and every number
in brackets, which must come from tonight's live run, not from the mock.

---

## Post #1 · Saturday · build in public

Most mutual fund distributors in Punjab sell in Punjabi, across a shop counter, with traffic outside.
Sales training is in English, and it happens in a classroom.

This week I'm building **Nivesh Vaani** for the Build with Google Gemini hackathon: an in-ear coach
that listens to a client meeting and whispers a cue of 12 words or fewer, only when it matters.

What I've learnt building it so far:

- Barge-in is a systems problem, not a model problem. When the client interrupts, every queued audio
  frame from the old turn has to die. I stamp each frame with a turn number and drop stale ones before
  they reach the earbud.
- Compliance has to sit in the loop, not in a disclaimer. A ₹50 lakh PMS request is outside a mutual
  fund distributor's licence, so a guardrail forces an escalation before the model can pitch anything.
- Maths never goes to the model. SIP numbers are computed in Python and the model only says them.

Stack: Gemini Live API on Vertex AI, Google ADK for branch insights, Cloud Run, Firestore.
All client data is synthetic.

Demo video tomorrow.

@Google Cloud @YourStory @Hack2skill
#BuildwithGemini #GeminiLiveAPI #FinTech #VoiceAI

---

## Post #2 · Sunday · video launch

Here's **Nivesh Vaani** in 110 seconds. [VIDEO]

One client meeting, in Punjabi:

1. She states a goal. The coach moves the conversation to the right SPIN stage and works out a
   ₹[X] monthly SIP.
2. She says "FD hi theek hai" and cuts the coach off. It stops in [Y] ms and answers from a cited
   playbook card.
3. She asks for ₹50 lakh in PMS. It escalates to the branch head instead of pitching.
4. She changes the SIP. The read-back catches it, and nothing reaches the CRM until the distributor
   approves.

Under the hood: Gemini Live ([MODEL]) on Vertex AI, ADK, Cloud Run. [14/14] evaluation scenarios
pass, including prompt injection, a Vertex AI Search outage and a replayed webhook.

Code: [REPO LINK once public]

Thanks @Google Cloud, @YourStory and @Hack2skill for the Build with Google Gemini programme.

#BuildwithGemini #GeminiLiveAPI #FinTech #VoiceAI
