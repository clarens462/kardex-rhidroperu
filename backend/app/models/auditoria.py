from datetime import datetime

from sqlalchemy import (
    DateTime,
    BigInteger,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.database.base import Base


class Auditoria(Base):
    __tablename__ = "auditoria"

    tenant_id: Mapped[int] = mapped_column(BigInteger,ForeignKey('tenants.id',name='fk_auditoria_tenant',ondelete='RESTRICT'),nullable=False,index=True,
        server_default=text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint"))

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    accion: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
        index=True,
    )

    entidad: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
        index=True,
    )

    entidad_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    detalle: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
