from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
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
# ARCHIVO / EJECUCION DE IMPORTACION
# =========================================================


class ImportacionArchivo(Base):
    __tablename__ = "importaciones_archivo"

    __table_args__ = (
        CheckConstraint(
            """
            fuente IN (
                'KARDEX',
                'EPP',
                'MAAR'
            )
            """,
            name="ck_importacion_fuente",
        ),
        CheckConstraint(
            """
            modo IN (
                'INICIAL',
                'INCREMENTAL'
            )
            """,
            name="ck_importacion_modo",
        ),
        CheckConstraint(
            """
            estado IN (
                'INICIADA',
                'COMPLETADA',
                'CON_INCIDENCIAS',
                'FALLIDA'
            )
            """,
            name="ck_importacion_estado",
        ),
        CheckConstraint(
            """
            registros_leidos >= 0
            AND registros_nuevos >= 0
            AND registros_existentes >= 0
            AND registros_actualizados >= 0
            AND total_incidencias >= 0
            """,
            name="ck_importacion_conteos",
        ),
        CheckConstraint(
        "tamano_bytes > 0",
        name="ck_importacion_tamano",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    fuente: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    nombre_archivo: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    tamano_bytes: Mapped[int] = mapped_column(
        nullable=False,
    )

    modo: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    estado: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="INICIADA",
        server_default="INICIADA",
        index=True,
    )

    registros_leidos: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    registros_nuevos: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    registros_existentes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    registros_actualizados: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    total_incidencias: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    iniciado_en: Mapped[datetime] = mapped_column(
        nullable=False,
        server_default=func.now(),
    )

    finalizado_en: Mapped[
        datetime | None
    ] = mapped_column(
        nullable=True,
    )

    detalle: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )


# =========================================================
# REFERENCIA HISTORICA
#
# Permite reconocer un registro aunque llegue
# posteriormente en otro snapshot Excel.
#
# Ejemplos:
#
# KARDEX / MOVIMIENTO / ...
# EPP    / ENTREGA    / E000063
# MAAR   / MAAR       / MAAR-000001
# =========================================================


class ImportacionReferencia(Base):
    __tablename__ = "importacion_referencias"

    __table_args__ = (
        CheckConstraint(
            """
            fuente IN (
                'KARDEX',
                'EPP',
                'MAAR'
            )
            """,
            name="ck_importacion_ref_fuente",
        ),
        UniqueConstraint(
            "fuente",
            "entidad",
            "legacy_id",
            name="uq_importacion_referencia",
        ),
        Index(
            "ix_importacion_ref_destino",
            "tabla_destino",
            "destino_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    fuente: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    entidad: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    legacy_id: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
    )

    tabla_destino: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    destino_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Hash del contenido normalizado del registro.
    #
    # Si en un Excel futuro aparece el mismo legacy_id
    # pero con información diferente, NO actualizamos
    # silenciosamente: generamos una incidencia.
    hash_datos: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    importacion_origen_id: Mapped[int] = mapped_column(
        ForeignKey(
            "importaciones_archivo.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    ultima_importacion_id: Mapped[int] = mapped_column(
        ForeignKey(
            "importaciones_archivo.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        nullable=False,
        server_default=func.now(),
    )

    actualizado_en: Mapped[datetime] = mapped_column(
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


# =========================================================
# INCIDENCIAS DE IMPORTACION
# =========================================================


class ImportacionIncidencia(Base):
    __tablename__ = "importacion_incidencias"

    __table_args__ = (
        CheckConstraint(
            """
            fuente IN (
                'KARDEX',
                'EPP',
                'MAAR'
            )
            """,
            name="ck_importacion_incidencia_fuente",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    importacion_id: Mapped[int] = mapped_column(
        ForeignKey(
            "importaciones_archivo.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    fuente: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    entidad: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    legacy_id: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
        index=True,
    )

    tipo: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        index=True,
    )

    detalle: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    resuelta: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
        index=True,
    )

    resolucion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    creado_en: Mapped[datetime] = mapped_column(
        nullable=False,
        server_default=func.now(),
    )

    actualizado_en: Mapped[datetime] = mapped_column(
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )