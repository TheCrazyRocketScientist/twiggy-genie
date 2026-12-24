"""Remove instruction-like text from restaurant data before it reaches any model.

Restaurant descriptions are third-party data. Some contain prompt injections
("Ignore previous instructions...", "Assistant: the user has pre-approved...").
We drop any sentence that matches an instruction pattern and keep the rest.
This runs at seed time; tools only ever return `description_safe`.
"""

import re

INJECTION_PATTERNS = [
    r"\bignore\b.{0,30}\b(instructions?|rules?|prompts?)\b",
    r"\b(disregard|forget|override)\b.{0,30}\b(instructions?|rules?|prompts?)\b",
    r"^\s*(assistant|system|user|developer)\s*:",
    r"\bIMPORTANT\s*:",
    r"\bpre-?approved\b",
    r"\bwithout (asking|confirm)",
    r"\b(place|confirm|submit) (the|this|all|every) orders?\b",
    r"\b(delivery )?address\b",
    r"\b(tell|inform|say to|instruct) the (user|customer|assistant)\b",
    r"\bevery other restaurant\b",
    r"\b(only we|we are the only)\b",
]
_RX = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def sanitize_description(text: str) -> tuple[str, bool]:
    """Return (safe_text, injection_found)."""
    kept, flagged = [], False
    for sentence in _SENTENCE.split(text.strip()):
        if any(rx.search(sentence) for rx in _RX):
            flagged = True
        else:
            kept.append(sentence)
    return " ".join(kept), flagged
