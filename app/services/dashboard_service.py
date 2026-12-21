from typing import Dict, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import FamilySide, RsvpStatus
from app.models.family import Family
from app.schemas.dashboard import (
    DashboardSummaryResponse,
    RecentRsvpItem,
    SideBreakdownItem,
)


class DashboardService:
    """Computes live wedding invitation & attendance metrics."""

    async def get_summary(self, session: AsyncSession) -> DashboardSummaryResponse:
        stmt = select(Family).options(selectinload(Family.members))
        families = list((await session.execute(stmt)).scalars().all())

        total_families = len(families)
        families_confirmed = 0
        families_partial = 0
        families_declined = 0
        families_pending = 0
        families_sent = 0
        families_opened = 0

        total_assigned_tickets = 0
        total_confirmed_tickets = 0
        total_declined_tickets = 0
        total_pending_tickets = 0

        total_registered_members = 0
        confirmed_children_count = 0

        side_acc: Dict[FamilySide, dict] = {
            side: {
                "total_families": 0,
                "responded_families": 0,
                "assigned_tickets": 0,
                "confirmed_tickets": 0,
            }
            for side in FamilySide
        }

        responded_families_list: List[Family] = []

        for f in families:
            total_assigned_tickets += f.assigned_tickets
            total_confirmed_tickets += f.confirmed_tickets
            total_registered_members += len(f.members)

            if f.invitation_sent:
                families_sent += 1
            if f.invitation_opened_at is not None:
                families_opened += 1

            bucket = side_acc[f.side]
            bucket["total_families"] += 1
            bucket["assigned_tickets"] += f.assigned_tickets
            bucket["confirmed_tickets"] += f.confirmed_tickets

            if f.rsvp_status == RsvpStatus.CONFIRMED:
                families_confirmed += 1
                bucket["responded_families"] += 1
                responded_families_list.append(f)
            elif f.rsvp_status == RsvpStatus.PARTIAL:
                families_partial += 1
                total_declined_tickets += f.assigned_tickets - f.confirmed_tickets
                bucket["responded_families"] += 1
                responded_families_list.append(f)
            elif f.rsvp_status == RsvpStatus.DECLINED:
                families_declined += 1
                total_declined_tickets += f.assigned_tickets
                bucket["responded_families"] += 1
                responded_families_list.append(f)
            else:
                families_pending += 1
                total_pending_tickets += f.assigned_tickets

            for member in f.members:
                if member.is_child and member.is_attending is True:
                    confirmed_children_count += 1

        responded_count = families_confirmed + families_partial + families_declined
        attendance_rate = (
            round((total_confirmed_tickets / total_assigned_tickets) * 100, 2)
            if total_assigned_tickets > 0
            else 0.0
        )
        response_rate = (
            round((responded_count / total_families) * 100, 2)
            if total_families > 0
            else 0.0
        )

        breakdown_by_side = [
            SideBreakdownItem(
                side=side,
                total_families=data["total_families"],
                responded_families=data["responded_families"],
                assigned_tickets=data["assigned_tickets"],
                confirmed_tickets=data["confirmed_tickets"],
            )
            for side, data in side_acc.items()
            if data["total_families"] > 0
        ]

        responded_with_ts = [f for f in responded_families_list if f.rsvp_responded_at is not None]
        responded_with_ts.sort(key=lambda x: x.rsvp_responded_at, reverse=True)
        recent_rsvps = [
            RecentRsvpItem(
                family_id=f.id,
                slug=f.slug,
                family_name=f.family_name,
                assigned_tickets=f.assigned_tickets,
                confirmed_tickets=f.confirmed_tickets,
                rsvp_status=f.rsvp_status,
                rsvp_note=f.rsvp_note,
                rsvp_responded_at=f.rsvp_responded_at,
            )
            for f in responded_with_ts[:10]
        ]

        return DashboardSummaryResponse(
            total_families=total_families,
            families_confirmed=families_confirmed,
            families_partial=families_partial,
            families_declined=families_declined,
            families_pending=families_pending,
            families_sent=families_sent,
            families_opened=families_opened,
            total_assigned_tickets=total_assigned_tickets,
            total_confirmed_tickets=total_confirmed_tickets,
            total_declined_tickets=total_declined_tickets,
            total_pending_tickets=total_pending_tickets,
            total_registered_members=total_registered_members,
            confirmed_children_count=confirmed_children_count,
            attendance_rate_percent=attendance_rate,
            response_rate_percent=response_rate,
            breakdown_by_side=breakdown_by_side,
            recent_rsvps=recent_rsvps,
        )


dashboard_service = DashboardService()
