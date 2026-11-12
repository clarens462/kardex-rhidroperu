from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Trabajador(Base):
    __tablename__ = "trabajadores"
    __table_args__ = (UniqueConstraint('tenant_id','documento',name='uq_trabajadores_tenant_documento'),)
    tenant_id: Mapped[int] = mapped_column(BigInteger,ForeignKey('tenants.id',name='fk_trabajadores_tenant',ondelete='RESTRICT'),nullable=False,index=True)

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    documento: Mapped[str | None] = mapped_column(
        String(20),
        unique=False,
        nullable=True,
        index=True,
    )

    nombre_completo: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
    )

    cargo_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "cargos.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    area: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # UAT-010: área de la empresa. FK compuesta con la organización en la base (c0d1e2f3a4b5); el texto libre «area» se conserva
    # como referencia histórica y nunca se convierte en área por coincidencia de nombres.
    area_organizacional_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        index=True,
    )

    telefono: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    fecha_ingreso: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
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
