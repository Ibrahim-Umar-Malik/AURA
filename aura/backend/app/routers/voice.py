import os
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.conversation import Message, VoiceClip
from app.services import voice_service

router = APIRouter(prefix="/api/voice", tags=["Voice"])


@router.get("/status")
async def voice_status():
    """Lets the chat UI hide the mic when the server has no ElevenLabs key."""
    return {"enabled": voice_service.enabled()}


@router.get("/audio/{message_id}")
async def get_audio(message_id: str, sig: str | None = Query(None), db: AsyncSession = Depends(get_db)):
    """Stream a stored recording (customer voice message or AURA's spoken reply). Links are signed."""
    if not voice_service.verify_audio_signature(message_id, sig):
        raise HTTPException(status_code=404, detail="No recording for this message")
    msg = (await db.execute(select(Message).where(Message.messageID == message_id))).scalar_one_or_none()
    if not msg or not msg.audioPath:
        raise HTTPException(status_code=404, detail="No recording for this message")
    if msg.audioPath.startswith("db:"):
        clip = (await db.execute(select(VoiceClip).where(VoiceClip.messageID == message_id))).scalar_one_or_none()
        if not clip:
            raise HTTPException(status_code=404, detail="Recording missing")
        return Response(clip.data, media_type=clip.mime)
    # Only serve files inside the voice storage folder.
    root = os.path.realpath(settings.VOICE_STORAGE_PATH)
    path = os.path.realpath(msg.audioPath)
    if not path.startswith(root + os.sep) or not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Recording file missing")
    ext = os.path.splitext(path)[1].lstrip(".")
    return FileResponse(path, media_type=voice_service.MEDIA_TYPES.get(ext, "application/octet-stream"))
