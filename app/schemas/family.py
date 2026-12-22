import uuid
from datetime import datetime
from typing import Any, List, Optional, Union
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from app.core.config import settings
from app.db.base import utc_now
from app.models.enums import FamilySide, RsvpStatus


# ---------------------------------------------------------------------------
# Family Member Schemas
# ---------------------------------------------------------------------------


class FamilyMemberBase(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    is_child: bool = False
    dietary_restrictions: Optional[str] = Field(None, max_length=200)
    display_order: Optional[int] = Field(None, ge=0)


class FamilyMemberCreate(FamilyMemberBase):
    is_attending: Optional[bool] = None


class FamilyMemberUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=1, max_length=120)
    is_child: Optional[bool] = None
    is_attending: Optional[bool] = None
    dietary_restrictions: Optional[str] = Field(None, max_length=200)
    display_order: Optional[int] = Field(None, ge=0)


class FamilyMemberResponse(BaseModel):
    id: uuid.UUID
    family_id: uuid.UUID
    full_name: str
    is_child: bool
    is_attending: Optional[bool]
    dietary_restrictions: Optional[str]
    display_order: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PublicFamilyMemberResponse(BaseModel):
    id: uuid.UUID
    full_name: str
    is_child: bool
    is_attending: Optional[bool]
    dietary_restrictions: Optional[str]

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Family Admin Schemas
# ---------------------------------------------------------------------------


def _normalize_members_input(
    value: Optional[List[Union[str, dict, FamilyMemberCreate]]],
) -> Optional[List[FamilyMemberCreate]]:
    if value is None:
        return None
    normalized: List[FamilyMemberCreate] = []
    for idx, item in enumerate(value):
        if isinstance(item, str):
            name = item.strip()
            if name:
                normalized.append(FamilyMemberCreate(full_name=name, display_order=idx))
        elif isinstance(item, FamilyMemberCreate):
            if item.display_order is None:
                item.display_order = idx
            normalized.append(item)
        elif isinstance(item, dict):
            data = dict(item)
            if data.get("display_order") is None:
                data["display_order"] = idx
            normalized.append(FamilyMemberCreate(**data))
        else:
            raise ValueError("Cada integrante debe ser un texto (nombre) o un objeto válido.")
    return normalized


class FamilyCreate(BaseModel):
    family_name: str = Field(..., min_length=2, max_length=150)
    slug: Optional[str] = Field(None, min_length=2, max_length=120)
    assigned_tickets: int = Field(..., ge=1, le=50)
    side: FamilySide = FamilySide.BOTH
    table_number: Optional[str] = Field(None, max_length=50)
    personal_message: Optional[str] = Field(None, max_length=500)
    contact_phone: Optional[str] = Field(None, max_length=30)
    invitation_sent: bool = False
    internal_notes: Optional[str] = Field(None, max_length=500)
    members: List[FamilyMemberCreate] = Field(default_factory=list)

    @field_validator("members", mode="before")
    @classmethod
    def coerce_members(cls, v: Any) -> Any:
        if v is None:
            return []
        return _normalize_members_input(v)


class FamilyBulkCreateRequest(BaseModel):
    families: List[FamilyCreate] = Field(..., min_length=1, max_length=250)


class FamilyUpdate(BaseModel):
    family_name: Optional[str] = Field(None, min_length=2, max_length=150)
    slug: Optional[str] = Field(None, min_length=2, max_length=120)
    assigned_tickets: Optional[int] = Field(None, ge=1, le=50)
    side: Optional[FamilySide] = None
    table_number: Optional[str] = Field(None, max_length=50)
    personal_message: Optional[str] = Field(None, max_length=500)
    contact_phone: Optional[str] = Field(None, max_length=30)
    invitation_sent: Optional[bool] = None
    internal_notes: Optional[str] = Field(None, max_length=500)
    members: Optional[List[FamilyMemberCreate]] = None

    @field_validator("members", mode="before")
    @classmethod
    def coerce_members(cls, v: Any) -> Any:
        return _normalize_members_input(v)


