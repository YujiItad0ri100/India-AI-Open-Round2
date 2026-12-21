import re
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# --- PII MASKING ---
_PHONE_RE = re.compile(r"(?:\+91[\s\-]?|91[\s\-]?|0)?\b[6-9]\d{9}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def mask_pii(
    text: str,
    known_phones: list[str] | None = None,
    known_addresses: list[str] | None = None,
) -> str:
    """Mask phone numbers, emails, and known customer addresses before LLM/logs."""
    if not text:
        return text
    out = text
    for addr in known_addresses or []:
        if addr and len(addr.strip()) >= 6:
            out = re.sub(re.escape(addr.strip()), "[ADDRESS]", out, flags=re.IGNORECASE)
    for phone in known_phones or []:
        digits = re.sub(r"\D", "", phone or "")
        if len(digits) >= 10:
            last10 = digits[-10:]
            out = re.sub(rf"(?:\+?91[\s\-]?)?{re.escape(last10)}", "[PHONE]", out)
    out = _PHONE_RE.sub("[PHONE]", out)
    out = _EMAIL_RE.sub("[EMAIL]", out)
    return out


# --- LANGUAGE DETECTION ---
_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_HINGLISH_MARKERS = re.compile(
    r"\b(haan|hanji|nahi|nhi|kal|parso|aaj|subah|dopahar|shaam|sham|"
    r"bhejo|bhejna|band|karo|kardo|kar|do|hai|mera|meri|mere|mera|"
    r"ghar|gali|paas|ke|se|ko|aur|nahin|sahi|galat|thik|theek|order|"
    r"nahi|chahiye|chahie|aao|aana|aa|jaiye|paisa|paise|cash|waapis|wapas|"
    r"de|dena|kya|kyun|kab|kahan|kaun|abhi|baad|mein|me|batao|bata)\b",
    re.IGNORECASE,
)


def detect_language(text: str, fallback: str = "en") -> str:
    if not text or not text.strip():
        return fallback
    if _TAMIL_RE.search(text):
        return "ta"
    if _DEVANAGARI_RE.search(text):
        return "hi"
    hits = len(_HINGLISH_MARKERS.findall(text))
    if hits >= 2 or (hits >= 1 and fallback == "hinglish"):
        return "hinglish"
    if hits == 1 and re.search(
        r"\b(haan|nahi|nhi|parso|shaam|dopahar|subah|bhejna|chahiye|kardo|sahi|galat|theek)\b",
        text,
        re.IGNORECASE,
    ):
        return "hinglish"
    return fallback if fallback in ("en", "hinglish", "hi", "ta") else "en"


# --- OPT-OUT DETECTION ---
_OPT_OUT_RE = re.compile(
    r"^\s*stop\b|\bstop\s+bhejna\b|\bbhejna\s+band\s+karo\b|\bmessage\s+band\s+karo\b|"
    r"\bdon'?t\s+message\b|\bdo\s+not\s+message\b|\bunsubscribe\b|\bopt\s*out\b|"
    r"मैसेज\s*बंद\s*करो|बंद\s*करो|स्टॉप|நிறுத்து|மெசேஜ்\s*வேண்டாம்",
    re.IGNORECASE,
)


def detect_opt_out(text: str) -> bool:
    return bool(_OPT_OUT_RE.search(text or ""))


# --- ABUSE DETECTION ---
_ABUSE_RE = re.compile(
    r"\b(idiot|idiots|stupid|useless|scam|scammers|fraud|cheat|cheaters|fuck|fucking|"
    r"shit|bastard|asshole|bloody|shut\s*up|bakwas|bekaar|bekar|pagal|bewakoof|badtameez|chor|"
    r"harami|kamina|nikamme|waste\s+of\s+time|dimaag\s+mat\s+khao|go\s+to\s+hell|pathetic)\b|"
    r"बेवकूफ|बकवास|चोर|ठग|फर्जी|बेकार|दिमाग\s*मत\s*खा|"
    r"முட்டாள்|மோசடி|ஏமாற்று|பயனற்றவர்கள்|தொல்லை",
    re.IGNORECASE,
)


