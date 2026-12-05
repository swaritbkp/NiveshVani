"""Client Take-Home Sheet: the agreed plan in plain words, for the client to keep.

Rendered from an approved meeting record only (structured fields, no names, no transcript).
Every value passes `html.escape(quote=True)`; the page ships with a CSP that allows no script,
no images and no network (`default-src 'none'; style-src 'unsafe-inline'`), `no-store` and
`nosniff`. It carries the same fairness note as the Client View and the market-risk line.
"""

from __future__ import annotations

from typing import Any

from backend.audit_packet import PACKET_HEADERS, e
from backend.closure_engine import REVIEW_DAYS, STEP_UP_PCT, plan_lines
from backend.fairness_views import FAIRNESS_NOTE
from backend.wealth_math import fmt_inr

SUMMARY_HEADERS = dict(PACKET_HEADERS)
STYLE = (
    "body{font:16px/1.55 Georgia,'Times New Roman',serif;margin:2rem auto;max-width:40rem;"
    "padding:0 1rem;color:#16191D;background:#F7F5F0}h1{font-size:1.5rem;color:#184E3B}"
    "h2{font:600 .8rem/1.2 system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;"
    "color:#B47B2B;margin-top:1.8rem}table{border-collapse:collapse;width:100%}"
    "th,td{padding:.45rem .2rem;text-align:left;border-bottom:1px solid #e3ddd0;"
    "font-variant-numeric:tabular-nums}th{font-weight:400;color:#555}"
    ".note{font:14px/1.5 system-ui,sans-serif;background:#fff;padding:.8rem 1rem;"
    "border-left:3px solid #184E3B}small{color:#555}"
    ".receipt{font:600 1rem/1.4 Georgia,serif;color:#184E3B;letter-spacing:.04em}"
)
# Labels per script; values (amounts, goal, dates) are the record's own. en_roman is the default.
TEXT: dict[str, dict[str, Any]] = {
    "en_roman": {
        "html_lang": "en",
        "title": "Your plan, agreed today",
        "agreed": "What we agreed",
        "meeting": "Meeting",
        "fair": "Fair to both of us",
        "good": "Good to know",
        "receipt": "Commitment receipt",
        "labels": [
            "Agreed goal",
            "Starter SIP + yearly step-up",
            "SIP date",
            "First action today",
            "Next review",
            "Meeting date",
            "Product",
        ],
        "sip": "₹{sip}/month, +{step}% each year",
        "day": "Day {day} of each month",
        "notes": [
            "You can pause, lower or stop a SIP at any time.",
            "The step-up is optional and can be changed every year.",
            "Figures are illustrative at an assumed return; returns are not guaranteed.",
        ],
        "fairness": FAIRNESS_NOTE,
        "consent": "Your consent to this conversation",
        "consent_words": {
            "granted": "Given",
            "declined_quick_tap": "Not given (quick taps only, no audio)",
            "not_recorded": "Not recorded",
        },
        "verify": "The same code is printed on your distributor's audit packet. It is made from "
        "the agreed terms alone, so any change to the plan changes the code.",
    },
    "pa": {
        "html_lang": "pa",
        "title": "ਅੱਜ ਪੱਕੀ ਹੋਈ ਤੁਹਾਡੀ ਯੋਜਨਾ",
        "agreed": "ਅਸੀਂ ਕੀ ਤੈਅ ਕੀਤਾ",
        "meeting": "ਮੀਟਿੰਗ",
        "fair": "ਦੋਵਾਂ ਲਈ ਨਿਰਪੱਖ",
        "good": "ਜਾਣਨ ਯੋਗ ਗੱਲਾਂ",
        "receipt": "ਵਚਨ ਰਸੀਦ",
        "labels": [
            "ਤੈਅ ਟੀਚਾ",
            "ਸ਼ੁਰੂਆਤੀ SIP + ਸਾਲਾਨਾ ਵਾਧਾ",
            "SIP ਤਾਰੀਖ਼",
            "ਅੱਜ ਦਾ ਪਹਿਲਾ ਕਦਮ",
            "ਅਗਲੀ ਸਮੀਖਿਆ",
            "ਮੀਟਿੰਗ ਦੀ ਤਾਰੀਖ਼",
            "ਫੰਡ",
        ],
        "sip": "₹{sip}/ਮਹੀਨਾ, ਹਰ ਸਾਲ +{step}%",
        "day": "ਹਰ ਮਹੀਨੇ ਦੀ {day} ਤਾਰੀਖ਼",
        "notes": [
            "ਤੁਸੀਂ SIP ਕਦੇ ਵੀ ਰੋਕ, ਘਟਾ ਜਾਂ ਬੰਦ ਕਰ ਸਕਦੇ ਹੋ।",
            "ਸਾਲਾਨਾ ਵਾਧਾ ਤੁਹਾਡੀ ਮਰਜ਼ੀ ਹੈ ਅਤੇ ਹਰ ਸਾਲ ਬਦਲਿਆ ਜਾ ਸਕਦਾ ਹੈ।",
            "ਅੰਕੜੇ ਅੰਦਾਜ਼ਨ ਰਿਟਰਨ 'ਤੇ ਸਿਰਫ਼ ਉਦਾਹਰਣ ਹਨ; ਰਿਟਰਨ ਦੀ ਗਾਰੰਟੀ ਨਹੀਂ ਹੈ।",
        ],
        "fairness": "ਇਕੁਇਟੀ ਥੋੜ੍ਹੇ ਸਮੇਂ ਵਿੱਚ ਉੱਪਰ-ਥੱਲੇ ਹੁੰਦੀ ਹੈ; AMFI-ਰਜਿਸਟਰਡ ਡਿਸਟ੍ਰੀਬਿਊਟਰ ਵਜੋਂ ਮੈਨੂੰ AMC "
        "ਤੋਂ ਟ੍ਰੇਲ ਕਮਿਸ਼ਨ ਮਿਲਦਾ ਹੈ, ਤੁਹਾਡੇ ਤੋਂ ਕੋਈ ਵਾਧੂ ਫੀਸ ਨਹੀਂ; ਖੁਦ ਸੰਭਾਲਣ ਵਾਲਿਆਂ ਲਈ Direct "
        "ਪਲਾਨ ਦਾ ਖਰਚਾ ਘੱਟ ਹੁੰਦਾ ਹੈ।",
        "consent": "ਇਸ ਗੱਲਬਾਤ ਲਈ ਤੁਹਾਡੀ ਸਹਿਮਤੀ",
        "consent_words": {
            "granted": "ਦਿੱਤੀ",
            "declined_quick_tap": "ਨਹੀਂ ਦਿੱਤੀ (ਸਿਰਫ਼ ਟੈਪ, ਕੋਈ ਆਡੀਓ ਨਹੀਂ)",
            "not_recorded": "ਦਰਜ ਨਹੀਂ",
        },
        "verify": "ਇਹੀ ਕੋਡ ਤੁਹਾਡੇ ਡਿਸਟ੍ਰੀਬਿਊਟਰ ਦੇ ਆਡਿਟ ਪੈਕੇਟ 'ਤੇ ਛਪਿਆ ਹੈ। ਇਹ ਸਿਰਫ਼ ਤੈਅ ਸ਼ਰਤਾਂ ਤੋਂ ਬਣਦਾ "
        "ਹੈ, ਇਸ ਲਈ ਯੋਜਨਾ ਵਿੱਚ ਕੋਈ ਵੀ ਬਦਲਾਅ ਕੋਡ ਬਦਲ ਦਿੰਦਾ ਹੈ।",
    },
    "hi": {
        "html_lang": "hi",
        "title": "आज तय हुई आपकी योजना",
        "agreed": "हमने क्या तय किया",
        "meeting": "मीटिंग",
        "fair": "दोनों के लिए निष्पक्ष",
        "good": "जानने योग्य बातें",
        "receipt": "प्रतिबद्धता रसीद",
        "labels": [
            "तय लक्ष्य",
            "शुरुआती SIP + सालाना बढ़ोतरी",
            "SIP तारीख़",
            "आज का पहला कदम",
            "अगली समीक्षा",
            "मीटिंग की तारीख़",
            "फ़ंड",
        ],
        "sip": "₹{sip}/महीना, हर साल +{step}%",
        "day": "हर महीने की {day} तारीख़",
        "notes": [
            "आप SIP कभी भी रोक, घटा या बंद कर सकते हैं।",
            "सालाना बढ़ोतरी आपकी मर्ज़ी है और हर साल बदली जा सकती है।",
            "आंकड़े अनुमानित रिटर्न पर सिर्फ़ उदाहरण हैं; रिटर्न की गारंटी नहीं है।",
        ],
        "fairness": "इक्विटी थोड़े समय में ऊपर-नीचे होती है; AMFI-पंजीकृत डिस्ट्रीब्यूटर के रूप में मुझे "
        "AMC से ट्रेल कमीशन मिलता है, आपसे कोई अतिरिक्त फ़ीस नहीं; खुद संभालने वालों के लिए "
        "Direct प्लान का खर्च कम होता है।",
        "consent": "इस बातचीत के लिए आपकी सहमति",
        "consent_words": {
            "granted": "दी गई",
            "declined_quick_tap": "नहीं दी गई (सिर्फ़ टैप, कोई ऑडियो नहीं)",
            "not_recorded": "दर्ज नहीं",
        },
        "verify": "यही कोड आपके डिस्ट्रीब्यूटर के ऑडिट पैकेट पर छपा है। यह सिर्फ़ तय शर्तों से बनता है, "
        "इसलिए योजना में कोई भी बदलाव कोड बदल देता है।",
    },
}


