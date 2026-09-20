"""habilitar cola HSE-EPP

Revision ID: c7f1a2d9e420
Revises: a81f3c2d7b44
"""

from alembic import op


revision = "c7f1a2d9e420"
down_revision = "a81f3c2d7b44"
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
            "'ENTREGA_EPP'"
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
            "'DEVOLUCION'"
            ")"
        ),
    )
