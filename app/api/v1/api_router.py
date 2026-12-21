from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    dashboard,
    families,
    invitations,
    settings,
    songs,
    users,
)

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(families.router)
api_router.include_router(invitations.router)
api_router.include_router(dashboard.router)
api_router.include_router(songs.router)
api_router.include_router(settings.router)
