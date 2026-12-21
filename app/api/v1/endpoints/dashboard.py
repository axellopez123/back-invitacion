from fastapi import APIRouter

from app.api.deps import CurrentUserDep, SessionDep
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.dashboard_service import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["Resumen de Asistencia"])


@router.get("", response_model=DashboardSummaryResponse)
@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    session: SessionDep,
    _current_user: CurrentUserDep,
):
    """
    Devuelve métricas en tiempo real de la boda:
    total de familias, boletos asignados, personas confirmadas, declinadas, pendientes,
    desglose por lado (novia/novio/ambos/amigos) y últimas confirmaciones recibidas.
    """
    return await dashboard_service.get_summary(session=session)
