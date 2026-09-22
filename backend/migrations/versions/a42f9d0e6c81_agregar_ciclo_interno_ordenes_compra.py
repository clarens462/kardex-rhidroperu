"""agregar ciclo interno de ordenes de compra

Revision ID: a42f9d0e6c81
Revises: f1c6d8a73457
Create Date: 2026-09-21
"""

from alembic import op
import sqlalchemy as sa


revision = "a42f9d0e6c81"
down_revision = "f1c6d8a73457"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ordenes_compra",
        sa.Column(
            "aprobado_por_id",
            sa.Integer(),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_oc_aprobado_por",
        "ordenes_compra",
        "usuarios",
        ["aprobado_por_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_ordenes_compra_aprobado_por_id",
        "ordenes_compra",
        ["aprobado_por_id"],
    )

    op.add_column(
        "ordenes_compra",
        sa.Column(
            "aprobado_en",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "ordenes_compra",
        sa.Column(
            "enviado_proveedor_por_id",
            sa.Integer(),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_oc_enviado_proveedor_por",
        "ordenes_compra",
        "usuarios",
        ["enviado_proveedor_por_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_ordenes_compra_enviado_proveedor_por_id",
        "ordenes_compra",
        ["enviado_proveedor_por_id"],
    )

    op.add_column(
        "ordenes_compra",
        sa.Column(
            "enviado_proveedor_en",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "ordenes_compra",
        sa.Column(
            "visto_proveedor_en",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column(
        "ordenes_compra",
        "visto_proveedor_en",
    )
    op.drop_column(
        "ordenes_compra",
        "enviado_proveedor_en",
    )
    op.drop_index(
        "ix_ordenes_compra_enviado_proveedor_por_id",
        table_name="ordenes_compra",
    )
    op.drop_constraint(
        "fk_oc_enviado_proveedor_por",
        "ordenes_compra",
        type_="foreignkey",
    )
    op.drop_column(
        "ordenes_compra",
        "enviado_proveedor_por_id",
    )
    op.drop_column(
        "ordenes_compra",
        "aprobado_en",
    )
    op.drop_index(
        "ix_ordenes_compra_aprobado_por_id",
        table_name="ordenes_compra",
    )
    op.drop_constraint(
        "fk_oc_aprobado_por",
        "ordenes_compra",
        type_="foreignkey",
    )
    op.drop_column(
        "ordenes_compra",
        "aprobado_por_id",
    )
