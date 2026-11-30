from __future__ import annotations

import re
import unicodedata

from app.services import ParseResult


CATEGORY_KEYWORDS: dict[str, dict[str, int]] = {
    "roads": {
        "pothole": 4, "potholes": 4, "road damage": 4, "damaged road": 4,
        "broken road": 4, "footpath": 3, "pavement": 2, "signage": 2,
        "road": 1, "street": 1, "highway": 1, "traffic": 1,
        "गड्ढा": 4, "गड्ढे": 4, "सड़क": 1, "सडक": 1, "रास्ता": 1,
        "मार्ग": 1, "फुटपाथ": 3, "क्षतिग्रस्त सड़क": 4,
        "gantalu": 4, "gunta": 3, "guntalu": 4, "sarak": 2, "rasta": 2,
        "రోడ్డు": 1, "గుంత": 4, "గుంతలు": 4, "రహదారి": 2,
        "గుంతల": 4, "ఫుట్ పాత్": 3,
    },
    "water": {
        "no water": 5, "water leak": 5, "water shortage": 4, "pipeline": 4,
        "pipe line": 4, "leakage": 4, "leak": 3, "water": 1, "tap": 2,
        "tanker": 3, "low supply": 3, "drinking water": 3,
        "पाइपलाइन": 4, "लीकेज": 4, "पानी": 2, "नल": 2, "टैंकर": 3,
        "पानी नहीं": 5, "कम पानी": 4, "रिसाव": 4,
        "pani": 2, "pipeline leak": 6, "pipe": 2,
        "నీళ్లు": 2, "నీరు": 2, "పైపు": 2, "లీక్": 4, "కుళాయి": 2,
        "ట్యాంకర్": 3, "నీరు లేదు": 5,
    },
    "sanitation": {
        "garbage": 4, "trash": 4, "dustbin": 4, "waste": 2, "dump": 3,
        "collection": 2, "toilet": 3, "sanitation": 3, "cleanliness": 2,
        "कचरा": 4, "कूड़ा": 4, "गंदगी": 3, "डस्टबिन": 4, "शौचालय": 4,
        "kachra": 4, "garbage collection": 5,
        "చెత్త": 4, "చెత్తకుప్ప": 5, "మరుగుదొడ్డి": 4, "పారిశుధ్యం": 3,
        "chetta": 4,
    },
    "drainage": {
        "blocked drain": 6, "drain": 4, "drainage": 4, "sewage": 4,
        "waterlogging": 5, "water logging": 5, "flooding": 4, "overflow": 3,
        "manhole": 4, "gutter": 3, "nalla": 3,
        "नाला": 4, "नाली": 4, "सीवर": 4, "जाम": 2, "जलभराव": 5,
        "मैनहोल": 4, "अधिप्रवाह": 4,
        "డ్రైనేజీ": 4, "కాలువ": 4, "మురుగు": 4, "మురుగునీరు": 5,
        "మ్యాన్ హోల్": 4, "నీటి నిల్వ": 5,
    },
    "lighting": {
        "streetlight": 5, "street light": 5, "public lighting": 5,
        "power outage": 5, "lamp": 3, "light": 1, "dark": 2,
        "exposed wire": 5, "live wire": 5, "wire": 2, "power": 2,
        "स्ट्रीट लाइट": 5, "बत्ती": 4, "अंधेरा": 3, "बिजली": 2,
        "खुला तार": 5, "बिजली कटौती": 5,
        "వీధి దీపం": 5, "లైట్": 3, "చీకటి": 3, "విద్యుత్": 2,
        "తీగ": 2, "లైట్లు": 3,
    },
    "public_spaces": {
        "park": 4, "playground": 4, "public building": 4, "bus shelter": 4,
        "bench": 3, "public facility": 4, "parking": 2,
        "पार्क": 4, "खेल का मैदान": 4, "सार्वजनिक भवन": 4, "बस आश्रय": 4,
        "పార్క్": 4, "బస్ షెల్టర్": 4, "ప్రజా భవనం": 4,
    },
    "environment": {
        "pollution": 5, "air quality": 4, "noise": 4, "tree": 4,
        "water body": 4, "dumping": 3, "smoke": 3,
        "प्रदूषण": 5, "शोर": 4, "पेड़": 4, "धुआँ": 3,
        "కాలుష్యం": 5, "శబ్దం": 4, "చెట్టు": 4,
        "pradushan": 5,
    },
}

