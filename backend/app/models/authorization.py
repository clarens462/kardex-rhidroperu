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
    PrimaryKeyConstraint,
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


class Tenant(Base):
    __tablename__ = "tenants"

    __table_args__ = (
        UniqueConstraint(
            "codigo",
            name="uq_tenants_codigo",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    nombre: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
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


class Instalacion(Base):
    __tablename__ = "instalaciones"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "codigo",
            name="uq_instalaciones_tenant_codigo",
        ),
        Index(
            "ix_instalaciones_tenant_id",
            "tenant_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "tenants.id",
            name="fk_instalaciones_tenant",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    nombre: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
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


class AreaOrganizacional(Base):
    __tablename__ = "areas_organizacionales"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "codigo",
            name="uq_areas_organizacionales_tenant_codigo",
        ),
        UniqueConstraint(
            "id",
            "tenant_id",
            name="uq_areas_organizacionales_id_tenant",
        ),
        Index(
            "ix_areas_organizacionales_tenant_id",
            "tenant_id",
        ),
        # UAT-010: las FK compuestas con la organización (superior y responsable) y la guarda de ciclos viven en la base
        # (c0d1e2f3a4b5). No se declaran aquí para no alterar el grafo de fronteras de proyecto_scope.
        CheckConstraint("area_superior_id IS NULL OR area_superior_id <> id", name="ck_areas_org_superior_distinta"),
        Index("ix_areas_org_area_superior_id", "area_superior_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "tenants.id",
            name="fk_areas_organizacionales_tenant",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    nombre: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    # UAT-010: datos organizacionales opcionales. Ninguno otorga permisos.
    descripcion: Mapped[str | None] = mapped_column(String(500), nullable=True)
    area_superior_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    responsable_trabajador_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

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


class Rol(Base):
    __tablename__ = "roles"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "codigo",
            name="uq_roles_tenant_codigo",
        ),
        UniqueConstraint(
            "id",
            "tenant_id",
            name="uq_roles_id_tenant",
        ),
        Index(
            "ix_roles_tenant_id",
            "tenant_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "tenants.id",
            name="fk_roles_tenant",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    codigo: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    nombre: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    es_sistema: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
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


class Permiso(Base):
    __tablename__ = "permisos"

    __table_args__ = (
        UniqueConstraint(
            "codigo",
            name="uq_permisos_codigo",
        ),
        CheckConstraint(
            (
                "origen IN ("
                "'LEGACY_DERIVED', "
                "'ARCHITECTURAL_TARGET', "
                "'SYSTEM_DEFINED'"
                ")"
            ),
            name="ck_permisos_origen",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    codigo: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
    )

    descripcion: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    origen: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class PermisoTipoAlcance(Base):
    __tablename__ = "permiso_tipos_alcance"

    __table_args__ = (
        PrimaryKeyConstraint(
            "permiso_id",
            "tipo_recurso",
            name="pk_permiso_tipos_alcance",
        ),
    )

    permiso_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "permisos.id",
            name="fk_permiso_tipos_alcance_permiso",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    tipo_recurso: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class AsignacionPermiso(Base):
    __tablename__ = "asignaciones_permiso"

    __table_args__ = (
        CheckConstraint(
            (
                "("
                "rol_id IS NOT NULL "
                "AND usuario_id IS NULL"
                ") "
                "OR "
                "("
                "rol_id IS NULL "
                "AND usuario_id IS NOT NULL"
                ")"
            ),
            name="ck_asignaciones_permiso_principal",
        ),
        CheckConstraint(
            "scope_mode IN ('GLOBAL','RESTRICTED')",
            name="ck_asignaciones_permiso_scope_mode",
        ),
        UniqueConstraint(
            "id",
            "permiso_id",
            name="uq_asignaciones_permiso_id_permiso",
        ),
        Index(
            "uq_asignaciones_permiso_rol_permiso",
            "rol_id",
            "permiso_id",
            unique=True,
            postgresql_where=text(
                "rol_id IS NOT NULL"
            ),
        ),
        Index(
            "uq_asignaciones_permiso_usuario_permiso",
            "usuario_id",
            "permiso_id",
            unique=True,
            postgresql_where=text(
                "usuario_id IS NOT NULL"
            ),
        ),
        Index(
            "ix_asignaciones_permiso_permiso_id",
            "permiso_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    permiso_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "permisos.id",
            name="fk_asignaciones_permiso_permiso",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    rol_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "roles.id",
            name="fk_asignaciones_permiso_rol",
            ondelete="CASCADE",
        ),
        nullable=True,
    )

    usuario_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "usuarios.id",
            name="fk_asignaciones_permiso_usuario",
            ondelete="CASCADE",
        ),
        nullable=True,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    otorgado_por_usuario_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "usuarios.id",
            name="fk_asignaciones_permiso_otorgado_por",
            ondelete="SET NULL",
        ),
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

    scope_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )


class AlcancePermiso(Base):
    __tablename__ = "alcances_permiso"

    __table_args__ = (
        ForeignKeyConstraint(
            [
                "asignacion_permiso_id",
                "permiso_id",
            ],
            [
                "asignaciones_permiso.id",
                "asignaciones_permiso.permiso_id",
            ],
            name="fk_alcances_permiso_asignacion_permiso",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            [
                "permiso_id",
                "tipo_recurso",
            ],
            [
                "permiso_tipos_alcance.permiso_id",
                "permiso_tipos_alcance.tipo_recurso",
            ],
            name="fk_alcances_permiso_tipo",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "asignacion_permiso_id",
            "tipo_recurso",
            "recurso_clave",
            name=(
                "uq_alcances_permiso_"
                "asignacion_tipo_recurso"
            ),
        ),
        Index(
            (
                "ix_alcances_permiso_"
                "tipo_recurso_recurso_clave"
            ),
            "tipo_recurso",
            "recurso_clave",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    asignacion_permiso_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "asignaciones_permiso.id",
            name="fk_alcances_permiso_asignacion",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    permiso_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    tipo_recurso: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    recurso_clave: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class Modulo(Base):
    __tablename__ = "modulos"

    __table_args__ = (
        UniqueConstraint(
            "codigo",
            name="uq_modulos_codigo",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
    )

    codigo: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
    )

    nombre: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    activo: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class TenantModulo(Base):
    __tablename__ = "tenant_modulos"

    __table_args__ = (
        PrimaryKeyConstraint(
            "tenant_id",
            "modulo_id",
            name="pk_tenant_modulos",
        ),
        Index(
            "ix_tenant_modulos_tenant_id_habilitado",
            "tenant_id",
            "habilitado",
        ),
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "tenants.id",
            name="fk_tenant_modulos_tenant",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    modulo_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "modulos.id",
            name="fk_tenant_modulos_modulo",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    habilitado: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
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
