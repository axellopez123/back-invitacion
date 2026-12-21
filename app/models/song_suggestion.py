import uuid
from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.family import Family


class SongSuggestion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Collaborative wedding playlist song suggested by an invited guest or family."""

    __tablename__ = "song_suggestions"

    family_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("families.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    artist: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    suggested_by: Mapped[str] = mapped_column(String(120), default="Invitado especial", nullable=False)
    artwork_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    family: Mapped[Optional["Family"]] = relationship("Family", back_populates="song_suggestions")

    def __repr__(self) -> str:
        return f"<SongSuggestion title={self.title} artist={self.artist}>"
