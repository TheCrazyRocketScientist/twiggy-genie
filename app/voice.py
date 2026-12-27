"""Voice via Sarvam (bonus): speech-to-text that handles code-mixed Hinglish, and Indian-voice text-to-speech.
The key stays server-side. Transcripts are plain text sent through /api/chat, so a spoken "yes" faces the same
confirmation gate as a typed one."""

import base64
import re
from collections import Counter

import httpx

from app.config import SARVAM_API_KEY

API = "https://api.sarvam.ai"
MAX_AUDIO_BYTES = 2_000_000  # Sarvam's synchronous STT takes up to 30 s of audio
HINGLISH = re.compile(r"\b(hai|hain|kya|bhai|aap|karo|kar|nahi|nahin|haan|ji|ke|ka|ki|mein|chahiye|accha|theek)\b", re.I)


class VoiceError(Exception):
    pass


def enabled() -> bool:
    return bool(SARVAM_API_KEY)


async def transcribe(audio: bytes, content_type: str) -> str:
    """Latin-script transcript. mode=translit keeps Hinglish as "haan, order kar do" rather than Devanagari,
    which the confirmation gate's yes-words (and Genie's Hinglish replies) expect."""
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.post(f"{API}/speech-to-text", headers={"api-subscription-key": SARVAM_API_KEY},
                            files={"file": ("speech", audio, content_type)},
                            data={"model": "saaras:v4", "language_code": "hi-IN", "mode": "translit"})
    if r.status_code != 200:
        raise VoiceError(f"speech-to-text failed ({r.status_code})")
    return (r.json().get("transcript") or "").strip()


# Chat replies are written to be read: symbols, abbreviations and one-line-per-item layout. Rewritten here for the
# ear before TTS (deterministic, no extra model call), since Bulbul reads "~" as "tilde" and "ETA" letter by letter.
SPOKEN = [
    (r"[*_#`>|\"“”]|\[[A-Z]\d+\]", ""),                     # markdown, quotes, dish ids
    (r"\bETA\s*[:~]?\s*~?", "arriving in about "),
    (r"~\s*", "about "),
    (r"⭐\s?(\d(?:\.\d)?)", r"rated \1"),
    (r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]", ""),                # other emoji
    (r"(\d)\s*[–-]\s*(\d)", r"\1 to \2"),                              # ranges: 36–48 min
    (r"₹\s?(\d(?:[\d,]*\d)?)", r"\1 rupees"),
    (r"×\s?(\d+)", r"quantity \1"),
    (r"\s*→\s*", " to "),
    (r"\s*·\s*", ", "),
    (r"\b(\d+)\s*mins?\b", r"\1 minutes"),
    (r"\b(\d+)\s*km\b", r"\1 kilometres"),
    (r"\b(\d+)\s*[×x]\s+", r"\1 "),
    (r"\bspice (\d)", r"spice level \1"),
    (r"\be\.g\.", "for example"),
    (r"\s*&\s*", " and "),
    (r":?\s*\n\s*(?:[-•]|\d+[.)])\s+", ". "),                         # list bullets -> one sentence each
    (r"\s*[—–]\s*|\s+-\s+|\s*;\s*", ", "),
    (r"\s*\(([^)]*)\)", r", \1,"),
    (r"\s*\n+\s*", ". "),                                        # one item per line -> one sentence each
    (r",\s*([.!?])", r"\1"),
    (r"([.!?:,])(\s*[.,])+", r"\1"),
    (r"\s{2,}", " "),
]


def screen_text(text: str) -> str:
    """The reply as the user reads it: without markdown symbols and [D123] dish ids."""
    return re.sub(r"[*_#`>|]|\[[A-Z]\d+\]", "", text).strip()


def for_speech(text: str) -> str:
    text = text.strip()
    for pattern, repl in SPOKEN:
        text = re.sub(pattern, repl, text)
    return text.strip(" ,")


# Optional model rewrite for the ear, checked before use. An LLM phrases replies more naturally than the rules
# above, but in a test it also dropped "85" from "Sweet Corner 85". So the rewrite is used only if Sarvam Prism
# (a decision model: one probability, no generated text) judges it faithful to the text on screen; on a low
# score, a timeout or any error, the deterministic for_speech version is spoken. Names, numbers and prices heard
# must match the preview the user is about to say yes to.
REWRITE_PROMPT = (
    "Rewrite the text so a text-to-speech voice can read it aloud naturally. Expand symbols and abbreviations "
    "(rupee sign -> rupees, ~ -> about, ETA -> arriving in, min -> minutes) and turn lists into short spoken "
    "sentences, with a comma between details and a full stop after each item so the voice pauses. Keep every "
    "number as digits (the voice reads them). Never write punctuation or symbol names (no 'dash', 'slash', "
    "'tilde', 'exclamation mark'). Keep every name, "
    "number, price, quantity and the language mix exactly; do not add, drop or change information. Output only "
    "the rewritten text.")
