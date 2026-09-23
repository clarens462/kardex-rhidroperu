"""crear respuestas de proveedor para ordenes de compra

Revision ID: c8e25f3b7d94
Revises: b7d14f2a9c63
Create Date: 2026-09-22
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c8e25f3b7d94"
down_revision = "b7d14f2a9c63"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "orden_compra_respuestas_proveedor",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "orden_compra_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "proveedor_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "tipo",
            sa.String(length=20),
            nullable=False,
        ),
        sa.Column(
            "comentario",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "propuesta",
            postgresql.JSONB(
                astext_type=sa.Text()
            ),
            nullable=True,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["orden_compra_id"],
            ["ordenes_compra.id"],
            name="fk_oc_respuesta_orden",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["proveedor_id"],
            ["proveedores.id"],
            name="fk_oc_respuesta_proveedor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
            name="fk_oc_respuesta_usuario",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "orden_compra_id",
            name="uq_oc_respuesta_por_version",
        ),
        sa.CheckConstraint(
            (
                "tipo IN ("
                "'ACEPTAR', "
                "'OBSERVAR', "
                "'RECHAZAR'"
                ")"
            ),
            name="ck_oc_respuesta_tipo",
        ),
    )

    op.create_index(
        "ix_oc_respuesta_proveedor_id",
        "orden_compra_respuestas_proveedor",
        ["proveedor_id"],
    )

    op.create_index(
        "ix_oc_respuesta_usuario_id",
        "orden_compra_respuestas_proveedor",
        ["usuario_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_oc_respuesta_usuario_id",
        table_name=(
            "orden_compra_respuestas_proveedor"
        ),
    )

    op.drop_index(
        "ix_oc_respuesta_proveedor_id",
        table_name=(
            "orden_compra_respuestas_proveedor"
        ),
    )

    op.drop_table(
        "orden_compra_respuestas_proveedor"
    )