CATEGORY_SLUGS: tuple[str, ...] = tuple(CATEGORY_KEYWORDS) + ("other",)

SUBCATEGORY_KEYWORDS: dict[str, dict[str, dict[str, int]]] = {
    "roads": {
        "pothole": {"pothole": 5, "potholes": 5, "गड्ढा": 5, "गड्ढे": 5, "gantalu": 5, "gunta": 5, "guntalu": 5, "గుంత": 5, "గుంతలు": 5},
        "road_damage": {"road damage": 5, "damaged road": 5, "broken road": 5, "क्षतिग्रस्त सड़क": 5, "దెబ్బతిన్న రహదారి": 5},
        "transport": {"bus": 4, "auto": 3, "metro": 4, "public transport": 5, "बस": 4, "బస్": 4, "ప్రజా రవాణా": 5},
        "unsafe_road": {"unsafe": 5, "danger": 3, "accident": 4, "असुरक्षित": 5, "ప్రమాదకర": 5},
        "footpath": {"footpath": 5, "pavement": 4, "फुटपाथ": 5, "ఫుట్ పాత్": 5},
        "signage": {"sign": 4, "signage": 5, "signal": 4, "संकेत": 5, "సూచికలు": 5},
    },
    "water": {
        "pipeline_leak": {"pipeline": 5, "pipe": 4, "leak": 4, "leakage": 5, "पाइपलाइन": 5, "लीकेज": 5, "रिसाव": 5, "పైపు": 5, "లీక్": 5},
        "water_quality": {"quality": 5, "dirty water": 5, "contaminated": 5, "गुणवत्ता": 5, "నాణ్యత": 5},
        "public_tap": {"tap": 5, "public tap": 6, "नल": 5, "కుళాయి": 5},
        "low_supply": {"low supply": 5, "low pressure": 5, "less water": 5, "कम पानी": 5, "తక్కువ నీటి": 5},
        "no_water": {"no water": 6, "पानी नहीं": 6, "नहीं पानी": 6, "నీరు లేదు": 6, "నీళ్లు లేవు": 6},
        "tanker_service": {"tanker": 6, "टैंकर": 6, "ట్యాంకర్": 6},
    },
    "sanitation": {
        "garbage": {"garbage": 5, "trash": 5, "कचरा": 5, "कूड़ा": 5, "kachra": 5, "చెత్త": 5, "chetta": 5},
        "public_toilet": {"toilet": 6, "शौचालय": 6, "మరుగుదొడ్డి": 6},
        "collection": {"collection": 5, "collect": 4, "संग्रह": 5, "సేకరణ": 5},
        "open_dump": {"dump": 5, "open dump": 6, " खुले में": 5, "బహిరంగ": 5},
        "missed_collection": {"missed collection": 8, "missed": 5, "not collected": 6, "नहीं उठाया": 6, "జరగలేదు": 6},
    },
    "drainage": {
        "blocked_drain": {"blocked": 5, "blocked drain": 6, "drain": 3, "जाम": 5, "बंद नाली": 6, "మూసుకుపోయిన": 6, "కాలువ": 3},
        "sewage": {"sewage": 6, "सीवर": 6, "మురుగు": 6},
        "flooding": {"waterlogging": 6, "water logging": 6, "flooding": 6, "जलभराव": 6, "నీటి నిల్వ": 6},
        "manhole": {"manhole": 6, "मैनहोल": 6, "మ్యాన్ హోల్": 6},
        "sewage_overflow": {"sewage overflow": 8, "overflow": 6, "पॉंग": 5, "పొంగిపొర్ల": 6, "अधिप्रवाह": 6},
    },
    "lighting": {
        "streetlight": {"streetlight": 6, "street light": 6, "स्ट्रीट लाइट": 6, "వీధి దీపం": 6, "లైట్": 4},
        "power": {"power": 5, "बिजली": 5, "విద్యుత్": 5},
        "public_lighting": {"public lighting": 6, "सार्वजनिक रोशनी": 6, "ప్రజా దీపాలు": 6},
        "exposed_wire": {"exposed wire": 6, "live wire": 6, "खुला तार": 6, "బయటపడిన": 6, "wire": 3},
        "power_outage": {"outage": 6, "no power": 6, "बिजली कटौती": 6, "అంతరాయం": 6},
    },
    "public_spaces": {
        "park": {"park": 6, "पार्क": 6, "పార్క్": 6},
        "public_building": {"public building": 6, "सार्वजनिक भवन": 6, "ప్రజా భవనం": 6},
        "bus_shelter": {"bus shelter": 6, " bus stop": 5, "बस आश्रय": 6, "బస్ షెల్టర్": 6},
        "public_facility": {"facility": 5, "सुविधा": 5, "సదుపాయం": 5, "bench": 4},
    },
    "environment": {
        "pollution": {"pollution": 6, "प्रदूषण": 6, "కాలుష్యం": 6, "pradushan": 6},
        "tree": {"tree": 6, "पेड़": 6, "చెట్టు": 6},
        "water_body": {"water body": 6, "जल निकाय": 6, "జల వనరు": 6},
        "noise": {"noise": 6, "शोर": 6, "శబ్దం": 6},
    },
}

