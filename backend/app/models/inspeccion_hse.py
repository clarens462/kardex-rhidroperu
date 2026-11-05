from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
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


# =========================================================
# PLANTILLA / VERSION DE CHECKLIST
# =========================================================


class ChecklistHSE(Base):
    __tablename__ = "checklists_hse"
    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tenants.id", name="fk_checklists_hse_tenant", ondelete="RESTRICT"), nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "codigo",
            "version",
            name="uq_checklists_hse_tenant_codigo_version",
        ),
        CheckConstraint(
            """
            tipo_activo IN (
                'EXTINTOR',
                'BOTIQUIN',
                'KIT_ANTIDERRAME'
            )
            """,
            name="ck_checklists_hse_tipo_activo",
        ),
        CheckConstraint(
            "version > 0",
            name="ck_checklists_hse_version_positiva",
        ),
        CheckConstraint(
            """
            vigencia_hasta IS NULL
            OR vigencia_desde IS NULL
            OR vigencia_hasta >= vigencia_desde
            """,
            name="ck_checklists_hse_vigencia",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    nombre: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    tipo_activo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    vigencia_desde: Mapped[
        date | None
    ] = mapped_column(
        Date,
        nullable=True,
        index=True,
    )

    vigencia_hasta: Mapped[
        date | None
    ] = mapped_column(
        Date,
        nullable=True,
        index=True,
    )

    observacion: Mapped[
        str | None
    ] = mapped_column(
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

    creado_en: Mapped[
        datetime
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    actualizado_en: Mapped[
        datetime
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# =========================================================
# ITEMS DE LA PLANTILLA
# =========================================================


class ChecklistHSEItem(Base):
    __tablename__ = "checklist_hse_items"

    __table_args__ = (
        UniqueConstraint(
            "checklist_id",
            "codigo",
            name="uq_checklist_hse_item_codigo",
        ),
        UniqueConstraint(
            "checklist_id",
            "orden",
            name="uq_checklist_hse_item_orden",
        ),
        CheckConstraint(
            """
            tipo_control IN (
                'CUMPLIMIENTO',
                'CANTIDAD',
                'ESTADO',
                'VENCIMIENTO',
                'TEXTO'
            )
            """,
            name="ck_checklist_hse_item_tipo_control",
        ),
        CheckConstraint(
            "orden > 0",
            name="ck_checklist_hse_item_orden_positivo",
        ),
        CheckConstraint(
            """
            cantidad_requerida IS NULL
            OR cantidad_requerida >= 0
            """,
            name="ck_checklist_hse_item_cantidad",
        ),
        CheckConstraint(
            """
            permite_reposicion = false
            OR producto_id IS NOT NULL
            """,
            name="ck_checklist_hse_item_reposicion_producto",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    checklist_id: Mapped[int] = mapped_column(
        ForeignKey(
            "checklists_hse.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    descripcion: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    tipo_control: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    # -----------------------------------------------------
    # PRODUCTO OPCIONAL
    #
    # Para alcohol, vendas, guantes, paños absorbentes,
    # etc. permite después reponer desde HSE-BOT/HSE-KIT.
    #
    # Para un control como "señalización visible"
    # simplemente queda NULL.
    # -----------------------------------------------------

    producto_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "productos.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    cantidad_requerida: Mapped[
        Decimal | None
    ] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )

    unidad: Mapped[
        str | None
    ] = mapped_column(
        String(30),
        nullable=True,
    )

    orden: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    obligatorio: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    permite_reposicion: Mapped[
        bool
    ] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    observacion: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    creado_en: Mapped[
        datetime
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


# =========================================================
# INSPECCIÓN
# =========================================================


class InspeccionHSE(Base):
    __tablename__ = "inspecciones_hse"

    __table_args__ = (
        CheckConstraint(
            """
            estado_resultado IN (
                'CONFORME',
                'OBSERVADO',
                'NO_CONFORME'
            )
            """,
            name="ck_inspecciones_hse_estado_resultado",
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

    checklist_id: Mapped[int] = mapped_column(
        ForeignKey(
            "checklists_hse.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    # Asignación/ubicación que tenía el activo
    # cuando fue inspeccionado.
    asignacion_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "activos_hse_asignaciones.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    fecha: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    # Usuario de la aplicación que registró
    # la inspección.
    usuario_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    # Inspector físico, si corresponde a
    # un trabajador registrado.
    inspector_trabajador_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "trabajadores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    estado_resultado: Mapped[
        str
    ] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    observacion_general: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    creado_en: Mapped[
        datetime
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


# =========================================================
# RESULTADO DE CADA ITEM
# =========================================================


class InspeccionHSEDetalle(Base):
    __tablename__ = "inspeccion_hse_detalles"

    __table_args__ = (
        UniqueConstraint(
            "inspeccion_id",
            "checklist_item_id",
            name=(
                "uq_inspeccion_hse_detalle_item"
            ),
        ),
        CheckConstraint(
            """
            estado_item IS NULL
            OR estado_item IN (
                'BUENO',
                'REGULAR',
                'MALO'
            )
            """,
            name="ck_inspeccion_hse_detalle_estado",
        ),
        CheckConstraint(
            """
            cantidad_requerida_aplicada IS NULL
            OR cantidad_requerida_aplicada >= 0
            """,
            name=(
                "ck_inspeccion_hse_detalle_"
                "cantidad_requerida"
            ),
        ),
        CheckConstraint(
            """
            cantidad_actual IS NULL
            OR cantidad_actual >= 0
            """,
            name=(
                "ck_inspeccion_hse_detalle_"
                "cantidad_actual"
            ),
        ),
        CheckConstraint(
            """
            cantidad_reponer >= 0
            """,
            name=(
                "ck_inspeccion_hse_detalle_"
                "cantidad_reponer"
            ),
        ),
        CheckConstraint(
            """
            requiere_reposicion = false
            OR cantidad_reponer > 0
            """,
            name=(
                "ck_inspeccion_hse_detalle_"
                "reposicion"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    inspeccion_id: Mapped[int] = mapped_column(
        ForeignKey(
            "inspecciones_hse.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    checklist_item_id: Mapped[int] = mapped_column(
        ForeignKey(
            "checklist_hse_items.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    # -----------------------------------------------------
    # SNAPSHOT
    #
    # Aunque en el futuro se cree otra versión del
    # checklist, la inspección histórica conserva
    # exactamente qué se evaluó.
    # -----------------------------------------------------

    descripcion_snapshot: Mapped[
        str
    ] = mapped_column(
        Text,
        nullable=False,
    )

    tipo_control_snapshot: Mapped[
        str
    ] = mapped_column(
        String(30),
        nullable=False,
    )

    cantidad_requerida_aplicada: Mapped[
        Decimal | None
    ] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )

    # -----------------------------------------------------
    # RESULTADOS
    # -----------------------------------------------------

    cumple: Mapped[
        bool | None
    ] = mapped_column(
        Boolean,
        nullable=True,
    )

    cantidad_actual: Mapped[
        Decimal | None
    ] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )

    estado_item: Mapped[
        str | None
    ] = mapped_column(
        String(20),
        nullable=True,
    )

    fecha_vencimiento: Mapped[
        date | None
    ] = mapped_column(
        Date,
        nullable=True,
    )

    requiere_reposicion: Mapped[
        bool
    ] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    cantidad_reponer: Mapped[
        Decimal
    ] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
    )

    observacion: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    creado_en: Mapped[
        datetime
    ] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )