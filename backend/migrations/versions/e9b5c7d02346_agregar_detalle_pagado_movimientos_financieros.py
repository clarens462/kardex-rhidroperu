"""Agregar detalle pagado a movimientos financieros.

Revision ID: e9b5c7d02346
Revises: d8a4f6b91235
Create Date: 2026-09-21
"""

from alembic import op
import sqlalchemy as sa

revision = "e9b5c7d02346"
down_revision = "d8a4f6b91235"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "movimiento_financiero_detalles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("movimiento_financiero_id", sa.Integer(), nullable=False),
        sa.Column("cotizacion_detalle_id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Numeric(18, 4), nullable=False),
        sa.Column("precio_unitario", sa.Numeric(18, 6), nullable=False),
        sa.Column("subtotal", sa.Numeric(18, 2), nullable=False),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "cantidad > 0",
            name="ck_mov_fin_detalle_cantidad",
        ),
        sa.CheckConstraint(
            "precio_unitario >= 0",
            name="ck_mov_fin_detalle_precio",
        ),
        sa.CheckConstraint(
            "subtotal >= 0",
            name="ck_mov_fin_detalle_subtotal",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_financiero_id"],
            ["movimientos_financieros.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cotizacion_detalle_id"],
            ["cotizacion_detalles.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "movimiento_financiero_id",
            "cotizacion_detalle_id",
            name="uq_mov_fin_detalle_cotizacion_detalle",
        ),
    )

    op.create_index(
        "ix_mov_fin_detalle_movimiento",
        "movimiento_financiero_detalles",
        ["movimiento_financiero_id"],
        unique=False,
    )
    op.create_index(
        "ix_mov_fin_detalle_cotizacion",
        "movimiento_financiero_detalles",
        ["cotizacion_detalle_id"],
        unique=False,
    )
    op.create_index(
        "ix_mov_fin_detalle_producto",
        "movimiento_financiero_detalles",
        ["producto_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_mov_fin_detalle_producto",
        table_name="movimiento_financiero_detalles",
    )
    op.drop_index(
        "ix_mov_fin_detalle_cotizacion",
        table_name="movimiento_financiero_detalles",
    )
    op.drop_index(
        "ix_mov_fin_detalle_movimiento",
        table_name="movimiento_financiero_detalles",
    )
    op.drop_table("movimiento_financiero_detalles")
