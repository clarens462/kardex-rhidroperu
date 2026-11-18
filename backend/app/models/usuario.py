from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.database.base import Base


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        UniqueConstraint('id', 'tenant_id', name='uq_usuarios_id_tenant'),
        UniqueConstraint('id', 'tenant_id', 'area_organizacional_id', name='uq_usuarios_id_tenant_area'),
        UniqueConstraint('identidad_id', 'tenant_id', name='uq_usuarios_identidad_tenant'),
        CheckConstraint('NOT identidad_vinculo_activo OR identidad_id IS NOT NULL',
                        name='ck_usuario_identidad_vinculo'),
        CheckConstraint('NOT identidad_control OR identidad_id IS NOT NULL', name='ck_usuario_identidad_control'),
        Index('uq_usuario_identidad_control', 'identidad_id', unique=True,
              postgresql_where=text('identidad_control')),
        CheckConstraint(
            (
                "rol IN ("
                "'ADMIN', "
                "'ALMACEN', "
                "'HSE', "
                "'CONTABILIDAD', "
                "'CONSULTA', "
                "'PROVEEDOR'"
                ")"
            ),
            name="ck_usuarios_rol_valido",
        ),
        CheckConstraint(
            (
                "("
                "rol = 'PROVEEDOR' "
                "AND proveedor_id IS NOT NULL"
                ") "
                "OR "
                "("
                "rol <> 'PROVEEDOR' "
                "AND proveedor_id IS NULL"
                ")"
            ),
            name="ck_usuarios_proveedor_consistencia",
        ),
        ForeignKeyConstraint(
            [
                "rol_id",
                "tenant_id",
            ],
            [
                "roles.id",
                "roles.tenant_id",
            ],
            name="fk_usuarios_rol_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "area_organizacional_id",
                "tenant_id",
            ],
            [
                "areas_organizacionales.id",
                "areas_organizacionales.tenant_id",
            ],
            name="fk_usuarios_area_tenant",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_usuarios_tenant_id",
            "tenant_id",
        ),
        Index(
            "ix_usuarios_area_organizacional_id",
            "area_organizacional_id",
        ),
        Index(
            "ix_usuarios_rol_id",
            "rol_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
    )

    # E1 is dormant: no change to V1 authentication or role resolution.
    identidad_id: Mapped[int | None] = mapped_column(
        ForeignKey('identidades_acceso.id', name='fk_usuario_identidad', ondelete='RESTRICT'),
        nullable=True)
    identidad_vinculo_activo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default='false')
    identidad_control: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default='false')

    nombre: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    email: Mapped[str | None] = mapped_column(
        String(150),
        unique=True,
        nullable=True,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    rol: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="CONSULTA",
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "tenants.id",
            name="fk_usuarios_tenant",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    area_organizacional_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    rol_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    proveedor_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "proveedores.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
        index=True,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    # Sesiones y contraseñas (e2f3a4b5c6d7): la versión viaja en el token; cambiarla cierra las sesiones abiertas.
    sesion_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default='0')
    debe_cambiar_clave: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default='false')
    intentos_fallidos: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default='0')
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    # Contraseña temporal (f3a4b5c6d7e8): abre una sola sesión antes de este instante; el primer ingreso la consume.
    clave_temporal_vence: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)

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
