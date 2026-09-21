"""Ajustar precision monetaria de cotizaciones.

Revision ID: c7d3e5f80124
Revises: b96d4f72c1aa
Create Date: 2026-09-20
"""

from alembic import op
import sqlalchemy as sa


revision = "c7d3e5f80124"
down_revision = "b96d4f72c1aa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "cotizaciones",
        "importe_total",
        existing_type=sa.Numeric(precision=18, scale=4),
        type_=sa.Numeric(precision=18, scale=2),
        existing_nullable=False,
        postgresql_using="ROUND(importe_total, 2)",
    )

    op.alter_column(
        "cotizacion_detalles",
        "subtotal",
        existing_type=sa.Numeric(precision=18, scale=4),
        type_=sa.Numeric(precision=18, scale=2),
        existing_nullable=False,
        postgresql_using="ROUND(subtotal, 2)",
    )


def downgrade() -> None:
    op.alter_column(
        "cotizacion_detalles",
        "subtotal",
        existing_type=sa.Numeric(precision=18, scale=2),
        type_=sa.Numeric(precision=18, scale=4),
        existing_nullable=False,
    )

    op.alter_column(
        "cotizaciones",
        "importe_total",
        existing_type=sa.Numeric(precision=18, scale=2),
        type_=sa.Numeric(precision=18, scale=4),
        existing_nullable=False,
    )
