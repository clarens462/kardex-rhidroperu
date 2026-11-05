"""E1 structural identity anchor; not an authentication/session provider."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class IdentidadAcceso(Base):
    __tablename__ = 'identidades_acceso'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default='true', default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
