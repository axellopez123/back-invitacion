import uuid
from typing import List

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUserDep, SessionDep
from app.schemas.song_suggestion import SongSuggestionCreate, SongSuggestionResponse
from app.services.song_service import song_service

router = APIRouter(prefix="/songs", tags=["Playlist Colaborativa"])


@router.get("", response_model=List[SongSuggestionResponse])
async def list_songs(
    session: SessionDep,
    limit: int = Query(100, ge=1, le=200),
):
    """Lista las canciones sugeridas por los invitados para la fiesta."""
    return await song_service.list_songs(session=session, limit=limit)


@router.post("", response_model=SongSuggestionResponse, status_code=status.HTTP_201_CREATED)
async def suggest_song(
    song_in: SongSuggestionCreate,
    session: SessionDep,
):
    """Permite a cualquier invitado sugerir una canción para la playlist de la boda."""
    return await song_service.create_song(session=session, data=song_in)


@router.delete("/{song_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_song(
    song_id: uuid.UUID,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Elimina una sugerencia de canción (solo administradores)."""
    await song_service.delete_song(session=session, song_id=song_id)
