"""Voice endpoints with Sarvam mocked out (no credits spent)."""

import asyncio

import httpx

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

    async def fake_script(text):
        return "spoken " + text, {"source": "model", "p": 0.95}

    async def fake_synth(text):
        assert text == "spoken Your order is ready"
        return b"RIFFfake"

    monkeypatch.setattr(voice, "transcribe", fake_transcribe)
    monkeypatch.setattr(voice, "speech_script", fake_script)
    monkeypatch.setattr(voice, "synthesize", fake_synth)
    r = client.post("/api/voice/transcribe", headers=auth(tok),
                    files={"file": ("a.webm", b"audio", "audio/webm;codecs=opus")})
    assert r.json() == {"transcript": "haan bhai, order kar do"} and seen["type"] == "audio/webm"
    r = client.post("/api/voice/speak", headers=auth(tok), json={"text": "Your order is ready"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content == b"RIFFfake"
    assert r.headers["x-speech-source"] == "model" and r.headers["x-faithful-p"] == "0.950"
    big = b"x" * (voice.MAX_AUDIO_BYTES + 1)
    assert client.post("/api/voice/transcribe", headers=auth(tok), files={"file": ("a.webm", big, "audio/webm")}).status_code == 413

    monkeypatch.setattr(api_voice, "CALLS_PER_MINUTE", 0)
    assert client.post("/api/voice/speak", headers=auth(tok), json={"text": "hi"}).status_code == 429
    monkeypatch.setattr(api_voice, "CALLS_PER_MINUTE", 20)
    monkeypatch.setitem(api_voice._today, "calls", api_voice.VOICE_DAILY_CALLS)  # global cap, any user
    r = client.post("/api/voice/speak", headers=auth(eval_user()), json={"text": "hi"})
    assert r.status_code == 429 and "today" in r.json()["detail"]


def test_tts_language_follows_hinglish():
    assert voice.HINGLISH.search("Confirm karna hai? yes bolo")
    assert not voice.HINGLISH.search("Your Masala Dosa is ₹272, arriving in 27 minutes.")


def test_replies_are_rewritten_for_the_ear():
    said = voice.for_speech("Veg Manchurian (Large) — Royal Co 19, ₹286 (spice 4; contains gluten, soy)\n"
                            "Total: ₹286 (free delivery), ETA ~26 min\n\nReply \"yes\" to place it. [D2101]")
    assert said == ("Veg Manchurian, Large, Royal Co 19, 286 rupees, spice level 4, contains gluten, soy. "
                    "Total: 286 rupees, free delivery, arriving in about 26 minutes. Reply yes to place it.")
    assert voice.for_speech("1 × Dosa, ~2 km away & ready") == "1 Dosa, about 2 kilometres away and ready"


def test_model_rewrite_is_used_only_when_judged_faithful(monkeypatch):
    reply = "Masala Dosa — Sweet Corner 85 — ₹272 — ~27 min"
    rules = voice.for_speech(reply)

    def run(rewrite, p):
        async def fake_rewrite(http, text):
            if isinstance(rewrite, Exception):
                raise rewrite
            return rewrite

        async def fake_p(http, screen, spoken):
            assert "Sweet Corner 85" in screen
            return p
        monkeypatch.setattr(voice, "_llm_rewrite", fake_rewrite)
        monkeypatch.setattr(voice, "_faithful_p", fake_p)
        return asyncio.run(voice.speech_script(reply))

    good = "Masala Dosa from Sweet Corner 85, 272 rupees, about 27 minutes."
    assert run(good, 0.92) == (good, {"source": "model", "p": 0.92})
    # Numbers intact but a name changed: only Prism can catch this. A low score means the rules version is spoken.
    assert run("Masala Dosa from Sweet Korner 85, 272 rupees, about 27 minutes.", 0.088) == \
        (rules, {"source": "rules", "p": 0.088})
    assert run(httpx.ConnectTimeout("slow"), 1.0) == (rules, {"source": "rules", "p": None})
    # A dish dropped from a preview scored 0.94 with Prism in testing; the number check rejects it in code.
    two = "Idli Sambar — ₹184\nMasala Dosa — Sweet Corner 85 — ₹272"
    monkeypatch.setattr(voice, "_llm_rewrite", lambda http, text: asyncio.sleep(0, "Masala Dosa, Sweet Corner 85, 272 rupees."))
    assert asyncio.run(voice.speech_script(two)) == (voice.for_speech(two), {"source": "rules", "p": None, "reason": "numbers changed"})


def test_empty_model_rewrite_falls_back_to_rules(monkeypatch):
    class Reply:  # sarvam-105b can return content: null
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": None}}]}

    async def post(self, *a, **kw): return Reply()
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert asyncio.run(voice.speech_script("₹272, ~27 min")) == ("272 rupees, about 27 minutes", {"source": "rules", "p": None})


def test_long_replies_are_cut_at_a_sentence_and_say_so():
    long = " ".join(f"Dish {i} costs {100 + i} rupees." for i in range(60))
    said = voice.clip(long)
    assert len(said) <= voice.SPEAK_MAX and said.endswith("rupees. The rest is on your screen.")
    assert voice.clip("Short.") == "Short."


def test_rewrite_fixes_found_by_the_faithfulness_check():
    # Each of these was flagged by Prism in evals/speech_check.py as not matching the screen text.
    assert voice.for_speech("Grill Darbar 108, ₹228, ~39 min") == "Grill Darbar 108, 228 rupees, about 39 minutes"
    assert voice.for_speech("Chaat Darbar 92 ⭐4.6, ~36–48 min") == "Chaat Darbar 92 rated 4.6, about 36 to 48 minutes"
    assert voice.for_speech("Order placed! 🎉 Kadai Paneer ×1 · ₹228 → Home") == \
        "Order placed! Kadai Paneer quantity 1, 228 rupees to Home"


def test_list_items_become_separate_sentences():
    said = voice.for_speech("Here are 2 picks:\n- Paneer Tikka — Masala House 60, ₹231, ~46 min\n"
                            "- Veg Biryani — Desi House 12, ₹199, ~38 min\nWhich one?")
    assert said == ("Here are 2 picks. Paneer Tikka, Masala House 60, 231 rupees, about 46 minutes. "
                    "Veg Biryani, Desi House 12, 199 rupees, about 38 minutes. Which one?")


def test_order_ids_are_not_read_aloud():
    from app.voice import for_speech, without_order_ids
    said = for_speech(without_order_ids("Order placed: ORD-6606C7695E. Masala Dosa from Sweet Corner 85, ₹272."))
    assert "ORD" not in said and "6606" not in said and said.startswith("Order placed.") and "272 rupees" in said
    assert for_speech(without_order_ids("ORD-AB12CD34EF is out for delivery.")) == "your order is out for delivery."