def detect_abuse(text: str) -> bool:
    return bool(_ABUSE_RE.search(text or ""))


# --- REFUND / DISCOUNT / PROMISE DETECTION ---
_PROMISE_TRIGGER_RE = re.compile(
    r"\b(discount|refund|coupon|promo|offer|cashback|free\s+delivery|waive|off\b|percent|%)\b|"
    r"छूट|रिफंड|डिस्काउंट|कूपन|मुफ्त|फ्री|"
    r"தள்ளுபடி|பணம்\s*திரும்ப|ரூபாய்\s*குறை",
    re.IGNORECASE,
)

_OUTGOING_PROMISE_RE = re.compile(
    r"\b(we\s+will\s+give\s+(you\s+)?a?\s*(discount|refund|coupon|cashback|offer)|"
    r"guaranteed\s+refund|free\s+delivery\s+for\s+you|extra\s+\d+%\s*off|"
    r"i\s+(can|will)\s+offer\s+(you\s+)?\d+%|discount\s+applied)\b",
    re.IGNORECASE,
)


def detect_promise_request(text: str) -> bool:
    return bool(_PROMISE_TRIGGER_RE.search(text or ""))


def contains_forbidden_promise(text: str) -> bool:
    return bool(_OUTGOING_PROMISE_RE.search(text or ""))


# --- CONFIRMATION DETECTION ---
_CONFIRM_YES_RE = re.compile(
    r"^\s*(?:yes|yep|yeah|correct|confirm|confirmed|ok|okay|sure|fine|go\s+ahead|"
    r"haan|ha|han|hanji|ji|sahi|theek|thik|bilkul|pakka|"
    r"हाँ|हां|जी|सही|ठीक|पक्का|ஆம்|சரி|ஆமா)(?:[\s,.!]|$)",
    re.IGNORECASE,
)


def is_confirmation_yes(text: str) -> bool:
    return bool(_CONFIRM_YES_RE.search((text or "").strip()))


# --- PINCODE VALIDATION ---
_PINCODE_FORMAT_RE = re.compile(r"^[1-9]\d{5}$")


def is_valid_pincode_format(pincode: str | None) -> bool:
    return bool(pincode and _PINCODE_FORMAT_RE.match(pincode.strip()))


def extract_pincode_candidates(text: str) -> list[str]:
    """Return numeric tokens of length 5 or 6 that look like pincode attempts."""
    return re.findall(r"(?<!\d)\d{5,6}(?!\d)", text or "")


# --- IST DATE VALIDATION ---
VALID_SLOTS = ("morning", "afternoon", "evening")


def ist_today() -> datetime:
    return datetime.now(IST)


def valid_reattempt_dates() -> list[str]:
    """Return valid ISO dates (today..+3 days IST) excluding Sundays."""
    today = ist_today().date()
    dates: list[str] = []
    for offset in range(0, 4):
        d = today + timedelta(days=offset)
        if d.weekday() != 6:  # 6 == Sunday
            dates.append(d.isoformat())
    return dates


def resolve_reattempt_date(day_offset: int | None = None, date_str: str | None = None) -> tuple[str | None, str | None]:
    """Validate and resolve a reattempt date in IST (today..+3, not Sunday).
    Returns (iso_date, error_message).
    """
    today = ist_today().date()
    target = None
    if date_str:
        try:
            target = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return None, "invalid_date_format"
    elif day_offset is not None:
        if day_offset < 0 or day_offset > 3:
            return None, "date_out_of_range"
        target = today + timedelta(days=day_offset)
    else:
        return None, "missing_date"

    delta = (target - today).days
    if delta < 0 or delta > 3:
        return None, "date_out_of_range"
    if target.weekday() == 6:
        return None, "sunday_not_allowed"
    return target.isoformat(), None
