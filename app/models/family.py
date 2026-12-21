import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import FamilySide, RsvpStatus

if TYPE_CHECKING:
    from app.models.song_suggestion import SongSuggestion


class Family(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Represents an invited family/household with assigned entry tickets and RSVP status."""

    __tablename__ = "families"
    __table_args__ = (
        CheckConstraint("assigned_tickets >= 1", name="ck_families_assigned_tickets_min"),
        CheckConstraint("confirmed_tickets >= 0", name="ck_families_confirmed_tickets_min"),
        CheckConstraint(
            "confirmed_tickets <= assigned_tickets",
            name="ck_families_confirmed_lte_assigned",
        ),
    )

    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    family_name: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    side: Mapped[FamilySide] = mapped_column(
        Enum(
            FamilySide,
            name="family_side_enum",
            native_enum=False,
            values_callable=lambda obj: [e.value for e in obj],
        ),
        default=FamilySide.BOTH,
        nullable=False,
    )
    table_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Ticket / headcount tracking
    assigned_tickets: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    confirmed_tickets: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rsvp_status: Mapped[RsvpStatus] = mapped_column(
        Enum(
            RsvpStatus,
            name="rsvp_status_enum",
            native_enum=False,
            values_callable=lambda obj: [e.value for e in obj],
        ),
        default=RsvpStatus.PENDING,
        index=True,
        nullable=False,
    )

    # Personalization & communication
    personal_message: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    rsvp_note: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    invitation_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    invitation_opened_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rsvp_responded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    internal_notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Relationships
    members: Mapped[List["FamilyMember"]] = relationship(
        "FamilyMember",
        back_populates="family",
        cascade="all, delete-orphan",
        order_by="FamilyMember.display_order.asc(), FamilyMember.created_at.asc()",
    )
    song_suggestions: Mapped[List["SongSuggestion"]] = relationship(
        "SongSuggestion",
        back_populates="family",
    )

    def __repr__(self) -> str:
        return (
            f"<Family slug={self.slug} name={self.family_name} "
            f"tickets={self.confirmed_tickets}/{self.assigned_tickets} status={self.rsvp_status.value}>"
        )


class FamilyMember(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Represents an individual guest belonging to an invited family."""

    __tablename__ = "family_members"

    family_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("families.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_child: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_attending: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, default=None)
    dietary_restrictions: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    family: Mapped["Family"] = relationship("Family", back_populates="members")

    def __repr__(self) -> str:
        return f"<FamilyMember id={self.id} name={self.full_name} attending={self.is_attending}>"
