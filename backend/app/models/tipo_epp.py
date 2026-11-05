from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Integer,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.database.base import Base


class TipoEPP(Base):
    __tablename__ = "tipos_epp"
    __table_args__ = (
        UniqueConstraint('tenant_id','codigo',name='uq_tipos_epp_tenant_codigo'),
        UniqueConstraint('tenant_id','nombre',name='uq_tipos_epp_tenant_nombre'),
        CheckConstraint(
            """
            (
                vida_util_valor IS NULL
                AND vida_util_unidad IS NULL
            )
            OR
            (
                vida_util_valor IS NOT NULL
                AND vida_util_valor > 0
                AND vida_util_unidad IS NOT NULL
                AND vida_util_unidad IN (
                    'DIAS',
                    'SEMANAS',
                    'MESES',
                    'ANIOS'
                )
            )
            """,
            name="ck_tipos_epp_vida_util",
        ),
    )


    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    tenant_id: Mapped[int] = mapped_column(BigInteger,ForeignKey('tenants.id',name='fk_tipos_epp_tenant',ondelete='RESTRICT'),nullable=False,index=True)

    codigo: Mapped[str] = mapped_column(
        String(30),
        unique=False,
        nullable=False,
        index=True,
    )

    nombre: Mapped[str] = mapped_column(
        String(150),
        unique=False,
        nullable=False,
        index=True,
    )

    categoria: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    vida_util_valor: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    vida_util_unidad: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
    )

    factor_riesgo: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    descripcion_riesgo: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    uso: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    especificaciones: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    norma: Mapped[str | None] = mapped_column(
        String(250),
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
