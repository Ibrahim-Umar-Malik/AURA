import json
import os
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import String, Text, select
from sqlalchemy.orm import Mapped, mapped_column
from app.auth.deps import require_admin, require_admin_role
from app.config import settings as app_settings
from app.database import AsyncSessionLocal, Base

# Legacy location (local installs); new values are kept in the database so they survive restarts on
# hosts that wipe the disk (Hugging Face Spaces).
SETTINGS_FILE = "./aura_settings.json"

router = APIRouter(prefix="/api/settings", tags=["Settings"], dependencies=[Depends(require_admin)])


class AppSetting(Base):
    __tablename__ = "app_setting"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class SettingsPayload(BaseModel):
    """Admin-tunable pipeline settings."""
    confidence_threshold: float = 0.30   # below this intent confidence, AURA asks a clarifying question
    memory_window: int = 10              # conversation turns kept for context


_DEFAULTS = SettingsPayload().model_dump()


def _from_file() -> dict:
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE) as f:
                return {k: v for k, v in json.load(f).items() if k in _DEFAULTS}
        except Exception:
            pass
    return {}


async def _load() -> dict:
    data = _DEFAULTS | _from_file()
    async with AsyncSessionLocal() as db:
        row = (await db.execute(select(AppSetting).where(AppSetting.key == "pipeline"))).scalar_one_or_none()
    if row:
        data |= {k: v for k, v in json.loads(row.value).items() if k in _DEFAULTS}
    return data


def _apply(data: dict) -> None:
    app_settings.CONFIDENCE_THRESHOLD = data["confidence_threshold"]
    app_settings.MEMORY_WINDOW = data["memory_window"]


async def apply_saved_settings() -> None:
    """Called at startup to restore persisted settings into the live config."""
    _apply(await _load())


@router.get("/")
async def get_settings():
    return await _load()


@router.put("/", dependencies=[Depends(require_admin_role)])
async def update_settings(payload: SettingsPayload):
    data = payload.model_dump()
    async with AsyncSessionLocal() as db:
        row = (await db.execute(select(AppSetting).where(AppSetting.key == "pipeline"))).scalar_one_or_none()
        if row:
            row.value = json.dumps(data)
        else:
            db.add(AppSetting(key="pipeline", value=json.dumps(data)))
        await db.commit()
    _apply(data)
    return data