class FamilyResponse(BaseModel):
    id: uuid.UUID
    slug: str
    family_name: str
    side: FamilySide
    table_number: Optional[str]
    assigned_tickets: int
    confirmed_tickets: int
    rsvp_status: RsvpStatus
    personal_message: Optional[str]
    rsvp_note: Optional[str]
    contact_phone: Optional[str]
    invitation_sent: bool
    invitation_opened_at: Optional[datetime]
    rsvp_responded_at: Optional[datetime]
    internal_notes: Optional[str]
    members: List[FamilyMemberResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def invitation_path(self) -> str:
        return f"/invitado/{self.slug}"

    @computed_field
    @property
    def invitation_url(self) -> str:
        base = settings.FRONTEND_BASE_URL.rstrip("/")
        return f"{base}/invitacion?familia={self.slug}"

    @computed_field
    @property
    def member_names(self) -> List[str]:
        return [m.full_name for m in self.members]


# ---------------------------------------------------------------------------
# Public Invitation & RSVP Schemas
# ---------------------------------------------------------------------------


class PublicFamilySummary(BaseModel):
    """Lightweight directory entry for the public family selector & shareable links."""

    slug: str
    family_name: str
    assigned_tickets: int
    confirmed_tickets: int
    rsvp_status: RsvpStatus
    members: List[PublicFamilyMemberResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def member_names(self) -> List[str]:
        return [m.full_name for m in self.members]


class PublicInvitationResponse(BaseModel):
    """Public family invitation payload (excludes internal admin notes & contact phone)."""

    slug: str
    family_name: str
    assigned_tickets: int
    confirmed_tickets: int
    rsvp_status: RsvpStatus
    personal_message: Optional[str]
    rsvp_note: Optional[str]
    rsvp_responded_at: Optional[datetime]
    members: List[PublicFamilyMemberResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def member_names(self) -> List[str]:
        return [m.full_name for m in self.members]

    @computed_field
    @property
    def max_selectable_tickets(self) -> int:
        return self.assigned_tickets

    @computed_field
    @property
    def rsvp_deadline(self) -> Optional[datetime]:
        return settings.RSVP_DEADLINE

    @computed_field
    @property
    def is_rsvp_open(self) -> bool:
        if settings.RSVP_DEADLINE is None:
            return True
        return utc_now() <= settings.RSVP_DEADLINE


class MemberAttendanceSelection(BaseModel):
    member_id: uuid.UUID
    is_attending: bool
    dietary_restrictions: Optional[str] = Field(None, max_length=200)


class RsvpConfirmRequest(BaseModel):
    """
    Allows a family to confirm attendance by choosing how many people will attend
    (`confirmed_tickets`, from 0 up to `assigned_tickets`) and optionally selecting
    which specific family members are attending.
    """

    confirmed_tickets: Optional[int] = Field(
        None,
        ge=0,
        le=50,
        description="Cantidad de personas que asistirán (0 si no podrán asistir).",
    )
    rsvp_note: Optional[str] = Field(
        None,
        max_length=500,
        description="Mensaje opcional de la familia para los novios.",
    )
    attending_member_ids: Optional[List[uuid.UUID]] = Field(
        None,
        description="Lista opcional de IDs de integrantes que asistirán.",
    )
    member_selections: Optional[List[MemberAttendanceSelection]] = Field(
        None,
        description="Opcional: detalle individual por integrante (asistencia y restricciones alimenticias).",
    )

    @model_validator(mode="after")
    def validate_selection_present(self) -> "RsvpConfirmRequest":
        if (
            self.confirmed_tickets is None
            and self.attending_member_ids is None
            and self.member_selections is None
        ):
            raise ValueError(
                "Debes indicar cuántas personas asistirán (confirmed_tickets) o seleccionar integrantes."
            )
        return self


class AdminRsvpUpdateRequest(RsvpConfirmRequest):
    """Admin-side RSVP override (can also reset a family back to pending)."""

    reset_to_pending: bool = False

    @model_validator(mode="after")
    def validate_selection_present(self) -> "AdminRsvpUpdateRequest":
        if self.reset_to_pending:
            return self
        if (
            self.confirmed_tickets is None
            and self.attending_member_ids is None
            and self.member_selections is None
        ):
            raise ValueError(
                "Debes indicar confirmed_tickets, seleccionar integrantes o activar reset_to_pending."
            )
        return self
