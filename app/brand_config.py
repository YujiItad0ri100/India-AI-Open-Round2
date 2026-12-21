from typing import TypedDict


class BrandConfig(TypedDict):
    tone: str
    allowed_actions: list[str]
    languages: list[str]
    support_contact: str


DEFAULT_BRAND_CONFIG: BrandConfig = {
    "tone": "warm, concise, helpful",
    "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
    "languages": ["en", "hinglish", "hi", "ta"],
    "support_contact": "Dellivery Ops Support",
}

BRAND_CONFIGS: dict[str, BrandConfig] = {
    "boAt": {
        "tone": "friendly, energetic, crisp",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "boAt x Dellivery Support",
    },
    "Bewakoof": {
        "tone": "casual, polite, upbeat",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "Bewakoof Delivery Desk",
    },
    "Snitch": {
        "tone": "smart, brief, courteous",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "Snitch Delivery Desk",
    },
    "Plum": {
        "tone": "gentle, caring, clear",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "Plum Care Desk",
    },
    "Mamaearth": {
        "tone": "warm, reassuring, polite",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "Mamaearth Care Desk",
    },
    "Wakefit": {
        "tone": "professional, reassuring, structured",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "Wakefit Delivery Desk",
    },
    "Lenskart Lite": {
        "tone": "helpful, precise, calm",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "Lenskart Delivery Desk",
    },
    "Sugar Cosmetics": {
        "tone": "warm, crisp, respectful",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "Sugar Delivery Desk",
    },
    "Bombay Shaving Co": {
        "tone": "direct, courteous, no-nonsense",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "BSC Delivery Desk",
    },
    "The Souled Store": {
        "tone": "friendly, clear, helpful",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": "TSS Delivery Desk",
    },
}


def get_brand_config(brand: str | None) -> BrandConfig:
    if not brand:
        return DEFAULT_BRAND_CONFIG
    return BRAND_CONFIGS.get(brand, DEFAULT_BRAND_CONFIG)
