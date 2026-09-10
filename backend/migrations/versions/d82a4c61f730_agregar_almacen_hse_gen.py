"""agregar almacen HSE-GEN

Revision ID: d82a4c61f730
Revises: c41e0b27a9d3
Create Date: 2026-09-10

"""

from alembic import op
import sqlalchemy as sa


revision = "d82a4c61f730"
down_revision = "c41e0b27a9d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO almacenes (
                codigo,
                nombre,
                activo
            )
            VALUES (
                'HSE-GEN',
                'HSE - Recursos generales',
                TRUE
            )
            ON CONFLICT (codigo) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            DELETE FROM almacenes
            WHERE codigo = 'HSE-GEN'
            """
        )
    )
