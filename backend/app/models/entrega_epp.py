from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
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


class EntregaEPP(Base):
    __tablename__ = "entregas_epp"

    __table_args__ = (
        # Un movimiento solo puede representar
        # una cabecera de entrega EPP.
        UniqueConstraint(
            "movimiento_id",
            name="uq_entregas_epp_movimiento",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    # Movimiento general:
    # fecha, proyecto, usuario HSE, documento, etc.
    movimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "movimientos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    trabajador_id: Mapped[int] = mapped_column(
        ForeignKey(
            "trabajadores.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    # Cargo que tenía el trabajador al momento
    # de la entrega.
    #
    # Es nullable porque tendremos registros
    # históricos que podrían no tener cargo.
    cargo_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "cargos.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    # Matriz utilizada como referencia
    # en el momento de la dotación.
    matriz_epp_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "matrices_epp.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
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


class EntregaEPPDetalle(Base):
    __tablename__ = "entregas_epp_detalles"

    __table_args__ = (
        # Cada movimiento_detalle solo puede estar
        # asociado a un detalle EPP.
        UniqueConstraint(
            "movimiento_detalle_id",
            name=(
                "uq_entregas_epp_detalles_movimiento_detalle"
            ),
        ),

        # No repetimos exactamente el mismo producto
        # dentro de una misma entrega.
        UniqueConstraint(
            "entrega_epp_id",
            "producto_epp_id",
            name="uq_entrega_epp_producto",
        ),

        # Valores válidos para el motivo.
        CheckConstraint(
            (
                "motivo_entrega IN ("
                "'DOTACION_INICIAL', "
                "'REPOSICION_PROGRAMADA', "
                "'REPOSICION_ANTICIPADA', "
                "'CAMBIO_TALLA', "
                "'PERDIDA', "
                "'DETERIORO', "
                "'OTRO'"
                ")"
            ),
            name="ck_entrega_epp_motivo",
        ),

        CheckConstraint(
            """
            (
                vida_util_valor_aplicada IS NULL
                AND vida_util_unidad_aplicada IS NULL
            )
            OR
            (
                vida_util_valor_aplicada IS NOT NULL
                AND vida_util_valor_aplicada > 0
                AND vida_util_unidad_aplicada IS NOT NULL
                AND vida_util_unidad_aplicada IN (
                    'DIAS',
                    'SEMANAS',
                    'MESES',
                    'ANIOS'
                )
            )
            """,
            name="ck_entrega_epp_vida_util",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    entrega_epp_id: Mapped[int] = mapped_column(
        ForeignKey(
            "entregas_epp.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # Este es el detalle valorizado que consume FIFO.
    movimiento_detalle_id: Mapped[int] = mapped_column(
        ForeignKey(
            "movimiento_detalles.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    producto_epp_id: Mapped[int] = mapped_column(
        ForeignKey(
            "productos_epp.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    # Si el producto fue entregado por una exigencia
    # específica de la matriz, conservamos la referencia.
    matriz_epp_detalle_id: Mapped[int | None] = (
        mapped_column(
            ForeignKey(
                "matriz_epp_detalles.id",
                ondelete="SET NULL",
            ),
            nullable=True,
            index=True,
        )
    )

    motivo_entrega: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    # Ej.:
    # "Botín deteriorado por trabajo en campo"
    # "Pérdida reportada el 08/09/2026"
    # "Cambio de talla 41 a 42"
    justificacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Snapshot de la vida útil que realmente
    # se aplicó en esta entrega.
    #
    # Primero se intentará usar la vida útil de
    # la matriz del cargo. Si no existe, se usará
    # la vida útil general de tipos_epp.
    vida_util_valor_aplicada: Mapped[
        int | None
    ] = mapped_column(
        Integer,
        nullable=True,
    )

    vida_util_unidad_aplicada: Mapped[
        str | None
    ] = mapped_column(
        String(10),
        nullable=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )