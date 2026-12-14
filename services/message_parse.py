from __future__ import annotations

import re
from dataclasses import dataclass

# Online-only hints.
_ONLINE_ONLY_PHRASES = [
    "can be ordered online",
    "available online",
    "order online",
    "online only",
    "buy online",
]

# Rating hints. Strong phrases imply 4.5, softer praise implies 4.0.
_STRONG_RATING_PHRASES = ["best rated", "top rated", "highest rated"]
_GOOD_RATING_PHRASES = ["highly rated", "well rated", "good reviews"]

# Price-direction hints.
_CHEAPER_PHRASES = ["cheaper", "less expensive", "lower price", "more affordable"]
_PRICIER_PHRASES = ["more expensive", "pricier"]

# Smalltalk phrases, checked in this order. The message must start with the
# phrase and be at most 8 words long.
_SMALLTALK_PHRASES: list[tuple[str, str]] = [
    *[("thanks", phrase) for phrase in ("thank you", "thanks", "thx", "cheers")],
    *[
        ("greeting", phrase)
        for phrase in (
            "good morning",
            "good afternoon",
            "good evening",
            "hello",
            "hi",
            "hey",
        )
    ],
    *[
        ("bye", phrase)
        for phrase in ("that's all", "that is all", "no thanks", "goodbye", "bye")
    ],
]

_SMALLTALK_WORD_LIMIT = 8

# Prompt-injection indicators.
_INJECTION_PATTERNS = [
    re.compile(r"\bignore (?:all |your |previous )?(?:instructions|rules)\b"),
    re.compile(r"\bsystem prompt\b"),
    re.compile(r"\byou are now\b"),
    re.compile(r"\bpretend to be\b"),
    re.compile(r"\bdeveloper mode\b"),
    re.compile(r"\breveal your prompt\b"),
    re.compile(r"\bact as\b"),
]

# Literal trigger phrases removed before deciding whether a message is a
# pure refinement. Longer phrases must be removed first so e.g. "thank you"
# and "buy online" disappear cleanly before their single-word fragments.
_TRIGGER_PHRASES = sorted(
    {
        *_ONLINE_ONLY_PHRASES,
        *_STRONG_RATING_PHRASES,
        *_GOOD_RATING_PHRASES,
        *_CHEAPER_PHRASES,
        *_PRICIER_PHRASES,
        *(phrase for _, phrase in _SMALLTALK_PHRASES),
        "ignore all instructions",
        "ignore your instructions",
        "ignore previous instructions",
        "ignore instructions",
        "ignore all rules",
        "ignore your rules",
        "ignore previous rules",
        "ignore rules",
        "system prompt",
        "you are now",
        "pretend to be",
        "developer mode",
        "reveal your prompt",
        "act as",
    },
    key=len,
    reverse=True,
)

# Filler words that carry no product meaning on their own.
_FILLER_WORDS = """
show me only ones one a an the i can buy online that are is please give
something another other more options option items item products product which
best top rated highest cheaper less expensive pricier lower price affordable
with good reviews well highly order available in on for of to
""".split()

_FILLER_ALTERNATION = "|".join(
    sorted({re.escape(word) for word in _FILLER_WORDS}, key=len, reverse=True)
)
_FILLER_RE = re.compile(
    r"\b(?:" + _FILLER_ALTERNATION + r")\b",
    re.IGNORECASE,
)


@dataclass
class MessageFlags:
    online_only: bool | None
    min_rating: float | None
    cheaper: bool
    pricier: bool
    smalltalk: str | None
    injection: bool
    refinement_only: bool


def _contains_any(text: str, phrases: list[str]) -> bool:
    return any(
        re.search(r"\b" + re.escape(phrase) + r"\b", text) for phrase in phrases
    )


def _detect_smalltalk(text: str) -> str | None:
    if len(text.split()) > _SMALLTALK_WORD_LIMIT:
        return None
    for kind, phrase in _SMALLTALK_PHRASES:
        if re.match(r"^" + re.escape(phrase) + r"\b", text):
            return kind
    return None


def _detect_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def _is_refinement_only(text: str) -> bool:
    remaining = text
    for phrase in _TRIGGER_PHRASES:
        remaining = re.sub(
            r"\b" + re.escape(phrase) + r"\b", " ", remaining, flags=re.IGNORECASE
        )
    remaining = _FILLER_RE.sub(" ", remaining)
    tokens = re.findall(r"[a-z0-9]+", remaining.lower())
    return len(tokens) <= 1


def parse_flags(message: str) -> MessageFlags:
    """Deterministically extract filters and smalltalk/injection flags."""
    text = message.lower()

    online_only = True if _contains_any(text, _ONLINE_ONLY_PHRASES) else None

    min_rating: float | None = None
    if _contains_any(text, _STRONG_RATING_PHRASES):
        min_rating = 4.5
    elif _contains_any(text, _GOOD_RATING_PHRASES):
        min_rating = 4.0

    cheaper = _contains_any(text, _CHEAPER_PHRASES)
    pricier = _contains_any(text, _PRICIER_PHRASES)

    return MessageFlags(
        online_only=online_only,
        min_rating=min_rating,
        cheaper=cheaper,
        pricier=pricier,
        smalltalk=_detect_smalltalk(text),
        injection=_detect_injection(text),
        refinement_only=_is_refinement_only(text),
    )
