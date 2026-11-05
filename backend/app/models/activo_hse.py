from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.database.base import Base


# =========================================================
# ACTIVO HSE
# =========================================================


class ActivoHSE(Base):
    __tablename__ = "activos_hse"
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tenants.id", name="fk_activos_hse_tenant", ondelete="RESTRICT"), nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "codigo",
            name="uq_activos_hse_tenant_codigo",
        ),
        UniqueConstraint(
            "tenant_id",
            "qr_codigo",
            name="uq_activos_hse_tenant_qr_codigo",
        ),
        CheckConstraint(
            """
            tipo IN (
                'EXTINTOR',
                'BOTIQUIN',
                'KIT_ANTIDERRAME'
            )
            """,
            name="ck_activos_hse_tipo",
        ),
        CheckConstraint(
            """
            estado IN (
                'OPERATIVO',
                'OBSERVADO',
                'MANTENIMIENTO',
                'FUERA_SERVICIO',
                'BAJA'
            )
            """,
            name="ck_activos_hse_estado",
        ),
        CheckConstraint(
            """
            fecha_baja IS NULL
            OR fecha_alta IS NULL
            OR fecha_baja >= fecha_alta
            """,
            name="ck_activos_hse_fechas",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    # -----------------------------------------------------
    # IDENTIFICACIÓN
    # -----------------------------------------------------

    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    qr_codigo: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    tipo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    nombre: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    descripcion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # -----------------------------------------------------
    # DATOS DEL ACTIVO
    # -----------------------------------------------------

    marca: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    modelo: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    serie: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    # -----------------------------------------------------
    # TRAZABILIDAD CON INVENTARIO
    #
    # Ejemplo:
    # Un KIT_ANTIDERRAME puede salir del inventario HSE-KIT
    # y convertirse luego en un activo individual con QR.
    # -----------------------------------------------------

    producto_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "productos.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    lote_origen_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "lotes.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    # -----------------------------------------------------
    # CICLO DE VIDA
    # -----------------------------------------------------

    fecha_alta: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    fecha_baja: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    estado: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="OPERATIVO",
        server_default="OPERATIVO",
        index=True,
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


# =========================================================
# HISTORIAL DE ASIGNACIONES / UBICACIONES
# =========================================================


class ActivoHSEAsignacion(Base):
    __tablename__ = "activos_hse_asignaciones"

    __table_args__ = (
        CheckConstraint(
            """
            fecha_hasta IS NULL
            OR fecha_hasta >= fecha_desde
            """,
            name="ck_activos_hse_asignacion_fechas",
        ),

        # PostgreSQL:
        # solo puede existir UNA asignación abierta
        # por activo.
        Index(
            "uq_activos_hse_asignacion_abierta",
            "activo_hse_id",
            unique=True,
            postgresql_where=text(
                "fecha_hasta IS NULL"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    activo_hse_id: Mapped[int] = mapped_column(
        ForeignKey(
            "activos_hse.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    # -----------------------------------------------------
    # DESTINO
    # -----------------------------------------------------

    proyecto_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "proyectos.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    responsable_trabajador_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "trabajadores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    ubicacion: Mapped[str | None] = mapped_column(
        String(250),
        nullable=True,
        index=True,
    )

    # -----------------------------------------------------
    # PERIODO DE ASIGNACIÓN
    # -----------------------------------------------------

    fecha_desde: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    fecha_hasta: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
        index=True,
    )

    motivo: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Quién registró el movimiento/asignación.
    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )