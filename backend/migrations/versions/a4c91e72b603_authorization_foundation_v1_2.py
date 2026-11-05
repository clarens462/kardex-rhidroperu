"""authorization foundation v1.2

Revision ID: a4c91e72b603
Revises: f2a71c4d9e30
"""

from alembic import op
import sqlalchemy as sa


revision = "a4c91e72b603"
down_revision = "f2a71c4d9e30"
branch_labels = None
depends_on = None


PERMISSION_SEED = [{'codigo': 'activos.asignaciones.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'activos.cerrar_asignacion', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'activos.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'activos.historial.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'activos.inspecciones.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'activos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cargos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cargos.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cargos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'catalogos.almacenes.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'catalogos.productos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'catalogos.productos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'catalogos.proveedores.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'catalogos.proveedores.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'catalogos.unidades.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'catalogos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'checklists.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'checklists.items.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'checklists.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'compras.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'compras.simular', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'contabilidad.movimientos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'contabilidad.movimientos.evidencia.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'contabilidad.movimientos.evidencia.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'contabilidad.movimientos.saldos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'contabilidad.movimientos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.aprobar_pago', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.archivo.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.archivo.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.catalogos.proveedores.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.catalogos.proveedores.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.orden_compra.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.ordenes_compra.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.pago.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.pago.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'cotizaciones.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'detalles.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'documentos.archivo.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'entregas.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'historial.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inspecciones.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inspecciones.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventario.catalogos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventario.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventarios_fisicos.analizar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventarios_fisicos.cancelar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventarios_fisicos.cerrar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventarios_fisicos.cerrar.simular', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventarios_fisicos.conteos.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventarios_fisicos.iniciar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventarios_fisicos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'inventarios_fisicos.volver_conteo', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'items.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'maar.anular', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'maar.cerrar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'maar.evidencias.archivo.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'maar.evidencias.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'maar.evidencias.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'maar.seguimientos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'maar.seguimientos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'maar.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'matrices.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'matrices.detalles.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'matrices.detalles.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'matrices.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'matrices.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'movimientos.anular', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'movimientos.documentos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'movimientos.documentos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'movimientos.revision.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'movimientos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'negativos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'negativos.simular', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'ordenes_compra.aprobar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'ordenes_compra.enviar_aprobacion', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'ordenes_compra.enviar_proveedor', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'ordenes_compra.nueva_version', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'ordenes_compra.pagos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'ordenes_compra.pagos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'ordenes_compra.pdf.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'ordenes_compra.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'positivos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'positivos.simular', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'productos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'productos.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'productos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'proyectos.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'proyectos.estado.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'requerimientos.cotizaciones.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'requerimientos.cotizaciones.enviar_revision', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'requerimientos.cotizaciones.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'requerimientos.enviar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'requerimientos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'stock.minimo.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'stock.ver', 'origen': 'ARCHITECTURAL_TARGET'},
 {'codigo': 'tipos.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'tipos.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'tipos.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'trabajadores.crear', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'trabajadores.dotacion.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'trabajadores.editar', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'trabajadores.historial.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'trabajadores.ver', 'origen': 'LEGACY_DERIVED'},
 {'codigo': 'usuarios.estado.editar', 'origen': 'LEGACY_DERIVED'}]


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column(
            "id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "codigo",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "nombre",
            sa.String(length=150),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_tenants",
        ),
        sa.UniqueConstraint(
            "codigo",
            name="uq_tenants_codigo",
        ),
    )

    op.create_table(
        "instalaciones",
        sa.Column(
            "id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "codigo",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "nombre",
            sa.String(length=150),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_instalaciones_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_instalaciones",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "codigo",
            name="uq_instalaciones_tenant_codigo",
        ),
    )

    op.create_index(
        "ix_instalaciones_tenant_id",
        "instalaciones",
        ["tenant_id"],
        unique=False,
    )

    op.create_table(
        "areas_organizacionales",
        sa.Column(
            "id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "codigo",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "nombre",
            sa.String(length=150),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_areas_organizacionales_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_areas_organizacionales",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "codigo",
            name="uq_areas_organizacionales_tenant_codigo",
        ),
        sa.UniqueConstraint(
            "id",
            "tenant_id",
            name="uq_areas_organizacionales_id_tenant",
        ),
    )

    op.create_index(
        "ix_areas_organizacionales_tenant_id",
        "areas_organizacionales",
        ["tenant_id"],
        unique=False,
    )

    op.create_table(
        "roles",
        sa.Column(
            "id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "codigo",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "nombre",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "es_sistema",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_roles_tenant",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_roles",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "codigo",
            name="uq_roles_tenant_codigo",
        ),
        sa.UniqueConstraint(
            "id",
            "tenant_id",
            name="uq_roles_id_tenant",
        ),
    )

    op.create_index(
        "ix_roles_tenant_id",
        "roles",
        ["tenant_id"],
        unique=False,
    )

    op.create_table(
        "permisos",
        sa.Column(
            "id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "codigo",
            sa.String(length=160),
            nullable=False,
        ),
        sa.Column(
            "descripcion",
            sa.String(length=255),
            nullable=True,
        ),
        sa.Column(
            "origen",
            sa.String(length=30),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            (
                "origen IN ("
                "'LEGACY_DERIVED',"
                "'ARCHITECTURAL_TARGET',"
                "'SYSTEM_DEFINED'"
                ")"
            ),
            name="ck_permisos_origen",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_permisos",
        ),
        sa.UniqueConstraint(
            "codigo",
            name="uq_permisos_codigo",
        ),
    )

    op.create_table(
        "permiso_tipos_alcance",
        sa.Column(
            "permiso_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "tipo_recurso",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["permiso_id"],
            ["permisos.id"],
            name="fk_permiso_tipos_alcance_permiso",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "permiso_id",
            "tipo_recurso",
            name="pk_permiso_tipos_alcance",
        ),
    )

    op.create_table(
        "asignaciones_permiso",
        sa.Column(
            "id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "permiso_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "rol_id",
            sa.BigInteger(),
            nullable=True,
        ),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "otorgado_por_usuario_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "scope_mode",
            sa.String(length=20),
            nullable=False,
        ),
        sa.CheckConstraint(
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
        sa.CheckConstraint(
            "scope_mode IN ('GLOBAL','RESTRICTED')",
            name="ck_asignaciones_permiso_scope_mode",
        ),
        sa.ForeignKeyConstraint(
            ["permiso_id"],
            ["permisos.id"],
            name="fk_asignaciones_permiso_permiso",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["rol_id"],
            ["roles.id"],
            name="fk_asignaciones_permiso_rol",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
            name="fk_asignaciones_permiso_usuario",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["otorgado_por_usuario_id"],
            ["usuarios.id"],
            name="fk_asignaciones_permiso_otorgado_por",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_asignaciones_permiso",
        ),
        sa.UniqueConstraint(
            "id",
            "permiso_id",
            name="uq_asignaciones_permiso_id_permiso",
        ),
    )

    op.create_index(
        "uq_asignaciones_permiso_rol_permiso",
        "asignaciones_permiso",
        [
            "rol_id",
            "permiso_id",
        ],
        unique=True,
        postgresql_where=sa.text(
            "rol_id IS NOT NULL"
        ),
    )

    op.create_index(
        "uq_asignaciones_permiso_usuario_permiso",
        "asignaciones_permiso",
        [
            "usuario_id",
            "permiso_id",
        ],
        unique=True,
        postgresql_where=sa.text(
            "usuario_id IS NOT NULL"
        ),
    )

    op.create_index(
        "ix_asignaciones_permiso_permiso_id",
        "asignaciones_permiso",
        ["permiso_id"],
        unique=False,
    )

    op.create_table(
        "alcances_permiso",
        sa.Column(
            "id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "asignacion_permiso_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "permiso_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "tipo_recurso",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "recurso_clave",
            sa.String(length=128),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["asignacion_permiso_id"],
            ["asignaciones_permiso.id"],
            name="fk_alcances_permiso_asignacion",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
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
        sa.ForeignKeyConstraint(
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
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_alcances_permiso",
        ),
        sa.UniqueConstraint(
            "asignacion_permiso_id",
            "tipo_recurso",
            "recurso_clave",
            name=(
                "uq_alcances_permiso_"
                "asignacion_tipo_recurso"
            ),
        ),
    )

    op.create_index(
        (
            "ix_alcances_permiso_"
            "tipo_recurso_recurso_clave"
        ),
        "alcances_permiso",
        [
            "tipo_recurso",
            "recurso_clave",
        ],
        unique=False,
    )

    op.create_table(
        "modulos",
        sa.Column(
            "id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "codigo",
            sa.String(length=60),
            nullable=False,
        ),
        sa.Column(
            "nombre",
            sa.String(length=120),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name="pk_modulos",
        ),
        sa.UniqueConstraint(
            "codigo",
            name="uq_modulos_codigo",
        ),
    )

    op.create_table(
        "tenant_modulos",
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "modulo_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "habilitado",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_tenant_modulos_tenant",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["modulo_id"],
            ["modulos.id"],
            name="fk_tenant_modulos_modulo",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "modulo_id",
            name="pk_tenant_modulos",
        ),
    )

    op.create_index(
        "ix_tenant_modulos_tenant_id_habilitado",
        "tenant_modulos",
        [
            "tenant_id",
            "habilitado",
        ],
        unique=False,
    )

    op.add_column(
        "usuarios",
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            nullable=True,
        ),
    )

    op.add_column(
        "usuarios",
        sa.Column(
            "area_organizacional_id",
            sa.BigInteger(),
            nullable=True,
        ),
    )

    op.add_column(
        "usuarios",
        sa.Column(
            "rol_id",
            sa.BigInteger(),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_usuarios_tenant",
        "usuarios",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_foreign_key(
        "fk_usuarios_rol_tenant",
        "usuarios",
        "roles",
        [
            "rol_id",
            "tenant_id",
        ],
        [
            "id",
            "tenant_id",
        ],
        ondelete="RESTRICT",
    )

    op.create_foreign_key(
        "fk_usuarios_area_tenant",
        "usuarios",
        "areas_organizacionales",
        [
            "area_organizacional_id",
            "tenant_id",
        ],
        [
            "id",
            "tenant_id",
        ],
        ondelete="RESTRICT",
    )

    op.create_index(
        "ix_usuarios_tenant_id",
        "usuarios",
        ["tenant_id"],
        unique=False,
    )

    op.create_index(
        "ix_usuarios_area_organizacional_id",
        "usuarios",
        ["area_organizacional_id"],
        unique=False,
    )

    op.create_index(
        "ix_usuarios_rol_id",
        "usuarios",
        ["rol_id"],
        unique=False,
    )

    permisos_table = sa.table(
        "permisos",
        sa.column(
            "codigo",
            sa.String(length=160),
        ),
        sa.column(
            "origen",
            sa.String(length=30),
        ),
    )

    op.bulk_insert(
        permisos_table,
        PERMISSION_SEED,
    )

    op.execute(
        sa.text(
            """
            INSERT INTO permiso_tipos_alcance
                (
                    permiso_id,
                    tipo_recurso
                )
            SELECT
                id,
                'almacen'
            FROM permisos
            WHERE codigo = 'stock.ver'
            """
        )
    )


def downgrade() -> None:
    op.drop_index(
        "ix_usuarios_rol_id",
        table_name="usuarios",
    )

    op.drop_index(
        "ix_usuarios_area_organizacional_id",
        table_name="usuarios",
    )

    op.drop_index(
        "ix_usuarios_tenant_id",
        table_name="usuarios",
    )

    op.drop_constraint(
        "fk_usuarios_area_tenant",
        "usuarios",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_usuarios_rol_tenant",
        "usuarios",
        type_="foreignkey",
    )

    op.drop_constraint(
        "fk_usuarios_tenant",
        "usuarios",
        type_="foreignkey",
    )

    op.drop_column(
        "usuarios",
        "rol_id",
    )

    op.drop_column(
        "usuarios",
        "area_organizacional_id",
    )

    op.drop_column(
        "usuarios",
        "tenant_id",
    )

    op.drop_index(
        "ix_tenant_modulos_tenant_id_habilitado",
        table_name="tenant_modulos",
    )

    op.drop_table(
        "tenant_modulos",
    )

    op.drop_table(
        "modulos",
    )

    op.drop_index(
        (
            "ix_alcances_permiso_"
            "tipo_recurso_recurso_clave"
        ),
        table_name="alcances_permiso",
    )

    op.drop_table(
        "alcances_permiso",
    )

    op.drop_index(
        "ix_asignaciones_permiso_permiso_id",
        table_name="asignaciones_permiso",
    )

    op.drop_index(
        "uq_asignaciones_permiso_usuario_permiso",
        table_name="asignaciones_permiso",
    )

    op.drop_index(
        "uq_asignaciones_permiso_rol_permiso",
        table_name="asignaciones_permiso",
    )

    op.drop_table(
        "asignaciones_permiso",
    )

    op.drop_table(
        "permiso_tipos_alcance",
    )

    op.drop_table(
        "permisos",
    )

    op.drop_index(
        "ix_roles_tenant_id",
        table_name="roles",
    )

    op.drop_table(
        "roles",
    )

    op.drop_index(
        "ix_areas_organizacionales_tenant_id",
        table_name="areas_organizacionales",
    )

    op.drop_table(
        "areas_organizacionales",
    )

    op.drop_index(
        "ix_instalaciones_tenant_id",
        table_name="instalaciones",
    )

    op.drop_table(
        "instalaciones",
    )

    op.drop_table(
        "tenants",
    )
