from datetime import datetime

from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Producto(Base):
    __tablename__ = "productos"
    __table_args__ = (Index('uq_productos_tenant_codigo','tenant_id','codigo',unique=True),
        CheckConstraint('(peso_bruto_unitario IS NULL) = (unidad_peso_bruto IS NULL)', name='ck_productos_peso_bruto_completo'),
        CheckConstraint("peso_bruto_unitario IS NULL OR (peso_bruto_unitario > 0 AND unidad_peso_bruto IN ('KGM','TNE'))", name='ck_productos_peso_bruto_valor'))

    tenant_id: Mapped[int] = mapped_column(BigInteger, ForeignKey('tenants.id',name='fk_productos_tenant',ondelete='RESTRICT'), nullable=False,index=True,
        server_default=text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint"))

    id: Mapped[int] = mapped_column(primary_key=True)

    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    descripcion: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )

    marca: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    unidad: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # UAT-005: gross weight per stock unit for the GRE (KGM or TNE). NULL = unknown; never inferred from the name or the unit.
    peso_bruto_unitario: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    unidad_peso_bruto: Mapped[str | None] = mapped_column(String(3), nullable=True)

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
