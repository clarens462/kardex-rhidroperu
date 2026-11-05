from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Cargo(Base):
    __tablename__ = "cargos"
    __table_args__ = (UniqueConstraint('tenant_id','nombre',name='uq_cargos_tenant_nombre'),)
    tenant_id: Mapped[int] = mapped_column(BigInteger,ForeignKey('tenants.id',name='fk_cargos_tenant',ondelete='RESTRICT'),nullable=False,index=True)

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    nombre: Mapped[str] = mapped_column(
        String(150),
        unique=False,
        nullable=False,
        index=True,
    )

    descripcion: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
