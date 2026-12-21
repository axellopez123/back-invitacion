import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel

from app.models.enums import FamilySide, RsvpStatus


class SideBreakdownItem(BaseModel):
    side: FamilySide
    total_families: int
    responded_families: int
    assigned_tickets: int
    confirmed_tickets: int


class RecentRsvpItem(BaseModel):
    family_id: uuid.UUID
    slug: str
    family_name: str
    assigned_tickets: int
    confirmed_tickets: int
    rsvp_status: RsvpStatus
    rsvp_note: Optional[str]
    rsvp_responded_at: datetime


class DashboardSummaryResponse(BaseModel):
    total_families: int
    families_confirmed: int
    families_partial: int
    families_declined: int
    families_pending: int
    families_sent: int
    families_opened: int

    total_assigned_tickets: int
    total_confirmed_tickets: int
    total_declined_tickets: int
    total_pending_tickets: int

    total_registered_members: int
    confirmed_children_count: int

    attendance_rate_percent: float
    response_rate_percent: float

    breakdown_by_side: List[SideBreakdownItem]
    recent_rsvps: List[RecentRsvpItem]
