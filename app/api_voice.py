"""Voice endpoints (bonus). Both spend Sarvam credits, so they are rate-limited per user."""

import time
import uuid
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import voice
from app.auth import current_user
from app.models import User

router = APIRouter(prefix="/api/voice")
CALLS_PER_MINUTE = 20
_calls: dict[uuid.UUID, deque] = defaultdict(deque)


def _limit(user_id: uuid.UUID) -> None:
    if not voice.enabled():
        raise HTTPException(503, "Server voice is not configured; the browser's speech features are used instead.")
    now, calls = time.monotonic(), _calls[user_id]
    while calls and now - calls[0] > 60:
        calls.popleft()
    if len(calls) >= CALLS_PER_MINUTE:
        raise HTTPException(429, "Too many voice requests; please wait a moment.")
    calls.append(now)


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
