import uuid
from typing import List, Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import (
    BusinessRuleViolationException,
    DuplicateEntityException,
    EntityNotFoundException,
)
from app.db.base import utc_now
from app.models.enums import FamilySide, RsvpStatus
from app.models.family import Family, FamilyMember
from app.schemas.family import (
    AdminRsvpUpdateRequest,
    FamilyCreate,
    FamilyMemberCreate,
    FamilyMemberUpdate,
    FamilyUpdate,
    RsvpConfirmRequest,
)
from app.services.settings_service import settings_service
from app.utils.slug import slugify


class FamilyService:
    """Service managing invited families, family members, and RSVP attendance selections."""

    async def _load_family_by_id(self, session: AsyncSession, family_id: uuid.UUID) -> Family:
        stmt = (
            select(Family)
            .options(selectinload(Family.members))
            .where(Family.id == family_id)
        )
        family = (await session.execute(stmt)).scalar_one_or_none()
        if not family:
            raise EntityNotFoundException("Familia", family_id)
        return family

    async def _load_family_by_slug(self, session: AsyncSession, slug: str) -> Family:
        clean_slug = slug.strip().lower()
        stmt = (
            select(Family)
            .options(selectinload(Family.members))
            .where(Family.slug == clean_slug)
        )
        family = (await session.execute(stmt)).scalar_one_or_none()
        if not family:
            raise EntityNotFoundException("Invitación familiar", clean_slug)
        return family

    async def _resolve_unique_slug(
        self,
        session: AsyncSession,
        family_name: str,
        explicit_slug: Optional[str] = None,
        exclude_family_id: Optional[uuid.UUID] = None,
    ) -> str:
        if explicit_slug is not None:
            candidate = slugify(explicit_slug)
            stmt = select(Family.id).where(Family.slug == candidate)
            if exclude_family_id:
                stmt = stmt.where(Family.id != exclude_family_id)
            if (await session.execute(stmt)).scalar_one_or_none():
                raise DuplicateEntityException("familia", "slug", candidate)
            return candidate

        base_slug = slugify(family_name)
        candidate = base_slug
        suffix = 2
        while True:
            stmt = select(Family.id).where(Family.slug == candidate)
            if exclude_family_id:
                stmt = stmt.where(Family.id != exclude_family_id)
            if not (await session.execute(stmt)).scalar_one_or_none():
                return candidate
            candidate = f"{base_slug}-{suffix}"
            suffix += 1

    async def list_families(
        self,
        session: AsyncSession,
        search: Optional[str] = None,
        rsvp_status: Optional[RsvpStatus] = None,
        side: Optional[FamilySide] = None,
        invitation_sent: Optional[bool] = None,
    ) -> List[Family]:
        stmt = select(Family).options(selectinload(Family.members))

        if rsvp_status is not None:
            stmt = stmt.where(Family.rsvp_status == rsvp_status)
        if side is not None:
            stmt = stmt.where(Family.side == side)
        if invitation_sent is not None:
            stmt = stmt.where(Family.invitation_sent == invitation_sent)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Family.family_name.ilike(pattern),
                    Family.slug.ilike(pattern),
                    Family.table_number.ilike(pattern),
                    Family.members.any(FamilyMember.full_name.ilike(pattern)),
                )
            )

        stmt = stmt.order_by(Family.family_name.asc())
        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def get_family(self, session: AsyncSession, family_id: uuid.UUID) -> Family:
        return await self._load_family_by_id(session, family_id)

    async def create_family(self, session: AsyncSession, data: FamilyCreate) -> Family:
        slug = await self._resolve_unique_slug(
            session,
            family_name=data.family_name,
            explicit_slug=data.slug,
        )

        family = Family(
            slug=slug,
            family_name=data.family_name.strip(),
            assigned_tickets=data.assigned_tickets,
            confirmed_tickets=0,
            rsvp_status=RsvpStatus.PENDING,
            side=data.side,
            table_number=data.table_number.strip() if data.table_number else None,
            personal_message=data.personal_message.strip() if data.personal_message else None,
            contact_phone=data.contact_phone.strip() if data.contact_phone else None,
            invitation_sent=data.invitation_sent,
            internal_notes=data.internal_notes.strip() if data.internal_notes else None,
        )

        for idx, member_in in enumerate(data.members):
            family.members.append(
                FamilyMember(
                    full_name=member_in.full_name.strip(),
                    is_child=member_in.is_child,
                    is_attending=member_in.is_attending,
                    dietary_restrictions=(
                        member_in.dietary_restrictions.strip()
                        if member_in.dietary_restrictions
                        else None
                    ),
                    display_order=(
                        member_in.display_order if member_in.display_order is not None else idx
                    ),
                )
            )

        session.add(family)
        await session.flush()
        return await self._load_family_by_id(session, family.id)

    async def bulk_create_families(
        self,
        session: AsyncSession,
        items: List[FamilyCreate],
    ) -> List[Family]:
        created: List[Family] = []
        for item in items:
            created.append(await self.create_family(session, item))
        return created

    async def update_family(
        self,
        session: AsyncSession,
        family_id: uuid.UUID,
        data: FamilyUpdate,
    ) -> Family:
        family = await self._load_family_by_id(session, family_id)

        if data.slug is not None:
            family.slug = await self._resolve_unique_slug(
                session,
                family_name=data.family_name or family.family_name,
                explicit_slug=data.slug,
                exclude_family_id=family.id,
            )

        if data.family_name is not None:
            family.family_name = data.family_name.strip()

        if data.assigned_tickets is not None:
            if data.assigned_tickets < family.confirmed_tickets:
                raise BusinessRuleViolationException(
                    f"No puedes reducir los boletos asignados a {data.assigned_tickets} porque "
                    f"la familia ya tiene {family.confirmed_tickets} confirmados. "
                    f"Ajusta o reinicia primero su confirmación.",
                    details={
                        "assigned_tickets": data.assigned_tickets,
                        "confirmed_tickets": family.confirmed_tickets,
                    },
                )
            family.assigned_tickets = data.assigned_tickets
            if family.rsvp_status in (RsvpStatus.CONFIRMED, RsvpStatus.PARTIAL):
                family.rsvp_status = (
                    RsvpStatus.CONFIRMED
                    if family.confirmed_tickets == family.assigned_tickets
                    else RsvpStatus.PARTIAL
                )

        if data.side is not None:
            family.side = data.side
        if data.table_number is not None:
            family.table_number = data.table_number.strip() or None
        if data.personal_message is not None:
            family.personal_message = data.personal_message.strip() or None
        if data.contact_phone is not None:
            family.contact_phone = data.contact_phone.strip() or None
        if data.invitation_sent is not None:
            family.invitation_sent = data.invitation_sent
        if data.internal_notes is not None:
            family.internal_notes = data.internal_notes.strip() or None

        if data.members is not None:
            # Preserve existing member attendance/dietary state when matching by name
            existing_by_name = {
                m.full_name.strip().lower(): {
                    "is_attending": m.is_attending,
                    "is_child": m.is_child,
                    "dietary_restrictions": m.dietary_restrictions,
                }
                for m in family.members
            }
            family.members.clear()
            await session.flush()
            for idx, member_in in enumerate(data.members):
                clean_name = member_in.full_name.strip()
                prev = existing_by_name.get(clean_name.lower())
                family.members.append(
                    FamilyMember(
                        full_name=clean_name,
                        is_child=(
                            member_in.is_child
                            if member_in.is_child
                            else (prev["is_child"] if prev else False)
                        ),
                        is_attending=(
                            member_in.is_attending
                            if member_in.is_attending is not None
                            else (prev["is_attending"] if prev else None)
                        ),
                        dietary_restrictions=(
                            member_in.dietary_restrictions.strip()
                            if member_in.dietary_restrictions
                            else (prev["dietary_restrictions"] if prev else None)
                        ),
                        display_order=(
                            member_in.display_order if member_in.display_order is not None else idx
                        ),
                    )
                )

        await session.flush()
        return await self._load_family_by_id(session, family.id)

    async def delete_family(self, session: AsyncSession, family_id: uuid.UUID) -> None:
        family = await self._load_family_by_id(session, family_id)
        await session.delete(family)
        await session.flush()

    # -----------------------------------------------------------------------
    # Family Member CRUD (per family)
    # -----------------------------------------------------------------------

    async def add_member(
        self,
        session: AsyncSession,
        family_id: uuid.UUID,
        data: FamilyMemberCreate,
    ) -> FamilyMember:
        family = await self._load_family_by_id(session, family_id)
        next_order = (
            data.display_order
            if data.display_order is not None
            else (max((m.display_order for m in family.members), default=-1) + 1)
        )
        member = FamilyMember(
            family_id=family.id,
            full_name=data.full_name.strip(),
            is_child=data.is_child,
            is_attending=data.is_attending,
            dietary_restrictions=(
                data.dietary_restrictions.strip() if data.dietary_restrictions else None
            ),
            display_order=next_order,
        )
        session.add(member)
        await session.flush()
        await session.refresh(member)
        return member

    async def update_member(
        self,
        session: AsyncSession,
        family_id: uuid.UUID,
        member_id: uuid.UUID,
        data: FamilyMemberUpdate,
    ) -> FamilyMember:
        await self._load_family_by_id(session, family_id)
        stmt = select(FamilyMember).where(
            FamilyMember.id == member_id,
            FamilyMember.family_id == family_id,
        )
        member = (await session.execute(stmt)).scalar_one_or_none()
        if not member:
            raise EntityNotFoundException("Integrante", member_id)

        if data.full_name is not None:
            member.full_name = data.full_name.strip()
        if data.is_child is not None:
            member.is_child = data.is_child
        if data.is_attending is not None:
            member.is_attending = data.is_attending
        if data.dietary_restrictions is not None:
            member.dietary_restrictions = data.dietary_restrictions.strip() or None
        if data.display_order is not None:
            member.display_order = data.display_order

        await session.flush()
        await session.refresh(member)
        return member

    async def delete_member(
        self,
        session: AsyncSession,
        family_id: uuid.UUID,
        member_id: uuid.UUID,
    ) -> None:
        await self._load_family_by_id(session, family_id)
        stmt = select(FamilyMember).where(
            FamilyMember.id == member_id,
            FamilyMember.family_id == family_id,
        )
        member = (await session.execute(stmt)).scalar_one_or_none()
        if not member:
            raise EntityNotFoundException("Integrante", member_id)
        await session.delete(member)
        await session.flush()

    # -----------------------------------------------------------------------
    # Public Invitation & RSVP Confirmation
    # -----------------------------------------------------------------------

    async def get_public_invitation(
        self,
        session: AsyncSession,
        slug: str,
        mark_opened: bool = True,
    ) -> Family:
        family = await self._load_family_by_slug(session, slug)
        if mark_opened and family.invitation_opened_at is None:
            family.invitation_opened_at = utc_now()
            await session.flush()
        return family

    async def _apply_rsvp(
        self,
        session: AsyncSession,
        family: Family,
        rsvp_in: RsvpConfirmRequest,
    ) -> Family:
        members_by_id = {m.id: m for m in family.members}

        # Handle detailed per-member selections if supplied
        selected_attending_count: Optional[int] = None

        if rsvp_in.member_selections is not None:
            for sel in rsvp_in.member_selections:
                if sel.member_id not in members_by_id:
                    raise BusinessRuleViolationException(
                        f"El integrante '{sel.member_id}' no pertenece a la familia '{family.family_name}'.",
                        details={"member_id": str(sel.member_id)},
                    )
            selection_map = {sel.member_id: sel for sel in rsvp_in.member_selections}
            for member in family.members:
                if member.id in selection_map:
                    sel = selection_map[member.id]
                    member.is_attending = sel.is_attending
                    if sel.dietary_restrictions is not None:
                        member.dietary_restrictions = sel.dietary_restrictions.strip() or None
                elif rsvp_in.confirmed_tickets is None:
                    member.is_attending = False
            selected_attending_count = sum(1 for m in family.members if m.is_attending is True)

        elif rsvp_in.attending_member_ids is not None:
            unique_ids = set(rsvp_in.attending_member_ids)
            invalid_ids = [str(mid) for mid in unique_ids if mid not in members_by_id]
            if invalid_ids:
                raise BusinessRuleViolationException(
                    "Uno o más integrantes seleccionados no pertenecen a esta familia.",
                    details={"invalid_member_ids": invalid_ids},
                )
            for member in family.members:
                member.is_attending = member.id in unique_ids
            selected_attending_count = len(unique_ids)

        # Determine final confirmed_tickets
        if rsvp_in.confirmed_tickets is not None:
            confirmed = rsvp_in.confirmed_tickets
            if selected_attending_count is not None and confirmed < selected_attending_count:
                raise BusinessRuleViolationException(
                    f"La cantidad de personas confirmadas ({confirmed}) no puede ser menor "
                    f"a los integrantes marcados como asistentes ({selected_attending_count}).",
                    details={
                        "confirmed_tickets": confirmed,
                        "selected_attending_members": selected_attending_count,
                    },
                )
        else:
            confirmed = selected_attending_count if selected_attending_count is not None else 0

        # Validate against assigned_tickets
        if confirmed < 0 or confirmed > family.assigned_tickets:
            raise BusinessRuleViolationException(
                f"Solo puedes confirmar entre 0 y {family.assigned_tickets} "
                f"{'boleto' if family.assigned_tickets == 1 else 'boletos'} para {family.family_name}.",
                details={
                    "assigned_tickets": family.assigned_tickets,
                    "requested_confirmed_tickets": confirmed,
                },
            )

        # Sync member attendance flags in count-only mode for clean states (0 or full)
        if rsvp_in.member_selections is None and rsvp_in.attending_member_ids is None:
            if confirmed == 0:
                for member in family.members:
                    member.is_attending = False
            elif confirmed == family.assigned_tickets and len(family.members) <= family.assigned_tickets:
                for member in family.members:
                    member.is_attending = True
            else:
                # Partial count selected without specifying who: clear stale flags
                for member in family.members:
                    member.is_attending = None

        family.confirmed_tickets = confirmed
        if confirmed == 0:
            family.rsvp_status = RsvpStatus.DECLINED
        elif confirmed < family.assigned_tickets:
            family.rsvp_status = RsvpStatus.PARTIAL
        else:
            family.rsvp_status = RsvpStatus.CONFIRMED

        if rsvp_in.rsvp_note is not None:
            family.rsvp_note = rsvp_in.rsvp_note.strip() or None

        family.rsvp_responded_at = utc_now()
        if family.invitation_opened_at is None:
            family.invitation_opened_at = family.rsvp_responded_at

        await session.flush()
        return await self._load_family_by_id(session, family.id)

    async def confirm_rsvp_by_slug(
        self,
        session: AsyncSession,
        slug: str,
        rsvp_in: RsvpConfirmRequest,
    ) -> Family:
        if not await settings_service.is_manual_rsvp_open(session):
            raise BusinessRuleViolationException(
                "Las confirmaciones en línea están cerradas temporalmente. "
                "Por favor comunícate directamente con los novios."
            )
        deadline = await settings_service.get_effective_rsvp_deadline(session)
        if deadline is not None and utc_now() > deadline:
            raise BusinessRuleViolationException(
                "La fecha límite para confirmar asistencia ha finalizado. "
                "Por favor comunícate directamente con los novios.",
                details={"rsvp_deadline": deadline.isoformat()},
            )
        family = await self._load_family_by_slug(session, slug)
        return await self._apply_rsvp(session, family, rsvp_in)

    async def admin_update_rsvp(
        self,
        session: AsyncSession,
        family_id: uuid.UUID,
        rsvp_in: AdminRsvpUpdateRequest,
    ) -> Family:
        family = await self._load_family_by_id(session, family_id)
        if rsvp_in.reset_to_pending:
            family.confirmed_tickets = 0
            family.rsvp_status = RsvpStatus.PENDING
            family.rsvp_note = None
            family.rsvp_responded_at = None
            for member in family.members:
                member.is_attending = None
            await session.flush()
            return await self._load_family_by_id(session, family.id)
        return await self._apply_rsvp(session, family, rsvp_in)


family_service = FamilyService()
