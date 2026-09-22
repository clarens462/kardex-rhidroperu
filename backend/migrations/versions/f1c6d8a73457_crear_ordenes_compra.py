"""crear ordenes de compra

Revision ID: f1c6d8a73457
Revises: e9b5c7d02346
Create Date: 2026-09-21
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "f1c6d8a73457"
down_revision = "e9b5c7d02346"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ordenes_compra",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codigo", sa.String(60), nullable=False),
        sa.Column("anio", sa.Integer(), nullable=False),
        sa.Column("mes", sa.Integer(), nullable=False),
        sa.Column("correlativo", sa.Integer(), nullable=False),
        sa.Column(
            "version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
        sa.Column(
            "es_actual",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "orden_origen_id",
            sa.Integer(),
            sa.ForeignKey(
                "ordenes_compra.id",
                ondelete="RESTRICT",
            ),
            nullable=True,
        ),
        sa.Column(
            "requerimiento_id",
            sa.Integer(),
            sa.ForeignKey(
                "requerimientos.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "cotizacion_id",
            sa.Integer(),
            sa.ForeignKey(
                "cotizaciones.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "proveedor_id",
            sa.Integer(),
            sa.ForeignKey(
                "proveedores.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "proyecto_id",
            sa.Integer(),
            sa.ForeignKey(
                "proyectos.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "almacen_destino_id",
            sa.Integer(),
            sa.ForeignKey(
                "almacenes.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "fecha_emision",
            sa.Date(),
            nullable=False,
        ),
        sa.Column(
            "moneda",
            sa.String(3),
            nullable=False,
        ),
        sa.Column(
            "proveedor_razon_social_snapshot",
            sa.String(200),
            nullable=False,
        ),
        sa.Column(
            "proveedor_ruc_snapshot",
            sa.String(11),
            nullable=True,
        ),
        sa.Column(
            "cotizacion_numero_snapshot",
            sa.String(80),
            nullable=True,
        ),
        sa.Column(
            "proyecto_nombre_snapshot",
            sa.String(200),
            nullable=True,
        ),
        sa.Column(
            "datos_pdf",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "subtotal",
            sa.Numeric(18, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "igv_porcentaje",
            sa.Numeric(7, 4),
            nullable=False,
            server_default="18.0000",
        ),
        sa.Column(
            "igv_monto",
            sa.Numeric(18, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "total",
            sa.Numeric(18, 2),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "condiciones_generales",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "condiciones_pago",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "plazo_entrega",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "garantia",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "lugar_entrega",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "estado",
            sa.String(30),
            nullable=False,
            server_default="BORRADOR",
        ),
        sa.Column(
            "creado_por_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuarios.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "codigo",
            "version",
            name="uq_orden_compra_codigo_version",
        ),
        sa.UniqueConstraint(
            "cotizacion_id",
            "version",
            name="uq_orden_compra_cotizacion_version",
        ),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_orden_compra_version",
        ),
        sa.CheckConstraint(
            "correlativo >= 1",
            name="ck_orden_compra_correlativo",
        ),
        sa.CheckConstraint(
            "mes BETWEEN 1 AND 12",
            name="ck_orden_compra_mes",
        ),
        sa.CheckConstraint(
            "igv_porcentaje >= 0 AND igv_porcentaje <= 100",
            name="ck_orden_compra_igv",
        ),
        sa.CheckConstraint(
            "subtotal >= 0 AND igv_monto >= 0 AND total >= 0",
            name="ck_orden_compra_montos",
        ),
        sa.CheckConstraint(
            (
                "estado IN ("
                "'BORRADOR', "
                "'PENDIENTE_APROBACION', "
                "'APROBADA', "
                "'ENVIADA_PROVEEDOR', "
                "'VISTA_PROVEEDOR', "
                "'OBSERVADA_PROVEEDOR', "
                "'ACEPTADA_PROVEEDOR', "
                "'RECHAZADA_PROVEEDOR', "
                "'CANCELADA', "
                "'CERRADA'"
                ")"
            ),
            name="ck_orden_compra_estado",
        ),
    )

    for columna in (
        "codigo",
        "anio",
        "mes",
        "correlativo",
        "es_actual",
        "orden_origen_id",
        "requerimiento_id",
        "cotizacion_id",
        "proveedor_id",
        "proyecto_id",
        "almacen_destino_id",
        "fecha_emision",
        "estado",
        "creado_por_id",
    ):
        op.create_index(
            f"ix_ordenes_compra_{columna}",
            "ordenes_compra",
            [columna],
        )

    op.create_table(
        "orden_compra_detalles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "orden_compra_id",
            sa.Integer(),
            sa.ForeignKey(
                "ordenes_compra.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "cotizacion_detalle_id",
            sa.Integer(),
            sa.ForeignKey(
                "cotizacion_detalles.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "producto_id",
            sa.Integer(),
            sa.ForeignKey(
                "productos.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "item_numero",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "descripcion_snapshot",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "unidad_snapshot",
            sa.String(30),
            nullable=False,
        ),
        sa.Column(
            "cantidad_cotizada_snapshot",
            sa.Numeric(18, 4),
            nullable=False,
        ),
        sa.Column(
            "cantidad",
            sa.Numeric(18, 4),
            nullable=False,
        ),
        sa.Column(
            "precio_unitario",
            sa.Numeric(18, 6),
            nullable=False,
        ),
        sa.Column(
            "subtotal",
            sa.Numeric(18, 2),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "orden_compra_id",
            "cotizacion_detalle_id",
            name="uq_oc_det_cot_det",
        ),
        sa.CheckConstraint(
            "item_numero >= 1",
            name="ck_oc_det_item",
        ),
        sa.CheckConstraint(
            "cantidad > 0",
            name="ck_oc_det_cantidad",
        ),
        sa.CheckConstraint(
            "precio_unitario >= 0 AND subtotal >= 0",
            name="ck_oc_det_montos",
        ),
    )

    for columna in (
        "orden_compra_id",
        "cotizacion_detalle_id",
        "producto_id",
    ):
        op.create_index(
            f"ix_orden_compra_detalles_{columna}",
            "orden_compra_detalles",
            [columna],
        )


def downgrade() -> None:
    op.drop_table("orden_compra_detalles")
    op.drop_table("ordenes_compra")