SUBCATEGORY_SLUGS: tuple[str, ...] = tuple(
    f"{category}.{subcategory}"
    for category, subcategories in SUBCATEGORY_KEYWORDS.items()
    for subcategory in subcategories
) + ("other.other",)

SUBCATEGORY_LABELS_EN: dict[str, str] = {
    "pothole": "Pothole", "road_damage": "Damaged road", "transport": "Public transport",
    "unsafe_road": "Unsafe road", "footpath": "Footpath", "signage": "Road signage",
    "pipeline_leak": "Pipeline leak", "water_quality": "Water quality", "public_tap": "Public tap",
    "low_supply": "Low water supply", "no_water": "No water supply", "tanker_service": "Water tanker service",
    "garbage": "Garbage / waste", "public_toilet": "Public toilet", "collection": "Waste collection",
    "open_dump": "Open dumping", "missed_collection": "Missed collection",
    "blocked_drain": "Blocked drain", "sewage": "Sewage", "flooding": "Waterlogging / flooding",
    "manhole": "Manhole", "sewage_overflow": "Sewage overflow",
    "streetlight": "Streetlight", "power": "Electricity", "public_lighting": "Public lighting",
    "exposed_wire": "Exposed wire", "power_outage": "Power outage",
    "park": "Park", "public_building": "Public building", "bus_shelter": "Bus shelter",
    "public_facility": "Public facility", "pollution": "Pollution", "tree": "Tree / green space",
    "water_body": "Water body", "noise": "Noise",
}

SAFETY_KEYWORDS: tuple[str, ...] = (
    "danger", "dangerous", "accident", "open manhole", "live wire", "exposed wire",
    "unsafe", "fire", "electrocution",
    "खतरा", "दुर्घटना", "खुला मैनहोल", "जीवित तार", "असुरक्षित", "आग",
    "khatra", "pramad", "open manhole",
    "ప్రమాదం", "ప్రమాదకర", "మ్యాన్ హోల్", "లైవ్ వైర్", "మంటలు",
)

DELAY_KEYWORDS: tuple[str, ...] = (
    "days", "weeks", "week", "since", "for days", "long time", "pending",
    "दिनों", "सप्ताह", "दिन",
    "రోజులు", "వారాలు", "నుంచి",
)

AFFECTED_RE = re.compile(
    r"\b(\d{1,6})\s*(?:families|family|houses|house|homes|home|people|persons|households|resident(s)?|"
    r"परिवार|घर|लोग|निवासी|కుటుంబాలు|ఇళ్లు|మంది)\b",
    re.IGNORECASE,
)

LEADING_LANDMARK_RE = re.compile(
    r"\b(?:near|opposite|behind|beside|next to|in front of|close to)\s+([^,.;!?\n]{1,100})",
    re.IGNORECASE,
)
TRAILING_LANDMARK_RE = re.compile(
    r"([^\s,.;!?]+(?:\s+[^\s,.;!?]+){0,4})\s+(?:ke paas|के पास|దగ్గర|పక్కన)\b",
    re.IGNORECASE,
)
LANDMARK_STOPWORDS = {
    "leak", "leaking", "pipe", "pipeline", "water", "garbage", "road", "drain",
    "near", "is", "are", "have", "has", "this", "there", "for",
    "since", "with", "and", "behind", "opposite", "in", "on", "at",
    "लीक", "पाइपलाइन", "पानी", "कचरा", "है", "नाला", "सड़क", "गड्ढा",
    "की", "का", "के", "में", "से", "और",
    "లీక్", "పైపు", "నీళ్ల", "నీరు", "చెత్త", "ఉంది", "ఉన్నాయి", "రోడ్డు",
    "గుంత", "కాలువ", "మరియు", "లో", "నుంచి",
}

