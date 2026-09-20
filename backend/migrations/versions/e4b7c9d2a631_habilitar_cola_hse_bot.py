"""habilitar cola HSE-BOT

Revision ID: e4b7c9d2a631
Revises: c7f1a2d9e420
"""

from alembic import op


revision = "e4b7c9d2a631"
down_revision = "c7f1a2d9e420"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_op_pend_inv_tipo",
        "operaciones_pendientes_inventario",
        type_="check",
    )

    op.create_check_constraint(
        "ck_op_pend_inv_tipo",
        "operaciones_pendientes_inventario",
        (
            "tipo IN ("
            "'COMPRA', "
            "'ENTREGA', "
            "'DEVOLUCION', "
            "'ENTREGA_EPP', "
            "'REPOSICION_HSE'"
            ")"
        ),
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_op_pend_inv_tipo",
        "operaciones_pendientes_inventario",
        type_="check",
    )

    op.create_check_constraint(
        "ck_op_pend_inv_tipo",
        "operaciones_pendientes_inventario",
        (
            "tipo IN ("
            "'COMPRA', "
            "'ENTREGA', "
            "'DEVOLUCION', "
            "'ENTREGA_EPP'"
            ")"
        ),
    )