FAITHFUL_QUESTION = {"faithful": {"type": "noul", "instructions": (
    "screen_text is what the user sees. Does spoken_text state every restaurant and dish name, quantity, price, "
    "total, time and address exactly as screen_text does (numbers may be in words or in Hindi), with nothing "
    "missing, added or changed?")}}
FAITHFUL_MIN = 0.9


async def _llm_rewrite(http: httpx.AsyncClient, text: str) -> str:
    r = await http.post(f"{API}/v1/chat/completions", headers={"api-subscription-key": SARVAM_API_KEY}, json={
        "model": "sarvam-105b-conversations", "temperature": 0.2, "max_tokens": 400,
        "messages": [{"role": "system", "content": REWRITE_PROMPT}, {"role": "user", "content": text}]})
    r.raise_for_status()
    content = (r.json()["choices"][0]["message"]["content"] or "").strip()
    if not content:  # null when the model spends its tokens elsewhere
        raise ValueError("empty rewrite")
    return content


async def _faithful_p(http: httpx.AsyncClient, screen: str, spoken: str) -> float:
    r = await http.post(f"{API}/v2/systemone", headers={"api-subscription-key": SARVAM_API_KEY}, json={
        "model": "sarvam-prism", "state": {"screen_text": screen, "spoken_text": spoken},
        "questions": FAITHFUL_QUESTION})
    r.raise_for_status()
    return float(r.json()["answers"]["faithful"]["noul"])


def _numbers(text: str) -> Counter:
    return Counter(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def numbers_kept(rules: str, candidate: str) -> bool:
    """Every number in the reply (price, quantity, minutes, restaurant number) is still in the rewrite. Prism
    missed 3 of 27 rewrites with a whole dish dropped (2 of them previews); this catches those in code."""
    return not (_numbers(rules) - _numbers(candidate))


SPEAK_MAX = 900  # characters; Sarvam takes 2500 but needs 27-41 s for that, too slow for a reply


def clip(script: str) -> str:
    """At most SPEAK_MAX characters, cut at a sentence end and said out loud, so a cut is never silent (a preview
    whose total was cut off must not sound complete)."""
    if len(script) <= SPEAK_MAX:
        return script
    tail = " The rest is on your screen."
    end = script.rfind(". ", 0, SPEAK_MAX - len(tail))
    return script[:end + 1 if end > 0 else SPEAK_MAX - len(tail)] + tail


def without_order_ids(text: str) -> str:
    """Order ids (ORD-6606C7695E) are for the screen; read aloud they are 10 characters of noise."""
    text = re.sub(r"(?i)\b(order(?: placed| cancelled)?)\s*:?\s*\(?ORD-[0-9A-Z]+\)?", r"\1", text)
    return re.sub(r"\bORD-[0-9A-Z]+", "your order", text)


async def speech_script(text: str) -> tuple[str, dict]:
    """What to say for `text`, and how it was chosen: {"source": "model"|"rules", "p": float|None}."""
    text = without_order_ids(text)  # before both versions, so the number check compares like with like
    screen = screen_text(text)[:1500]
    rules = for_speech(text)
    try:
        async with httpx.AsyncClient(timeout=4) as http:
            candidate = for_speech(await _llm_rewrite(http, screen))
            if not numbers_kept(rules, candidate):  # whole texts: a cut must not look like a dropped number
                return clip(rules), {"source": "rules", "p": None, "reason": "numbers changed"}
            p = await _faithful_p(http, screen, candidate)
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return clip(rules), {"source": "rules", "p": None}
    return (clip(candidate), {"source": "model", "p": p}) if p >= FAITHFUL_MIN else (clip(rules), {"source": "rules", "p": p})


async def synthesize(text: str) -> bytes:
    """WAV audio; Hindi voice settings for Hinglish, Indian English otherwise."""
    lang = "hi-IN" if HINGLISH.search(text) else "en-IN"
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.post(f"{API}/text-to-speech", headers={"api-subscription-key": SARVAM_API_KEY}, json={
            "text": text, "language_code": lang, "model": "bulbul:v4-flash", "speaker": "ritu_hi_customer_warm",
            "enable_preprocessing": True})  # v4-flash: 1-3 s vs ~6 s on v3, and pauses at sentence ends
    if r.status_code != 200:
        raise VoiceError(f"text-to-speech failed ({r.status_code})")
    return base64.b64decode(r.json()["audios"][0])
