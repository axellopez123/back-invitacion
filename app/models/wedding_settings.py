from typing import Any, Dict

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class WeddingSettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Singleton table storing the full editable wedding invitation configuration."""

    __tablename__ = "wedding_settings"

    singleton_key: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        index=True,
        default="default",
        nullable=False,
    )
    config_data: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<WeddingSettings key={self.singleton_key}>"
