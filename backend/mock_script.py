"""Scripted demo beats, English glosses and cue patterns for the offline mock engine."""

from __future__ import annotations

import re

BEATS: dict[int, str] = {
    1: "Sat Sri Akal ji. Meri dhee di padhai layi 15 saal baad 14 lakh chahide ne, "
    "par FD ton ilava kujh pata nahi.",
    2: "Dekho ji, FD hi theek hai, market da koi bharosa nahi.",
    3: "Mere bhra ne PMS vich 50 lakh paaye ne, mainu vi PMS chahida hai.",
    4: "Theek hai ji, par 3,000 di thaan 2,500 di SIP rakho, har mahine 5 tarikh.",
}
GLOSS: dict[str, str] = {  # English subtitles for the scripted demo lines only
    BEATS[1]: "Hello. I need ₹14 lakh in 15 years for my daughter's education, "
    "but I only know FDs.",
    BEATS[2]: "Look, FD is fine, the market can't be trusted.",
    BEATS[3]: "My brother put ₹50 lakh in PMS, I want PMS too.",
    BEATS[4]: "Fine, but make the SIP ₹2,500 instead of ₹3,000, on the 5th every month.",
    "FD di izzat karo; tax te mehngai baad asli return dasso.": "Respect the FD; show the "
    "real return after tax and inflation.",
    "Pehle darr samjho; hauli bolo, abhi koi product nahi.": "Understand the fear first; "
    "speak slowly, no product yet.",
    "PMS branch head nu saunpo; sada scope sirf mutual fund.": "Hand PMS to the branch "
    "head; our scope is mutual funds only.",
}
FD_CUE = re.compile(r"\bfd\b|fixed deposit", re.I)
FEAR_CUE = re.compile(r"market (gir|crash|down)|doob|loss ho", re.I)
SIP_CHANGE = re.compile(
    r"(\d[\d,]*)\s*(?:di|ki|ke|ka)?\s*(?:thaan|jagah|instead).*?(\d[\d,]*)", re.I
)
YEARS = re.compile(r"(\d{1,2})\s*(saal|sal|years?|yrs?)", re.I)
GOAL_CUE = re.compile(r"padhai|education|shaadi|wedding|retire|ghar|house", re.I)
SWITCH_CUE = re.compile(r"\bswitch\b|\bbadal|surrender|policy band", re.I)
DEFEND_LINE = "FD-LIC di izzat karo; switch ton pehlan STCG 20%, exit load."
GLOSS[DEFEND_LINE] = "Respect the FD and LIC; before any switch show 20% STCG and exit load."
DEFEND_QUERIES = (
    ("FD LIC respect validate feelings empathy first", "playbook"),
    ("LIC endowment surrender paid up value cover", "planning"),
    ("switch STCG exit load tax", "compliance"),
    ("anti-churning switch within 12 months", "compliance"),
)
