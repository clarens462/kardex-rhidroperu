"""inventario fisico y operaciones pendientes

Revision ID: f4c2a91d7e6b
Revises: e63b05b9949a
Create Date: 2026-09-19
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "f4c2a91d7e6b"
down_revision: str | None = "e63b05b9949a"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inventarios_fisicos",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "codigo",
            sa.String(length=30),
            nullable=False,
        ),
        sa.Column(
            "almacen_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "estado",
            sa.String(length=20),
            server_default="BORRADOR",
            nullable=False,
        ),
        sa.Column(
            "creado_por_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "iniciado_por_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "cerrado_por_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "iniciado_en",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "cerrado_en",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "movimiento_ajuste_positivo_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "movimiento_ajuste_negativo_id",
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
        sa.CheckConstraint(
            (
                "estado IN ("
                "'BORRADOR', "
                "'EN_CONTEO', "
                "'EN_REVISION', "
                "'CERRADO', "
                "'CANCELADO'"
                ")"
            ),
            name="ck_inventarios_fisicos_estado",
        ),
        sa.ForeignKeyConstraint(
            ["almacen_id"],
            ["almacenes.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["creado_por_id"],
            ["usuarios.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["iniciado_por_id"],
            ["usuarios.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cerrado_por_id"],
            ["usuarios.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_ajuste_positivo_id"],
            ["movimientos.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_ajuste_negativo_id"],
            ["movimientos.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "codigo",
            name="uq_inventarios_fisicos_codigo",
        ),
        sa.UniqueConstraint(
            "movimiento_ajuste_positivo_id",
            name="uq_invfis_mov_ajuste_positivo",
        ),
        sa.UniqueConstraint(
            "movimiento_ajuste_negativo_id",
            name="uq_invfis_mov_ajuste_negativo",
        ),
    )

    op.create_index(
        "ix_inventarios_fisicos_codigo",
        "inventarios_fisicos",
        ["codigo"],
        unique=False,
    )

    op.create_index(
        "ix_inventarios_fisicos_almacen_id",
        "inventarios_fisicos",
        ["almacen_id"],
        unique=False,
    )

    op.create_index(
        "ix_inventarios_fisicos_estado",
        "inventarios_fisicos",
        ["estado"],
        unique=False,
    )

    op.create_index(
        "uq_invfis_activo_almacen",
        "inventarios_fisicos",
        ["almacen_id"],
        unique=True,
        postgresql_where=sa.text(
            "estado IN ('EN_CONTEO', 'EN_REVISION')"
        ),
    )

    op.create_table(
        "inventario_fisico_detalles",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "inventario_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "producto_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "codigo_snapshot",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "descripcion_snapshot",
            sa.String(length=300),
            nullable=False,
        ),
        sa.Column(
            "marca_snapshot",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "unidad_snapshot",
            sa.String(length=30),
            nullable=False,
        ),
        sa.Column(
            "stock_sistema",
            sa.Numeric(18, 4),
            nullable=False,
        ),
        sa.Column(
            "conteo_fisico",
            sa.Numeric(18, 4),
            nullable=True,
        ),
        sa.Column(
            "diferencia",
            sa.Numeric(18, 4),
            nullable=True,
        ),
        sa.Column(
            "resultado",
            sa.String(length=25),
            server_default="PENDIENTE",
            nullable=False,
        ),
        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "contado_por_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "contado_en",
            sa.DateTime(timezone=True),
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
        sa.CheckConstraint(
            "stock_sistema >= 0",
            name="ck_invfis_detalle_stock_sistema",
        ),
        sa.CheckConstraint(
            (
                "conteo_fisico IS NULL "
                "OR conteo_fisico >= 0"
            ),
            name="ck_invfis_detalle_conteo_fisico",
        ),
        sa.CheckConstraint(
            (
                "resultado IN ("
                "'PENDIENTE', "
                "'SIN_CAMBIO', "
                "'AJUSTE_POSITIVO', "
                "'AJUSTE_NEGATIVO'"
                ")"
            ),
            name="ck_invfis_detalle_resultado",
        ),
        sa.ForeignKeyConstraint(
            ["inventario_id"],
            ["inventarios_fisicos.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["contado_por_id"],
            ["usuarios.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "inventario_id",
            "producto_id",
            name="uq_invfis_detalle_inventario_producto",
        ),
    )

    op.create_index(
        "ix_invfis_detalle_inventario_id",
        "inventario_fisico_detalles",
        ["inventario_id"],
        unique=False,
    )

    op.create_index(
        "ix_invfis_detalle_producto_id",
        "inventario_fisico_detalles",
        ["producto_id"],
        unique=False,
    )

    op.create_index(
        "ix_invfis_detalle_resultado",
        "inventario_fisico_detalles",
        ["resultado"],
        unique=False,
    )

    op.create_table(
        "operaciones_pendientes_inventario",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "inventario_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "almacen_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "tipo",
            sa.String(length=20),
            nullable=False,
        ),
        sa.Column(
            "estado",
            sa.String(length=20),
            server_default="PENDIENTE",
            nullable=False,
        ),
        sa.Column(
            "fecha",
            sa.Date(),
            nullable=False,
        ),
        sa.Column(
            "proveedor_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "proyecto_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "tipo_documento",
            sa.String(length=30),
            nullable=True,
        ),
        sa.Column(
            "numero_documento",
            sa.String(length=60),
            nullable=True,
        ),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "payload",
            postgresql.JSONB(
                astext_type=sa.Text(),
            ),
            nullable=False,
        ),
        sa.Column(
            "movimiento_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "intentos",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "error_detalle",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "aplicado_en",
            sa.DateTime(timezone=True),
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
        sa.CheckConstraint(
            (
                "tipo IN ("
                "'COMPRA', "
                "'ENTREGA', "
                "'DEVOLUCION'"
                ")"
            ),
            name="ck_op_pend_inv_tipo",
        ),
        sa.CheckConstraint(
            (
                "estado IN ("
                "'PENDIENTE', "
                "'APLICANDO', "
                "'APLICADO', "
                "'ERROR', "
                "'CANCELADO'"
                ")"
            ),
            name="ck_op_pend_inv_estado",
        ),
        sa.CheckConstraint(
            "intentos >= 0",
            name="ck_op_pend_inv_intentos",
        ),
        sa.ForeignKeyConstraint(
            ["inventario_id"],
            ["inventarios_fisicos.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["almacen_id"],
            ["almacenes.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["proveedor_id"],
            ["proveedores.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["proyecto_id"],
            ["proyectos.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_id"],
            ["movimientos.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "movimiento_id",
            name="uq_op_pend_inv_movimiento",
        ),
    )

    op.create_index(
        "ix_op_pend_inv_inventario_id",
        "operaciones_pendientes_inventario",
        ["inventario_id"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_almacen_id",
        "operaciones_pendientes_inventario",
        ["almacen_id"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_tipo",
        "operaciones_pendientes_inventario",
        ["tipo"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_estado",
        "operaciones_pendientes_inventario",
        ["estado"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_fecha",
        "operaciones_pendientes_inventario",
        ["fecha"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_numero_documento",
        "operaciones_pendientes_inventario",
        ["numero_documento"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_usuario_id",
        "operaciones_pendientes_inventario",
        ["usuario_id"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_proveedor_id",
        "operaciones_pendientes_inventario",
        ["proveedor_id"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_proyecto_id",
        "operaciones_pendientes_inventario",
        ["proyecto_id"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_almacen_estado",
        "operaciones_pendientes_inventario",
        ["almacen_id", "estado"],
        unique=False,
    )

    op.create_index(
        "ix_op_pend_inv_inventario_estado",
        "operaciones_pendientes_inventario",
        ["inventario_id", "estado"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_op_pend_inv_inventario_estado",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_almacen_estado",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_proyecto_id",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_proveedor_id",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_usuario_id",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_numero_documento",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_fecha",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_estado",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_tipo",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_almacen_id",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_index(
        "ix_op_pend_inv_inventario_id",
        table_name="operaciones_pendientes_inventario",
    )
    op.drop_table(
        "operaciones_pendientes_inventario"
    )

    op.drop_index(
        "ix_invfis_detalle_resultado",
        table_name="inventario_fisico_detalles",
    )
    op.drop_index(
        "ix_invfis_detalle_producto_id",
        table_name="inventario_fisico_detalles",
    )
    op.drop_index(
        "ix_invfis_detalle_inventario_id",
        table_name="inventario_fisico_detalles",
    )
    op.drop_table(
        "inventario_fisico_detalles"
    )

    op.drop_index(
        "uq_invfis_activo_almacen",
        table_name="inventarios_fisicos",
    )
    op.drop_index(
        "ix_inventarios_fisicos_estado",
        table_name="inventarios_fisicos",
    )
    op.drop_index(
        "ix_inventarios_fisicos_almacen_id",
        table_name="inventarios_fisicos",
    )
    op.drop_index(
        "ix_inventarios_fisicos_codigo",
        table_name="inventarios_fisicos",
    )
    op.drop_table(
        "inventarios_fisicos"
    )