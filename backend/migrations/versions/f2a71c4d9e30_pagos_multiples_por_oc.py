"""pagos multiples por orden de compra

Revision ID: f2a71c4d9e30
Revises: d9f36a4c8e05
"""

from alembic import op
import sqlalchemy as sa


revision = "f2a71c4d9e30"
down_revision = "d9f36a4c8e05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_mov_fin_cotizacion",
        "movimientos_financieros",
        type_="unique",
    )

    op.add_column(
        "movimientos_financieros",
        sa.Column(
            "orden_compra_id",
            sa.Integer(),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_mov_fin_orden_compra",
        "movimientos_financieros",
        "ordenes_compra",
        ["orden_compra_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_index(
        "ix_movimientos_financieros_orden_compra_id",
        "movimientos_financieros",
        ["orden_compra_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_movimientos_financieros_orden_compra_id",
        table_name="movimientos_financieros",
    )

    op.drop_constraint(
        "fk_mov_fin_orden_compra",
        "movimientos_financieros",
        type_="foreignkey",
    )

    op.drop_column(
        "movimientos_financieros",
        "orden_compra_id",
    )

    op.create_unique_constraint(
        "uq_mov_fin_cotizacion",
        "movimientos_financieros",
        ["cotizacion_id"],
    )
