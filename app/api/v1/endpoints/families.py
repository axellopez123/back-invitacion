import uuid
from typing import List, Optional

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUserDep, SessionDep
from app.models.enums import FamilySide, RsvpStatus
from app.schemas.family import (
    AdminRsvpUpdateRequest,
    FamilyBulkCreateRequest,
    FamilyCreate,
    FamilyMemberCreate,
    FamilyMemberResponse,
    FamilyMemberUpdate,
    FamilyResponse,
    FamilyUpdate,
)
from app.services.family_service import family_service

router = APIRouter(prefix="/families", tags=["Administración de Familias e Invitados"])


@router.get("", response_model=List[FamilyResponse])
async def list_families(
    session: SessionDep,
    _current_user: CurrentUserDep,
    search: Optional[str] = Query(
        None,
        description="Buscar por nombre de familia, slug, mesa o nombre de algún integrante.",
    ),
    rsvp_status: Optional[RsvpStatus] = Query(
        None,
        description="Filtrar por estado de confirmación (pending, confirmed, partial, declined).",
    ),
    side: Optional[FamilySide] = Query(
        None,
        description="Filtrar por lado (novia, novio, ambos, amigos).",
    ),
    invitation_sent: Optional[bool] = Query(
        None,
        description="Filtrar por si ya se envió la invitación.",
    ),
):
    """Lista todas las familias invitadas con sus boletos, integrantes y estado de confirmación."""
    return await family_service.list_families(
        session=session,
        search=search,
        rsvp_status=rsvp_status,
        side=side,
        invitation_sent=invitation_sent,
    )


@router.post("", response_model=FamilyResponse, status_code=status.HTTP_201_CREATED)
async def create_family(
    family_in: FamilyCreate,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Crea una nueva familia invitada con su cantidad de boletos e integrantes."""
    return await family_service.create_family(session=session, data=family_in)


@router.post("/bulk", response_model=List[FamilyResponse], status_code=status.HTTP_201_CREATED)
async def bulk_create_families(
    payload: FamilyBulkCreateRequest,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Crea múltiples familias e integrantes en una sola petición."""
    return await family_service.bulk_create_families(session=session, items=payload.families)


@router.get("/{family_id}", response_model=FamilyResponse)
async def get_family(
    family_id: uuid.UUID,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Obtiene el detalle completo de una familia invitada y sus integrantes."""
    return await family_service.get_family(session=session, family_id=family_id)


@router.patch("/{family_id}", response_model=FamilyResponse)
async def update_family(
    family_id: uuid.UUID,
    family_in: FamilyUpdate,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Actualiza los datos, boletos asignados, envío o integrantes de una familia."""
    return await family_service.update_family(
        session=session,
        family_id=family_id,
        data=family_in,
    )


@router.delete("/{family_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_family(
    family_id: uuid.UUID,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Elimina una familia invitada y todos sus integrantes."""
    await family_service.delete_family(session=session, family_id=family_id)


@router.patch("/{family_id}/rsvp", response_model=FamilyResponse)
async def admin_update_family_rsvp(
    family_id: uuid.UUID,
    rsvp_in: AdminRsvpUpdateRequest,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """
    Permite al administrador registrar, modificar o reiniciar manualmente la
    confirmación de asistencia de una familia (ej. confirmación telefónica/WhatsApp).
    """
    return await family_service.admin_update_rsvp(
        session=session,
        family_id=family_id,
        rsvp_in=rsvp_in,
    )


# ---------------------------------------------------------------------------
# Gestión individual de integrantes dentro de una familia
# ---------------------------------------------------------------------------


@router.post(
    "/{family_id}/members",
    response_model=FamilyMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_family_member(
    family_id: uuid.UUID,
    member_in: FamilyMemberCreate,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Agrega un integrante individual a una familia existente."""
    return await family_service.add_member(
        session=session,
        family_id=family_id,
        data=member_in,
    )


@router.patch("/{family_id}/members/{member_id}", response_model=FamilyMemberResponse)
async def update_family_member(
    family_id: uuid.UUID,
    member_id: uuid.UUID,
    member_in: FamilyMemberUpdate,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Actualiza los datos de un integrante específico de la familia."""
    return await family_service.update_member(
        session=session,
        family_id=family_id,
        member_id=member_id,
        data=member_in,
    )


@router.delete(
    "/{family_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_family_member(
    family_id: uuid.UUID,
    member_id: uuid.UUID,
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """Elimina a un integrante de una familia."""
    await family_service.delete_member(
        session=session,
        family_id=family_id,
        member_id=member_id,
    )