def plan_from_record(record: dict[str, Any]) -> dict[str, Any]:
    """The stored closure plan, or one built from the record's own fields (older records)."""
    plan = record.get("closure_plan")
    if isinstance(plan, dict) and plan.get("starter_sip_inr"):
        return plan
    follow = record.get("follow_up_due") or f"within {REVIEW_DAYS} days"
    return {
        "agreed_goal": record.get("goal") or "Your goal",
        "starter_sip_inr": int(record.get("sip_amount_inr") or 0),
        "step_up_pct": STEP_UP_PCT,
        "first_action_today": "KYC check and SIP mandate",
        "next_review_date": follow,
        "sip_date": record.get("sip_date", 5),
    }


def _rows(pairs: list[tuple[str, Any]]) -> str:
    body = "".join(f"<tr><th scope='row'>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in pairs)
    return f"<table>{body}</table>"


def _plan_rows(plan: dict[str, Any], t: dict[str, Any]) -> list[tuple[str, Any]]:
    values = [value for _, value in plan_lines(plan)]
    sip = fmt_inr(plan["starter_sip_inr"])
    values[1] = t["sip"].format(sip=sip, step=plan["step_up_pct"])
    rows = list(zip(t["labels"][:2] + t["labels"][3:5], values, strict=True))
    if plan.get("sip_date"):
        rows.insert(2, (t["labels"][2], t["day"].format(day=plan["sip_date"])))
    return rows


def _receipt(record: dict[str, Any], t: dict[str, Any]) -> str:
    code = record.get("commitment_receipt_id")
    if not code:
        return ""
    return (
        f"<h2>{e(t['receipt'])}</h2><p class='receipt' id='commitment-receipt'>{e(code)}</p>"
        f"<p><small>{e(t['verify'])}</small></p>"
    )


def render_client_summary(record: dict[str, Any], lang: str = "en_roman") -> str:
    t = TEXT.get(lang, TEXT["en_roman"])
    plan = plan_from_record(record)
    meeting = list(
        zip(t["labels"][5:], (record.get("date"), record.get("product_discussed")), strict=True)
    )
    status = str(record.get("consent_status") or "not_recorded")
    when = str(record.get("consent_recorded_at_utc") or "")
    words = t["consent_words"].get(status, t["consent_words"]["not_recorded"])
    meeting.append((t["consent"], f"{words} · {when} UTC" if when else words))
    notes = "".join(f"<li>{e(n)}</li>" for n in t["notes"])
    body = (
        f"<h1>{e(t['title'])}</h1>"
        f"<h2>{e(t['agreed'])}</h2>{_rows(_plan_rows(plan, t))}"
        f"<h2>{e(t['meeting'])}</h2>{_rows(meeting)}"
        f"<h2>{e(t['fair'])}</h2><p class='note'>{e(t['fairness'])}</p>"
        f"<h2>{e(t['good'])}</h2><ul>{notes}</ul>{_receipt(record, t)}"
    )
    return (
        f"<!doctype html><html lang='{e(t['html_lang'])}'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>Your plan {e(record.get('meeting_id'))}</title><style>{STYLE}</style></head>"
        f"<body>{body}<p><small>Prepared by your AMFI-registered mutual fund distributor; "
        "incidental guidance, not investment advice. Mutual fund investments are subject to "
        "market risks; read all scheme related documents carefully. Synthetic demo data."
        "</small></p></body></html>"
    )
