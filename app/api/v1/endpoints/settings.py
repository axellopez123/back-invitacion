import mimetypes
from typing import Optional

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import CurrentUserDep, SessionDep
from app.schemas.wedding_settings import WeddingSettingsResponse, WeddingSettingsUpdate
from app.services.settings_service import settings_service

router = APIRouter(prefix="/settings", tags=["Configuración de la Invitación"])


@router.get("", response_model=WeddingSettingsResponse)
async def get_wedding_settings(session: SessionDep):
    """
    Devuelve la configuración completa y vigente de la invitación de boda
    (novios, fecha, ubicación, itinerario, regalos, vestimenta, aviso adultos, música).
    Endpoint público consumido por la invitación.
    """
    record = await settings_service.get_or_create_settings(session)
    return WeddingSettingsResponse(config=record.config_data, updated_at=record.updated_at)


@router.put("", response_model=WeddingSettingsResponse)
async def replace_wedding_settings(
    payload: WeddingSettingsUpdate,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Actualiza toda la configuración de la invitación (solo administradores)."""
    record = await settings_service.update_settings(session, payload.config, partial=False)
    return WeddingSettingsResponse(config=record.config_data, updated_at=record.updated_at)


@router.patch("", response_model=WeddingSettingsResponse)
async def patch_wedding_settings(
    payload: WeddingSettingsUpdate,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Actualiza parcialmente secciones específicas de la invitación (solo administradores)."""
    record = await settings_service.update_settings(session, payload.config, partial=True)
    return WeddingSettingsResponse(config=record.config_data, updated_at=record.updated_at)


@router.post("/music/upload", response_model=WeddingSettingsResponse)
async def upload_wedding_music(
    session: SessionDep,
    _current_user: CurrentUserDep,
    file: UploadFile = File(..., description="Archivo de audio (MP3, M4A, OGG, WAV, AAC o WEBM)"),
    title: Optional[str] = Form(None, description="Título mostrado en el reproductor de vinilo"),
    artist: Optional[str] = Form(None, description="Artista o descripción de la canción"),
):
    """Sube y activa una canción personalizada para la música de fondo de la invitación."""
    record = await settings_service.upload_music(
        session=session,
        file=file,
        title=title,
        artist=artist,
    )
    return WeddingSettingsResponse(config=record.config_data, updated_at=record.updated_at)


@router.delete("/music", response_model=WeddingSettingsResponse)
async def reset_wedding_music(
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Elimina la canción personalizada subida y restaura la ruta de audio por defecto."""
    record = await settings_service.delete_custom_music(session=session)
    return WeddingSettingsResponse(config=record.config_data, updated_at=record.updated_at)


AUDIO_MIME_MAP = {
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".aac": "audio/aac",
    ".webm": "audio/webm",
}


@router.api_route("/music/file/{filename}", methods=["GET", "HEAD"])
async def stream_wedding_music(filename: str):
    """Sirve el archivo de audio subido con soporte HTTP Range para Safari iOS/macOS y todos los navegadores."""
    file_path = settings_service.resolve_audio_file(filename)
    ext = file_path.suffix.lower()
    guessed, _ = mimetypes.guess_type(str(file_path))
    media_type = AUDIO_MIME_MAP.get(ext) or guessed or "audio/mpeg"
    return FileResponse(
        path=file_path,
        media_type=media_type,
        headers={
            "Accept-Ranges": "bytes",
            "Cache-Control": "public, max-age=3600",
            "Content-Disposition": f'inline; filename="{filename}"',
        },
    )


@router.post("/image/upload")
async def upload_wedding_image(
    _current_user: CurrentUserDep,
    file: UploadFile = File(..., description="Imagen JPG, PNG o WEBP (máx. 10 MB)"),
):
    """Sube una imagen (portada, salón o galería) y devuelve su URL pública."""
    return await settings_service.upload_image(file=file)


@router.api_route("/image/file/{filename}", methods=["GET", "HEAD"])
async def serve_wedding_image(filename: str):
    """Sirve una imagen subida por el administrador."""
    file_path = settings_service.resolve_image_file(filename)
    guessed, _ = mimetypes.guess_type(str(file_path))
    return FileResponse(
        path=file_path,
        media_type=guessed or "image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.post("/reset", response_model=WeddingSettingsResponse)
async def reset_wedding_settings(
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Restaura la configuración de la invitación a sus valores iniciales por defecto."""
    record = await settings_service.reset_settings(session=session)
    return WeddingSettingsResponse(config=record.config_data, updated_at=record.updated_at)
