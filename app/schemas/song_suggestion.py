import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class SongSuggestionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    artist: str = Field(default="", max_length=120)
    suggested_by: str = Field(default="Invitado especial", max_length=120)
    artwork_url: Optional[str] = Field(None, max_length=500)
    family_slug: Optional[str] = Field(None, max_length=120)


class SongSuggestionResponse(BaseModel):
    id: uuid.UUID
    family_id: Optional[uuid.UUID]
    title: str
    artist: str
    suggested_by: str
    artwork_url: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
