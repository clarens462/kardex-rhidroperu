from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Proveedor(Base):
    __tablename__ = "proveedores"
    __table_args__ = (Index('uq_proveedores_tenant_razon_social','tenant_id','razon_social',unique=True),
                      Index('uq_proveedores_tenant_ruc','tenant_id','ruc',unique=True),
                      UniqueConstraint('tenant_id','id',name='uq_proveedores_tenant_id'))

    tenant_id: Mapped[int] = mapped_column(BigInteger,ForeignKey('tenants.id',name='fk_proveedores_tenant',ondelete='RESTRICT'),nullable=False,index=True,
        server_default=text("NULLIF(current_setting('kardex.tenant_id',true),'')::bigint"))

    id: Mapped[int] = mapped_column(primary_key=True)

    razon_social: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    ruc: Mapped[str | None] = mapped_column(
        String(11),
        nullable=True,
    )
    detalle_oferta: Mapped[str | None] = mapped_column(Text, nullable=True)

    estado: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVO",
        server_default="ACTIVO",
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


class ProveedorCategoriaOferta(Base):
    __tablename__ = 'proveedores_oferta_categorias'
    __table_args__ = (
        ForeignKeyConstraint(['tenant_id','proveedor_id'], ['proveedores.tenant_id','proveedores.id'], name='fk_proveedor_oferta_owner', ondelete='CASCADE'),
        CheckConstraint("categoria IN ('EPP','HERRAMIENTAS','REPUESTOS','ELECTRICOS','CONSTRUCCION','MANTENIMIENTO','TRANSPORTE','OTROS')", name='ck_proveedor_oferta_categoria'),
    )
    tenant_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    proveedor_id: Mapped[int] = mapped_column(primary_key=True)
    categoria: Mapped[str] = mapped_column(String(30), primary_key=True)
