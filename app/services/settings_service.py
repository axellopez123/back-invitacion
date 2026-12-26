import os
import re
import uuid
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import BusinessRuleViolationException, EntityNotFoundException
from app.models.wedding_settings import WeddingSettings
from app.schemas.wedding_settings import get_default_wedding_config

ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".m4a", ".ogg", ".wav", ".aac", ".webm"}
ALLOWED_AUDIO_MIME_PREFIXES = ("audio/", "application/octet-stream", "video/mp4")
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024
SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


def _deep_merge(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merges patch into a copy of base (lists are replaced wholesale)."""
    merged = deepcopy(base)
    for key, value in patch.items():
        if (
            key in merged
            and isinstance(merged[key], dict)
            and isinstance(value, dict)
        ):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


class SettingsService:
    """Manages editable wedding invitation settings and custom background song files."""

    def __init__(self) -> None:
        self.media_dir = Path(settings.MEDIA_DIR)

    @property
    def audio_dir(self) -> Path:
        return self.media_dir / "audio"

    @property
    def images_dir(self) -> Path:
        return self.media_dir / "images"

    async def get_or_create_settings(self, session: AsyncSession) -> WeddingSettings:
        stmt = select(WeddingSettings).where(WeddingSettings.singleton_key == "default")
        record = (await session.execute(stmt)).scalar_one_or_none()
        if not record:
            record = WeddingSettings(
                singleton_key="default",
                config_data=get_default_wedding_config(),
            )
            session.add(record)
            await session.flush()
            await session.refresh(record)
        else:
            # Ensure newly added default keys exist without overwriting custom values
            merged = _deep_merge(get_default_wedding_config(), record.config_data or {})
            if merged != record.config_data:
                record.config_data = merged
                await session.flush()
        return record

    async def update_settings(
        self,
        session: AsyncSession,
        config_payload: Dict[str, Any],
        partial: bool = False,
    ) -> WeddingSettings:
        record = await self.get_or_create_settings(session)
        if partial:
            new_config = _deep_merge(record.config_data or get_default_wedding_config(), config_payload)
        else:
            new_config = _deep_merge(get_default_wedding_config(), config_payload)

        # Keep couple.fullNames synced if bride & groom were edited without explicit fullNames
        couple = new_config.get("couple")
        if isinstance(couple, dict):
            bride = str(couple.get("bride", "")).strip()
            groom = str(couple.get("groom", "")).strip()
            if bride and groom and not config_payload.get("couple", {}).get("fullNames"):
                couple["fullNames"] = f"{bride} & {groom}"

        record.config_data = new_config
        await session.flush()
        await session.refresh(record)
        return record

    async def reset_settings(self, session: AsyncSession) -> WeddingSettings:
        record = await self.get_or_create_settings(session)
        self._remove_previous_uploaded_audio(record.config_data)
        record.config_data = get_default_wedding_config()
        await session.flush()
        await session.refresh(record)
        return record

    def _extract_uploaded_filename(self, config_data: Optional[Dict[str, Any]]) -> Optional[str]:
        if not config_data:
            return None
        src = str(config_data.get("music", {}).get("src", ""))
        marker = "/settings/music/file/"
        if marker in src:
            fname = src.split(marker, 1)[1].split("?", 1)[0]
            if SAFE_FILENAME_RE.match(fname):
                return fname
        return None

    def _remove_previous_uploaded_audio(self, config_data: Optional[Dict[str, Any]]) -> None:
        old_filename = self._extract_uploaded_filename(config_data)
        if old_filename:
            old_path = self.audio_dir / old_filename
            if old_path.is_file():
                try:
                    os.remove(old_path)
                except OSError:
                    pass

    async def upload_music(
        self,
        session: AsyncSession,
        file: UploadFile,
        title: Optional[str] = None,
        artist: Optional[str] = None,
    ) -> WeddingSettings:
        original_name = (file.filename or "cancion.mp3").strip()
        ext = Path(original_name).suffix.lower()
        if ext not in ALLOWED_AUDIO_EXTENSIONS:
            raise BusinessRuleViolationException(
                f"Formato de audio no soportado ('{ext or 'sin extensión'}'). "
                f"Usa MP3, M4A, OGG, WAV, AAC o WEBM."
            )

        content_type = (file.content_type or "").lower()
        if content_type and not any(content_type.startswith(p) for p in ALLOWED_AUDIO_MIME_PREFIXES):
            raise BusinessRuleViolationException(
                f"Tipo de archivo no válido para audio: '{content_type}'."
            )

        max_bytes = settings.MAX_AUDIO_UPLOAD_MB * 1024 * 1024
        contents = await file.read()
        if not contents:
            raise BusinessRuleViolationException("El archivo de audio está vacío.")
        if len(contents) > max_bytes:
            raise BusinessRuleViolationException(
                f"El archivo excede el límite máximo de {settings.MAX_AUDIO_UPLOAD_MB} MB."
            )

        self.audio_dir.mkdir(parents=True, exist_ok=True)
        unique_name = f"wedding-song-{uuid.uuid4().hex[:12]}{ext}"
        dest_path = self.audio_dir / unique_name
        dest_path.write_bytes(contents)

        record = await self.get_or_create_settings(session)
        self._remove_previous_uploaded_audio(record.config_data)

        updated_config = deepcopy(record.config_data or get_default_wedding_config())
        music_cfg = updated_config.setdefault("music", {})
        music_cfg["src"] = f"{settings.API_V1_STR}/settings/music/file/{unique_name}"
        music_cfg["isCustomUploaded"] = True
        if title is not None and title.strip():
            music_cfg["title"] = title.strip()
        if artist is not None and artist.strip():
            music_cfg["artist"] = artist.strip()

        record.config_data = updated_config
        await session.flush()
        await session.refresh(record)
        return record

    async def delete_custom_music(self, session: AsyncSession) -> WeddingSettings:
        record = await self.get_or_create_settings(session)
        self._remove_previous_uploaded_audio(record.config_data)

        updated_config = deepcopy(record.config_data or get_default_wedding_config())
        music_cfg = updated_config.setdefault("music", {})
        music_cfg["src"] = "/audio/a-sky-full-of-stars.mp3"
        music_cfg["isCustomUploaded"] = False

        record.config_data = updated_config
        await session.flush()
        await session.refresh(record)
        return record

    def resolve_audio_file(self, filename: str) -> Path:
        if not SAFE_FILENAME_RE.match(filename):
            raise EntityNotFoundException("Archivo de audio", filename)
        file_path = (self.audio_dir / filename).resolve()
        if not str(file_path).startswith(str(self.audio_dir.resolve())) or not file_path.is_file():
            raise EntityNotFoundException("Archivo de audio", filename)
        return file_path

    async def upload_image(self, file: UploadFile) -> Dict[str, str]:
        original_name = (file.filename or "foto.jpg").strip()
        ext = Path(original_name).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise BusinessRuleViolationException(
                f"Formato de imagen no soportado ('{ext or 'sin extensión'}'). Usa JPG, PNG o WEBP."
            )

        contents = await file.read()
        if not contents:
            raise BusinessRuleViolationException("El archivo de imagen está vacío.")
        if len(contents) > MAX_IMAGE_UPLOAD_BYTES:
            raise BusinessRuleViolationException("La imagen excede el límite máximo de 10 MB.")

        self.images_dir.mkdir(parents=True, exist_ok=True)
        unique_name = f"wedding-img-{uuid.uuid4().hex[:12]}{ext}"
        dest_path = self.images_dir / unique_name
        dest_path.write_bytes(contents)

        return {
            "filename": unique_name,
            "url": f"{settings.API_V1_STR}/settings/image/file/{unique_name}",
        }

    def resolve_image_file(self, filename: str) -> Path:
        if not SAFE_FILENAME_RE.match(filename):
            raise EntityNotFoundException("Imagen", filename)
        file_path = (self.images_dir / filename).resolve()
        if not str(file_path).startswith(str(self.images_dir.resolve())) or not file_path.is_file():
            raise EntityNotFoundException("Imagen", filename)
        return file_path

    async def is_manual_rsvp_open(self, session: AsyncSession) -> bool:
        stmt = select(WeddingSettings).where(WeddingSettings.singleton_key == "default")
        record = (await session.execute(stmt)).scalar_one_or_none()
        if record and isinstance(record.config_data, dict):
            val = record.config_data.get("rsvp", {}).get("allowOnlineRsvp")
            if isinstance(val, bool):
                return val
        return True

    async def get_effective_rsvp_deadline(self, session: AsyncSession) -> Optional[datetime]:
        stmt = select(WeddingSettings).where(WeddingSettings.singleton_key == "default")
        record = (await session.execute(stmt)).scalar_one_or_none()
        if record and isinstance(record.config_data, dict):
            deadline_iso = record.config_data.get("rsvp", {}).get("deadlineIso")
            if isinstance(deadline_iso, str) and deadline_iso.strip():
                try:
                    return datetime.fromisoformat(deadline_iso.strip())
                except ValueError:
                    pass
        return settings.RSVP_DEADLINE


settings_service = SettingsService()
