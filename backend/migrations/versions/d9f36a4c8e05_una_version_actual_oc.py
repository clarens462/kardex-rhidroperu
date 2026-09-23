"""asegurar una sola version actual por cotizacion

Revision ID: d9f36a4c8e05
Revises: c8e25f3b7d94
Create Date: 2026-09-22
"""

from alembic import op


revision = "d9f36a4c8e05"
down_revision = "c8e25f3b7d94"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_orden_compra_cotizacion_actual",
        "ordenes_compra",
        ["cotizacion_id"],
        unique=True,
        postgresql_where=(
            "es_actual IS TRUE"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_orden_compra_cotizacion_actual",
        table_name="ordenes_compra",
    )
