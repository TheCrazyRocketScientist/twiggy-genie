"""Voice endpoints with Sarvam mocked out (no credits spent)."""

from app import api_voice, voice
from tests.helpers import auth


def test_voice_endpoints(client, eval_user, monkeypatch):
    tok = eval_user()
    assert client.post("/api/voice/transcribe", files={"file": ("a.webm", b"x", "audio/webm")}).status_code == 401

    monkeypatch.setattr(voice, "SARVAM_API_KEY", "")
    assert client.get("/api/voice/config").json() == {"server_voice": False}
    assert client.post("/api/voice/speak", headers=auth(tok), json={"text": "hi"}).status_code == 503

    monkeypatch.setattr(voice, "SARVAM_API_KEY", "test")
    seen = {}

    async def fake_transcribe(audio, content_type):
        seen["type"] = content_type
        return "haan bhai, order kar do"

    async def fake_speak(text):
        return b"RIFFfake"

    monkeypatch.setattr(voice, "transcribe", fake_transcribe)
    monkeypatch.setattr(voice, "speak", fake_speak)
    r = client.post("/api/voice/transcribe", headers=auth(tok),
                    files={"file": ("a.webm", b"audio", "audio/webm;codecs=opus")})
    assert r.json() == {"transcript": "haan bhai, order kar do"} and seen["type"] == "audio/webm"
    r = client.post("/api/voice/speak", headers=auth(tok), json={"text": "Your order is ready"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content == b"RIFFfake"
    big = b"x" * (voice.MAX_AUDIO_BYTES + 1)
    assert client.post("/api/voice/transcribe", headers=auth(tok), files={"file": ("a.webm", big, "audio/webm")}).status_code == 413

    monkeypatch.setattr(api_voice, "CALLS_PER_MINUTE", 0)
    assert client.post("/api/voice/speak", headers=auth(tok), json={"text": "hi"}).status_code == 429


def test_tts_language_follows_hinglish():
    assert voice.HINGLISH.search("Confirm karna hai? yes bolo")
    assert not voice.HINGLISH.search("Your Masala Dosa is ₹272, arriving in 27 minutes.")


def test_replies_are_rewritten_for_the_ear():
    said = voice.for_speech("Veg Manchurian (Large) — Royal Co 19, ₹286 (spice 4; contains gluten, soy)\n"
                            "Total: ₹286 (free delivery), ETA ~26 min\n\nReply \"yes\" to place it. [D2101]")
    assert said == ("Veg Manchurian, Large, Royal Co 19, 286 rupees, spice level 4, contains gluten, soy. "
                    "Total: 286 rupees, free delivery, arriving in about 26 minutes. Reply yes to place it.")
    assert voice.for_speech("1 × Dosa, ~2 km away & ready") == "1 Dosa, about 2 kilometres away and ready"
