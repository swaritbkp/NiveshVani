"""Roman-script titles for the Client View, so a client who reads neither Gurmukhi nor
Devanagari still gets the line in their language (every client_safe_view carries one)."""

from __future__ import annotations

ROMAN: dict[str, str] = {
    # Punjabi (Gurmukhi)
    "ਕੋਈ ਜਲਦੀ ਨਹੀਂ, ਇੱਕ ਕਦਮ": "Koi jaldi nahin, ikk kadam",
    "ਜਾਣਨ ਯੋਗ ਗੱਲਾਂ": "Jaanan yog gallan",
    "ਮਾਹਿਰ ਤੁਹਾਡੇ ਨਾਲ ਗੱਲ ਕਰਨਗੇ": "Maahir tuhade naal gall karange",
    "ਤੁਹਾਡੀ ਯੋਜਨਾ ਅਤੇ ਸਮੀਖਿਆ": "Tuhadi yojana ate samikhia",
    "ਤੁਹਾਡਾ ਟੀਚਾ, ਕਦਮ-ਦਰ-ਕਦਮ": "Tuhada teecha, kadam-dar-kadam",
    "ਪਰਿਵਾਰ ਲਈ ਸੰਤੁਲਿਤ ਮਿਸ਼ਰਣ": "Parivaar layi santulit mishran",
    "ਕਾਰੋਬਾਰ ਤੇ ਘਰ ਦਾ ਪੈਸਾ ਵੱਖ": "Karobaar te ghar da paisa vakh",
    "ਤਿੰਨ ਹਿੱਸਿਆਂ ਵਿੱਚ ਮਹੀਨੇ ਦੀ ਆਮਦਨ": "Tinn hisseyan vich maheene di aamdan",
    "ਅੱਜ ਦੇ ਟੀਚੇ ਨਾਲ ਫ਼ੰਡ ਦੀ ਪਰਖ": "Ajj de teeche naal fund di parakh",
    "ਯੂਨਿਟ ਦੀ ਕੀਮਤ ਤੇ ਮੁੱਲ": "Unit di keemat te mull",
    "ਘੱਟ ਫ਼ੰਡ, ਸਾਫ਼ ਤਸਵੀਰ": "Ghatt fund, saaf tasveer",
    # Hindi (Devanagari)
    "कोई जल्दी नहीं, एक कदम": "Koi jaldi nahin, ek kadam",
    "जानने योग्य बातें": "Jaanne yogya baatein",
    "विशेषज्ञ आपसे बात करेंगे": "Visheshagya aapse baat karenge",
    "आपकी योजना और समीक्षा": "Aapki yojana aur sameeksha",
    "आपका लक्ष्य, कदम-दर-कदम": "Aapka lakshya, kadam-dar-kadam",
    "परिवार के लिए संतुलित मिश्रण": "Parivaar ke liye santulit mishran",
    "कारोबार और घर का पैसा अलग": "Karobaar aur ghar ka paisa alag",
    "तीन हिस्सों में महीने की आमदनी": "Teen hisson mein maheene ki aamdani",
    "आज के लक्ष्य से फ़ंड की परख": "Aaj ke lakshya se fund ki parakh",
    "यूनिट की कीमत और मूल्य": "Unit ki keemat aur moolya",
    "कम फ़ंड, साफ़ तस्वीर": "Kam fund, saaf tasveer",
}


def roman_title(title_local: str, title_en: str) -> str:
    """Roman form of a local title: itself if already Latin, the table, else English."""
    if title_local.isascii():
        return title_local or title_en
    return ROMAN.get(title_local, title_en)
