"""Voice module: services/voice_service.py (ElevenLabs STT/TTS calls mocked; live ones in test_18)."""
import asyncio
import os
import httpx
import pytest
from tc import case
from app.config import settings
from app.services import voice_service as vs

M = "Voice service"


def mock_http(monkeypatch, handler):
    """Route every httpx.AsyncClient request to `handler` instead of the network."""
    real = httpx.AsyncClient

    def factory(*a, **k):
        k["transport"] = httpx.MockTransport(handler)
        return real(*a, **k)
    monkeypatch.setattr(vs.httpx, "AsyncClient", factory)


@case("TC-VOI-01", M, "Voice is enabled only when an ElevenLabs key is configured",
      expected="key set -> True; empty -> False")
def test_enabled(actual, monkeypatch):
    on = vs.enabled()
    monkeypatch.setattr(settings, "ELEVENLABS_API_KEY", "")
    off = vs.enabled()
    actual(f"with key={on}, without key={off}")
    assert on and not off


@case("TC-VOI-02", M, "Maps browser MIME types to file extensions", expected="webm, m4a, ogg, mp3; unknown -> webm")
@pytest.mark.parametrize("mime,ext", [("audio/webm;codecs=opus", "webm"), ("audio/mp4", "m4a"),
                                      ("audio/ogg", "ogg"), ("audio/mpeg", "mp3"), ("audio/unknown", "webm")])
def test_extension(mime, ext, actual):
    got = vs.extension_for(mime)
    actual(got)
    assert got == ext


@case("TC-VOI-03", M, "Strips Markdown before speaking and reads menu paths naturally",
      input='"**Go to** My Orders > Track Order\\n- step one [link](http://x)"',
      expected='no * or bullets; ">" read as ", then"; link label kept')
def test_speakable(actual):
    out = vs._speakable("**Go to** My Orders > Track Order\n- step one [link](http://x)")
    actual(repr(out))
    assert "*" not in out and "- " not in out and "My Orders, then Track Order" in out and "link" in out
    assert "http" not in out


@case("TC-VOI-04", M, "Long replies are capped before text-to-speech", input="5,000 characters",
      expected=f"<= {settings.VOICE_MAX_TTS_CHARS} characters")
def test_tts_cap(actual):
    out = vs._speakable("a" * 5000)
    actual(len(out))
    assert len(out) <= settings.VOICE_MAX_TTS_CHARS


@case("TC-VOI-05", M, "Transcribes speech via ElevenLabs Scribe and drops noise tags",
      input='API returns "(background noise) Where is my order?"', expected='"Where is my order?", language "en"')
def test_transcribe(actual, monkeypatch):
    seen = {}

    def handler(req):
        seen["url"], seen["key"] = str(req.url), req.headers.get("xi-api-key")
        return httpx.Response(200, json={"text": "(background noise) Where is my order?", "language_code": "en"})
    mock_http(monkeypatch, handler)
    text, lang = asyncio.run(vs.transcribe(b"fake-audio", "audio/webm"))
    actual(f"{text!r}, lang={lang}, url={seen['url']}")
    assert text == "Where is my order?" and lang == "en"
    assert seen["url"].endswith("/speech-to-text") and seen["key"] == settings.ELEVENLABS_API_KEY


@case("TC-VOI-06", M, "STT failure becomes a friendly VoiceError", input="API returns 401",
      expected='VoiceError "couldn\'t process that recording"')
def test_transcribe_error(actual, monkeypatch):
    mock_http(monkeypatch, lambda req: httpx.Response(401, json={"detail": {"message": "bad key"}}))
    with pytest.raises(vs.VoiceError) as e:
        asyncio.run(vs.transcribe(b"x", "audio/webm"))
    actual(str(e.value))
    assert "couldn't process" in str(e.value)


@case("TC-VOI-07", M, "Synthesises speech (MP3) with the configured voice and model",
      input='"Your refund takes **5-7 days**."', expected="MP3 bytes; request uses voice ID, eleven_flash_v2_5, Markdown stripped")
def test_synthesize(actual, monkeypatch):
    seen = {}

    def handler(req):
        import json
        seen["url"], seen["body"] = str(req.url), json.loads(req.content)
        return httpx.Response(200, content=b"ID3-mp3-bytes")
    mock_http(monkeypatch, handler)
    audio = asyncio.run(vs.synthesize("Your refund takes **5-7 days**."))
    actual(f"bytes={audio!r}, body={seen['body']}")
    assert audio == b"ID3-mp3-bytes" and settings.ELEVENLABS_VOICE_ID in seen["url"]
    assert seen["body"] == {"text": "Your refund takes 5-7 days.", "model_id": settings.ELEVENLABS_TTS_MODEL}


@case("TC-VOI-08", M, "TTS failure becomes a friendly VoiceError", input="API returns 500",
      expected="VoiceError \"couldn't generate the spoken reply\"")
def test_synthesize_error(actual, monkeypatch):
    mock_http(monkeypatch, lambda req: httpx.Response(500, text="boom"))
    with pytest.raises(vs.VoiceError) as e:
        asyncio.run(vs.synthesize("hello"))
    actual(str(e.value))
    assert "spoken reply" in str(e.value)


@case("TC-VOI-09", M, "Voice calls are refused when voice is not configured", input="no API key",
      expected="VoiceError 'not configured'")
def test_not_configured(actual, monkeypatch):
    monkeypatch.setattr(settings, "ELEVENLABS_API_KEY", "")
    with pytest.raises(vs.VoiceError) as e:
        asyncio.run(vs.synthesize("hello"))
    actual(str(e.value))
    assert "not configured" in str(e.value)


@case("TC-VOI-10", M, "Recordings are saved as <conversation>/<message>.<ext> and served by a signed URL",
      expected="file written with the bytes; URL /api/voice/audio/<messageID>?sig=<signature>; signature verifies")
def test_save_audio(actual):
    path = vs.save_audio("conv-1", "msg-1", b"abc", "webm")
    url = vs.audio_url("msg-1")
    sig = url.split("sig=", 1)[1]
    actual(f"path={os.path.relpath(path, settings.VOICE_STORAGE_PATH)}, url={url}")
    assert open(path, "rb").read() == b"abc" and path.endswith(os.path.join("conv-1", "msg-1.webm"))
    assert url.startswith("/api/voice/audio/msg-1?sig=") and vs.verify_audio_signature("msg-1", sig)
    assert not vs.verify_audio_signature("msg-2", sig) and not vs.verify_audio_signature("msg-1", None)
