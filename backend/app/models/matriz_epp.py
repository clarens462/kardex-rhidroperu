from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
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


class MatrizEPP(Base):
    __tablename__ = "matrices_epp"

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    cargo_id: Mapped[int] = mapped_column(
        ForeignKey(
            "cargos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    nombre: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    vigencia_desde: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    vigencia_hasta: Mapped[date | None] = mapped_column(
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
        index=True,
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


class MatrizEPPDetalle(Base):
    __tablename__ = "matriz_epp_detalles"

    __table_args__ = (
        UniqueConstraint(
            "matriz_epp_id",
            "tipo_epp_id",
            name="uq_matriz_epp_tipo",
        ),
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
            name="ck_matriz_epp_vida_util",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    matriz_epp_id: Mapped[int] = mapped_column(
        ForeignKey(
            "matrices_epp.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    tipo_epp_id: Mapped[int] = mapped_column(
        ForeignKey(
            "tipos_epp.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    cantidad_requerida: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    # Permite que un cargo tenga una frecuencia distinta
    # de la vida util general del tipo de EPP.
    vida_util_valor: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    vida_util_unidad: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
    )

    obligatorio: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
