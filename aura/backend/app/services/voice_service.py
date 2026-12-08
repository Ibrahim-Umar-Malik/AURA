"""Voice module — ElevenLabs speech-to-text (Scribe) and text-to-speech, plus recording storage.

Customer recordings and AURA's spoken replies are saved under VOICE_STORAGE_PATH as
<conversationID>/<messageID>.<ext> and served by /api/voice/audio/{messageID}.
"""
import hashlib
import hmac
import logging
import os
import re

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

API = "https://api.elevenlabs.io/v1"

_EXTENSIONS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
}
MEDIA_TYPES = {ext: mime for mime, ext in _EXTENSIONS.items()}


class VoiceError(Exception):
    """A user-facing voice failure (shown in the chat as-is)."""


def enabled() -> bool:
    return bool(settings.ELEVENLABS_API_KEY)


def extension_for(mime: str) -> str:
    return _EXTENSIONS.get(mime.split(";")[0].strip().lower(), "webm")


def _headers() -> dict:
    return {"xi-api-key": settings.ELEVENLABS_API_KEY}


def _api_error(resp: httpx.Response) -> str:
    try:
        detail = resp.json().get("detail")
        return detail.get("message") if isinstance(detail, dict) else str(detail)
    except Exception:
        return resp.text[:200]


async def transcribe(audio: bytes, mime: str) -> tuple[str, str | None]:
    """Speech → text. Returns (transcript, language_code)."""
    if not enabled():
        raise VoiceError("Voice is not configured on the server.")
    files = {"file": (f"recording.{extension_for(mime)}", audio, mime.split(";")[0])}
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(f"{API}/speech-to-text", headers=_headers(), files=files,
                                 data={"model_id": settings.ELEVENLABS_STT_MODEL})
    if resp.status_code != 200:
        logger.error(f"ElevenLabs STT failed ({resp.status_code}): {_api_error(resp)}")
        raise VoiceError("Sorry, I couldn't process that recording. Please try again.")
    data = resp.json()
    text = re.sub(r"\([^)]*\)", "", data.get("text") or "").strip()  # drop "(background noise)" tags
    return text, data.get("language_code")


def _speakable(text: str) -> str:
    """Strip Markdown so the voice doesn't read out asterisks and hashes."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)        # [label](url) → label
    text = text.replace(" > ", ", then ")                        # menu paths: My Orders > Track Order
    text = re.sub(r"[*_`#>]+", "", text)
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.MULTILINE)  # bullets
    return re.sub(r"\s+\n", "\n", text).strip()[: settings.VOICE_MAX_TTS_CHARS]


async def synthesize(text: str) -> bytes:
    """Text → speech (MP3)."""
    if not enabled():
        raise VoiceError("Voice is not configured on the server.")
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{API}/text-to-speech/{settings.ELEVENLABS_VOICE_ID}",
            params={"output_format": "mp3_44100_128"},
            headers=_headers(),
            json={"text": _speakable(text), "model_id": settings.ELEVENLABS_TTS_MODEL},
        )
    if resp.status_code != 200:
        logger.error(f"ElevenLabs TTS failed ({resp.status_code}): {_api_error(resp)}")
        raise VoiceError("Sorry, I couldn't generate the spoken reply.")
    return resp.content


def save_audio(conversation_id: str, message_id: str, audio: bytes, ext: str) -> str:
    """Store a recording on disk; returns the path saved on the Message row."""
    folder = os.path.join(settings.VOICE_STORAGE_PATH, conversation_id)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{message_id}.{ext}")
    with open(path, "wb") as f:
        f.write(audio)
    return path


async def store_audio(conversation_id: str, message_id: str, audio: bytes, ext: str) -> str:
    """Store a recording where this deployment keeps audio. Returns the value for Message.audioPath:
    a file path (VOICE_STORE=file) or "db:<messageID>" (VOICE_STORE=db, row in voice_clip)."""
    if settings.VOICE_STORE != "db":
        return save_audio(conversation_id, message_id, audio, ext)
    from app.database import AsyncSessionLocal
    from app.models.conversation import VoiceClip
    async with AsyncSessionLocal() as db:
        db.add(VoiceClip(messageID=message_id, mime=MEDIA_TYPES.get(ext, "application/octet-stream"), data=audio))
        await db.commit()
    return f"db:{message_id}"


def _sign(message_id: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"audio:{message_id}".encode(), hashlib.sha256).hexdigest()[:32]


def verify_audio_signature(message_id: str, sig: str | None) -> bool:
    return bool(sig) and hmac.compare_digest(_sign(message_id), sig)


def audio_url(message_id: str) -> str:
    """Unguessable link to a recording: the signature stands in for a login, so the customer who
    sent a voice note and the admins reviewing the chat can play it, and nobody else."""
    return f"/api/voice/audio/{message_id}?sig={_sign(message_id)}"
