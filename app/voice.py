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


async def speak(text: str) -> bytes:
    """WAV audio of the reply; Hindi voice settings for Hinglish replies, Indian English otherwise."""
    text = re.sub(r"[*_#`>|]|\[[A-Z]\d+\]", "", text).strip()[:600]
    lang = "hi-IN" if HINGLISH.search(text) else "en-IN"
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.post(f"{API}/text-to-speech", headers={"api-subscription-key": SARVAM_API_KEY}, json={
            "text": text, "language_code": lang, "model": "bulbul:v3", "speaker": "priya"})
    if r.status_code != 200:
        raise VoiceError(f"text-to-speech failed ({r.status_code})")
    return base64.b64decode(r.json()["audios"][0])
