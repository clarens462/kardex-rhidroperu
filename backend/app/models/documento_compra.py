from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ExpedienteCompra(Base):
    __tablename__ = "expedientes_compra"

    __table_args__ = (
        CheckConstraint(
            "estado_documental IN ("
            "'PENDIENTE', "
            "'ADJUNTA', "
            "'OBSERVADA', "
            "'VERIFICADA'"
            ")",
            name="ck_expedientes_compra_estado",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    movimiento_id: Mapped[int] = mapped_column(
        ForeignKey(
            "movimientos.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        unique=True,
        index=True,
    )

    estado_documental: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDIENTE",
        server_default="PENDIENTE",
        index=True,
    )

    motivo_pendiente: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    observacion_contabilidad: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    usuario_revision_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    fecha_revision: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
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


class DocumentoCompra(Base):
    __tablename__ = "documentos_compra"

    __table_args__ = (
        CheckConstraint(
            "tipo_documento IN ("
            "'FACTURA', "
            "'BOLETA', "
            "'GUIA_REMISION', "
            "'ORDEN_COMPRA', "
            "'COTIZACION', "
            "'NOTA_CREDITO', "
            "'NOTA_DEBITO', "
            "'COMPROBANTE_PAGO', "
            "'OTRO'"
            ")",
            name="ck_documentos_compra_tipo",
        ),
        UniqueConstraint(
            "expediente_compra_id",
            "tipo_documento",
            "version",
            name="uq_documentos_compra_tipo_version",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    expediente_compra_id: Mapped[int] = mapped_column(
        ForeignKey(
            "expedientes_compra.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    tipo_documento: Mapped[str] = mapped_column(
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
        String(100),
        nullable=False,
    )

    tamano_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    hash_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        index=True,
    )

    observacion: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    usuario_subida_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    fecha_subida: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )