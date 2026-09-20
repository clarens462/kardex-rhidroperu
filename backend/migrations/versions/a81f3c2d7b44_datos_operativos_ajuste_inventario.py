"""datos operativos para ajuste de inventario

Revision ID: a81f3c2d7b44
Revises: f4c2a91d7e6b
Create Date: 2026-09-19
"""

from alembic import op
import sqlalchemy as sa

revision = "a81f3c2d7b44"
down_revision = "f4c2a91d7e6b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "inventarios_fisicos",
        sa.Column("fecha_ajuste", sa.Date(), nullable=True),
    )
    op.add_column(
        "inventarios_fisicos",
        sa.Column(
            "responsable_nombre",
            sa.String(length=150),
            nullable=True,
        ),
    )

    op.execute(
        """
        UPDATE inventarios_fisicos AS i
        SET
            fecha_ajuste = COALESCE(
                i.iniciado_en::date,
                i.creado_en::date,
                CURRENT_DATE
            ),
            responsable_nombre = COALESCE(
                NULLIF(BTRIM(u.nombre), ''),
                'No registrado'
            )
        FROM usuarios AS u
        WHERE u.id = i.creado_por_id
        """
    )

    op.execute(
        """
        UPDATE inventarios_fisicos
        SET
            fecha_ajuste = COALESCE(
                fecha_ajuste,
                iniciado_en::date,
                creado_en::date,
                CURRENT_DATE
            ),
            responsable_nombre = COALESCE(
                NULLIF(BTRIM(responsable_nombre), ''),
                'No registrado'
            )
        WHERE
            fecha_ajuste IS NULL
            OR responsable_nombre IS NULL
            OR BTRIM(responsable_nombre) = ''
        """
    )

    op.alter_column(
        "inventarios_fisicos",
        "fecha_ajuste",
        existing_type=sa.Date(),
        nullable=False,
    )
    op.alter_column(
        "inventarios_fisicos",
        "responsable_nombre",
        existing_type=sa.String(length=150),
        nullable=False,
    )


def downgrade() -> None:
    op.drop_column("inventarios_fisicos", "responsable_nombre")
    op.drop_column("inventarios_fisicos", "fecha_ajuste")
