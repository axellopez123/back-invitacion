import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import EntityNotFoundException
from app.models.family import Family
from app.models.song_suggestion import SongSuggestion
from app.schemas.song_suggestion import SongSuggestionCreate


class SongService:
    """Manages collaborative playlist song suggestions from wedding guests."""

    async def list_songs(self, session: AsyncSession, limit: int = 100) -> List[SongSuggestion]:
        stmt = select(SongSuggestion).order_by(SongSuggestion.created_at.desc()).limit(limit)
        return list((await session.execute(stmt)).scalars().all())

    async def create_song(
        self,
        session: AsyncSession,
        data: SongSuggestionCreate,
    ) -> SongSuggestion:
        family_id = None
        suggested_by = data.suggested_by.strip() or "Invitado especial"

        if data.family_slug:
            stmt = select(Family).where(Family.slug == data.family_slug.strip().lower())
            family = (await session.execute(stmt)).scalar_one_or_none()
            if family:
                family_id = family.id
                if not data.suggested_by.strip():
                    suggested_by = family.family_name

        song = SongSuggestion(
            family_id=family_id,
            title=data.title.strip(),
            artist=data.artist.strip(),
            suggested_by=suggested_by,
            artwork_url=data.artwork_url.strip() if data.artwork_url else None,
        )
        session.add(song)
        await session.flush()
        await session.refresh(song)
        return song

    async def delete_song(self, session: AsyncSession, song_id: uuid.UUID) -> None:
        stmt = select(SongSuggestion).where(SongSuggestion.id == song_id)
        song = (await session.execute(stmt)).scalar_one_or_none()
        if not song:
            raise EntityNotFoundException("Canción", song_id)
        await session.delete(song)
        await session.flush()


song_service = SongService()