HINDI_SCRIPT_RE = re.compile(r"[\u0900-\u097f]")
TELUGU_SCRIPT_RE = re.compile(r"[\u0c00-\u0c7f]")


def normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower()


def _matches(normalized: str, keyword: str) -> bool:
    if keyword.isascii():
        return re.search(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])", normalized) is not None
    return keyword in normalized


def _score(normalized: str, registry: dict[str, int]) -> tuple[int, list[str]]:
    total = 0
    matched: list[str] = []
    for keyword, weight in registry.items():
        if _matches(normalized, keyword):
            total += weight
            matched.append(keyword)
    return total, matched


def _best(registry: dict[str, dict[str, int]], normalized: str) -> tuple[str | None, list[str]]:
    scores = {name: _score(normalized, keywords)[0] for name, keywords in registry.items()}
    best = max(scores.values(), default=0)
    if best <= 0:
        return None, []
    winners = [name for name, score in scores.items() if score == best]
    if len(winners) != 1:
        return None, []
    winner = winners[0]
    return winner, _score(normalized, registry[winner])[1]


def detect_language(text: str, language: str | None = None) -> str | None:
    if language in {"en", "hi", "te"}:
        return language
    if HINDI_SCRIPT_RE.search(text):
        return "hi"
    if TELUGU_SCRIPT_RE.search(text):
        return "te"
    return "en" if text.strip() else None


def _affected_count(text: str) -> int | None:
    match = AFFECTED_RE.search(text)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _landmark(text: str) -> str | None:
    trailing = TRAILING_LANDMARK_RE.search(text)
    if trailing:
        words = trailing.group(1).split()
        kept: list[str] = []
        for word in reversed(words):
            if word.lower() in LANDMARK_STOPWORDS:
                break
            kept.append(word)
            if len(kept) == 4:
                break
        if kept:
            postposition = trailing.group(0)[len(trailing.group(1)):].strip()
            return f"{' '.join(reversed(kept))} {postposition}".strip()

    leading = LEADING_LANDMARK_RE.search(text)
    if leading:
        kept = []
        for word in leading.group(1).split()[:6]:
            if word.lower().strip(".,!?") in LANDMARK_STOPWORDS:
                break
            kept.append(word)
        if kept:
            trigger = text[leading.start(0):leading.start(1)]
            return f"{trigger}{' '.join(kept)}".strip()
    return None


def _title(text: str, subcategory: str | None) -> str:
    words = text.split()
    if words:
        return " ".join(words[:8])
    if subcategory:
        short = subcategory.split(".", 1)[-1]
        return f"{SUBCATEGORY_LABELS_EN.get(short, 'Issue')} reported"
    return "Civic issue reported"


def parse_rules(text: str, language: str | None = None) -> ParseResult:
    normalized = normalise(text)
    category, category_keywords = _best(CATEGORY_KEYWORDS, normalized)
    subcategory: str | None = None
    subcategory_keywords: list[str] = []
    if category:
        short, subcategory_keywords = _best(SUBCATEGORY_KEYWORDS[category], normalized)
        if short:
            subcategory = f"{category}.{short}"

    matched = set(category_keywords) | set(subcategory_keywords)
    safety_flag = any(_matches(normalized, keyword) for keyword in SAFETY_KEYWORDS)
    delayed = any(_matches(normalized, keyword) for keyword in DELAY_KEYWORDS)
    urgency = "high" if safety_flag or delayed else "medium"

    return ParseResult(
        category=category,
        subcategory=subcategory,
        title=_title(text, subcategory),
        description=text,
        urgency=urgency,
        safety_flag=safety_flag,
        affected_count=_affected_count(normalized),
        landmark=_landmark(text),
        language=detect_language(text, language),
        method="rules",
        matched_keywords=sorted(matched),
        confidence=None,
    )
