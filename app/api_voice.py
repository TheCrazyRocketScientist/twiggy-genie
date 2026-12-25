"""Voice endpoints (bonus). Both spend Sarvam credits, so they are rate-limited per user."""

import uuid
from collections import deque
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import voice
from app.auth import current_user, per_minute_limit
from app.config import VOICE_DAILY_CALLS
from app.models import User

router = APIRouter(prefix="/api/voice")
CALLS_PER_MINUTE = 20
_calls: dict[uuid.UUID, deque] = {}
_today = {"day": date.today(), "calls": 0}  # voice calls so far today, all users


def _limit(user_id: uuid.UUID) -> None:
    if not voice.enabled():
        raise HTTPException(503, "Server voice is not configured; the browser's speech features are used instead.")
    if _today["day"] != date.today():
        _today.update(day=date.today(), calls=0)
    if _today["calls"] >= VOICE_DAILY_CALLS:
        raise HTTPException(429, "Server voice has reached today's limit; the browser's speech is used instead.")
    per_minute_limit(_calls, user_id, CALLS_PER_MINUTE, "Too many voice requests; please wait a moment.")
    _today["calls"] += 1


@router.get("/config")
def config():
    return {"server_voice": voice.enabled()}


@router.post("/transcribe")
async def transcribe(file: UploadFile, user: User = Depends(current_user)):
    _limit(user.id)
    audio = await file.read(voice.MAX_AUDIO_BYTES + 1)
    if not audio or len(audio) > voice.MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio must be under 30 seconds.")
    try:
        return {"transcript": await voice.transcribe(audio, (file.content_type or "audio/webm").split(";")[0])}
    except voice.VoiceError as e:
        raise HTTPException(502, str(e))


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=2500)


@router.post("/speak")
async def speak(body: SpeakIn, user: User = Depends(current_user)):
    _limit(user.id)
    try:
        script, how = await voice.speech_script(body.text)
        audio = await voice.synthesize(script)
    except voice.VoiceError as e:
        raise HTTPException(502, str(e))
    p = "" if how["p"] is None else f"{how['p']:.3f}"
    return Response(audio, media_type="audio/wav", headers={"X-Speech-Source": how["source"], "X-Faithful-P": p})
