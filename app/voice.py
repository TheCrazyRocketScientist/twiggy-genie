"""Voice via Sarvam (bonus): speech-to-text that handles code-mixed Hinglish, and Indian-voice text-to-speech.
The key stays server-side. Transcripts are plain text sent through /api/chat, so a spoken "yes" faces the same
confirmation gate as a typed one."""

import base64
import re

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
    (r"₹\s?(\d[\d,]*)", r"\1 rupees"),
    (r"\b(\d+)\s*mins?\b", r"\1 minutes"),
    (r"\b(\d+)\s*km\b", r"\1 kilometres"),
    (r"\b(\d+)\s*[×x]\s+", r"\1 "),
    (r"\bspice (\d)", r"spice level \1"),
    (r"\be\.g\.", "for example"),
    (r"\s*&\s*", " and "),
    (r"\s*[—–]\s*|\s+-\s+|\s*;\s*", ", "),
    (r"\s*\(([^)]*)\)", r", \1,"),
    (r"\s*\n+\s*", ". "),                                        # one item per line -> one sentence each
    (r",\s*([.!?])", r"\1"),
    (r"([.!?:,])(\s*[.,])+", r"\1"),
    (r"\s{2,}", " "),
]


def for_speech(text: str) -> str:
    text = text.strip()
    for pattern, repl in SPOKEN:
        text = re.sub(pattern, repl, text)
    return text.strip(" ,")


async def speak(text: str) -> bytes:
    """WAV audio of the reply; Hindi voice settings for Hinglish replies, Indian English otherwise."""
    text = for_speech(text)[:900]
    lang = "hi-IN" if HINGLISH.search(text) else "en-IN"
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.post(f"{API}/text-to-speech", headers={"api-subscription-key": SARVAM_API_KEY}, json={
            "text": text, "language_code": lang, "model": "bulbul:v4-flash", "speaker": "ritu_hi_customer_warm",
            "enable_preprocessing": True})  # v4-flash: 1-3 s vs ~6 s on v3, and pauses at sentence ends
    if r.status_code != 200:
        raise VoiceError(f"text-to-speech failed ({r.status_code})")
    return base64.b64decode(r.json()["audios"][0])
