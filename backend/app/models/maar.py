from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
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


# =========================================================
# MAAR
# =========================================================


class MAAR(Base):
    __tablename__ = "maar_reportes"

    __table_args__ = (
        UniqueConstraint(
            "codigo",
            name="uq_maar_reportes_codigo",
        ),
        CheckConstraint(
            """
            tipo_hallazgo IN (
                'ACTO_INSEGURO',
                'CONDICION_INSEGURA',
                'ACTO_Y_CONDICION',
                'OBSERVACION_POSITIVA',
                'OTRO'
            )
            """,
            name="ck_maar_tipo_hallazgo",
        ),
        CheckConstraint(
            """
            nivel_riesgo IN (
                'BAJO',
                'MEDIO',
                'ALTO',
                'CRITICO'
            )
            """,
            name="ck_maar_nivel_riesgo",
        ),
        CheckConstraint(
            """
            estado IN (
                'ABIERTO',
                'EN_SEGUIMIENTO',
                'CERRADO',
                'ANULADO'
            )
            """,
            name="ck_maar_estado",
        ),
        CheckConstraint(
            """
            fecha_compromiso IS NULL
            OR fecha_compromiso >= fecha
            """,
            name="ck_maar_fecha_compromiso",
        ),
        CheckConstraint(
            """
            fecha_cierre IS NULL
            OR fecha_cierre >= fecha
            """,
            name="ck_maar_fecha_cierre",
        ),
        CheckConstraint(
            """
            estado != 'CERRADO'
            OR fecha_cierre IS NOT NULL
            """,
            name="ck_maar_cerrado_con_fecha",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    # Se genera luego del flush:
    # MAAR-00000001
    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    fecha: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    # =====================================================
    # CONTEXTO
    # =====================================================

    proyecto_id: Mapped[int] = mapped_column(
        ForeignKey(
            "proyectos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    # =====================================================
    # TRABAJADOR OBSERVADO
    #
    # Puede quedar NULL para una condición insegura
    # donde no existe una persona observada.
    # =====================================================

    trabajador_observado_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "trabajadores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    trabajador_nombre_snapshot: Mapped[
        str | None
    ] = mapped_column(
        String(200),
        nullable=True,
    )

    cargo_snapshot: Mapped[
        str | None
    ] = mapped_column(
        String(150),
        nullable=True,
    )

    # =====================================================
    # SUPERVISOR
    # =====================================================

    supervisor_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "trabajadores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    supervisor_nombre_snapshot: Mapped[
        str | None
    ] = mapped_column(
        String(200),
        nullable=True,
    )

    # =====================================================
    # HALLAZGO
    # =====================================================

    tipo_hallazgo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    nivel_riesgo: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    descripcion_hallazgo: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    ubicacion: Mapped[
        str | None
    ] = mapped_column(
        String(250),
        nullable=True,
    )

    # =====================================================
    # ACCIONES
    # =====================================================

    accion_inmediata: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    accion_correctiva: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    responsable_accion_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "trabajadores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    responsable_nombre_snapshot: Mapped[
        str | None
    ] = mapped_column(
        String(200),
        nullable=True,
    )

    fecha_compromiso: Mapped[
        date | None
    ] = mapped_column(
        Date,
        nullable=True,
        index=True,
    )

    # =====================================================
    # ESTADO / CIERRE
    # =====================================================

    estado: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="ABIERTO",
        server_default="ABIERTO",
        index=True,
    )

    fecha_cierre: Mapped[
        date | None
    ] = mapped_column(
        Date,
        nullable=True,
        index=True,
    )

    resultado_cierre: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    motivo_anulacion: Mapped[
        str | None
    ] = mapped_column(
        Text,
        nullable=True,
    )

    # =====================================================
    # AUDITORÍA FUNCIONAL
    # =====================================================

    usuario_creador_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    usuario_cierre_id: Mapped[
        int | None
    ] = mapped_column(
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

    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# =========================================================
# SEGUIMIENTOS
# =========================================================


class MAARSeguimiento(Base):
    __tablename__ = "maar_seguimientos"

    __table_args__ = (
        CheckConstraint(
            """
            tipo IN (
                'SEGUIMIENTO',
                'CORRECCION',
                'VERIFICACION',
                'CIERRE'
            )
            """,
            name="ck_maar_seguimiento_tipo",
        ),
        CheckConstraint(
            """
            porcentaje_avance IS NULL
            OR (
                porcentaje_avance >= 0
                AND porcentaje_avance <= 100
            )
            """,
            name="ck_maar_seguimiento_avance",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    maar_id: Mapped[int] = mapped_column(
        ForeignKey(
            "maar_reportes.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    fecha: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )

    tipo: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="SEGUIMIENTO",
        server_default="SEGUIMIENTO",
        index=True,
    )

    comentario: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    porcentaje_avance: Mapped[
        int | None
    ] = mapped_column(
        Integer,
        nullable=True,
    )

    responsable_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "trabajadores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    responsable_nombre_snapshot: Mapped[
        str | None
    ] = mapped_column(
        String(200),
        nullable=True,
    )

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

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


# =========================================================
# EVIDENCIAS
#
# El archivo físico NO va en PostgreSQL.
# Aquí solo se almacena metadata + hash.
# =========================================================


class MAAREvidencia(Base):
    __tablename__ = "maar_evidencias"

    __table_args__ = (
        CheckConstraint(
            """
            tipo_evidencia IN (
                'APERTURA',
                'SEGUIMIENTO',
                'CIERRE'
            )
            """,
            name="ck_maar_evidencia_tipo",
        ),
        CheckConstraint(
            "tamano_bytes > 0",
            name="ck_maar_evidencia_tamano",
        ),
        UniqueConstraint(
            "maar_id",
            "sha256",
            name="uq_maar_evidencia_hash",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    maar_id: Mapped[int] = mapped_column(
        ForeignKey(
            "maar_reportes.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    seguimiento_id: Mapped[
        int | None
    ] = mapped_column(
        ForeignKey(
            "maar_seguimientos.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    tipo_evidencia: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True,
    )

    nombre_original: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    nombre_guardado: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    ruta_relativa: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    mime_type: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    tamano_bytes: Mapped[int] = mapped_column(
        nullable=False,
    )

    sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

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

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )