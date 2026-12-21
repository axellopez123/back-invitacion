from typing import List, Optional

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.schemas.family import (
    PublicFamilySummary,
    PublicInvitationResponse,
    RsvpConfirmRequest,
)
from app.services.family_service import family_service

router = APIRouter(prefix="/invitations", tags=["Invitación Pública y RSVP"])


@router.get("", response_model=List[PublicFamilySummary])
async def list_public_families(
    session: SessionDep,
    search: Optional[str] = Query(
        None,
        description="Filtrar familias por nombre o integrante para el selector público.",
    ),
):
    """
    Devuelve el directorio público ligero de familias (slug, nombre y boletos asignados)
    para el buscador/selector de la invitación.
    """
    return await family_service.list_families(session=session, search=search)


@router.get("/{slug}", response_model=PublicInvitationResponse)
async def get_invitation_by_slug(
    slug: str,
    session: SessionDep,
):
    """
    Obtiene la invitación personalizada de una familia por su enlace único (`slug`),
    incluyendo sus boletos asignados, integrantes y estado de confirmación actual.
    Registra automáticamente la primera apertura del enlace.
    """
    return await family_service.get_public_invitation(
        session=session,
        slug=slug,
        mark_opened=True,
    )


@router.post("/{slug}/rsvp", response_model=PublicInvitationResponse)
async def confirm_rsvp(
    slug: str,
    rsvp_in: RsvpConfirmRequest,
    session: SessionDep,
):
    """
    Registra o actualiza la confirmación de asistencia de una familia,
    indicando cuántas personas van a ir (`confirmed_tickets`, de 0 hasta sus boletos asignados)
    y opcionalmente qué integrantes específicos asistirán y un mensaje para los novios.
    """
    return await family_service.confirm_rsvp_by_slug(
        session=session,
        slug=slug,
        rsvp_in=rsvp_in,
    )


@router.put("/{slug}/rsvp", response_model=PublicInvitationResponse)
async def update_rsvp(
    slug: str,
    rsvp_in: RsvpConfirmRequest,
    session: SessionDep,
):
    """Alias idempotente para actualizar la confirmación de asistencia de una familia."""
    return await family_service.confirm_rsvp_by_slug(
        session=session,
        slug=slug,
        rsvp_in=rsvp_in,
    )
