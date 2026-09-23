"""agregar acceso de proveedores

Revision ID: b7d14f2a9c63
Revises: a42f9d0e6c81
Create Date: 2026-09-21
"""

from alembic import op
import sqlalchemy as sa


revision = "b7d14f2a9c63"
down_revision = "a42f9d0e6c81"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "usuarios",
        sa.Column(
            "proveedor_id",
            sa.Integer(),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_usuarios_proveedor",
        "usuarios",
        "proveedores",
        ["proveedor_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_index(
        "ix_usuarios_proveedor_id",
        "usuarios",
        ["proveedor_id"],
    )

    op.drop_constraint(
        "ck_usuarios_rol_valido",
        "usuarios",
        type_="check",
    )

    op.create_check_constraint(
        "ck_usuarios_rol_valido",
        "usuarios",
        (
            "rol IN ("
            "'ADMIN', "
            "'ALMACEN', "
            "'HSE', "
            "'CONTABILIDAD', "
            "'CONSULTA', "
            "'PROVEEDOR'"
            ")"
        ),
    )

    op.create_check_constraint(
        "ck_usuarios_proveedor_consistencia",
        "usuarios",
        (
            "("
            "rol = 'PROVEEDOR' "
            "AND proveedor_id IS NOT NULL"
            ") "
            "OR "
            "("
            "rol <> 'PROVEEDOR' "
            "AND proveedor_id IS NULL"
            ")"
        ),
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_usuarios_proveedor_consistencia",
        "usuarios",
        type_="check",
    )

    op.drop_constraint(
        "ck_usuarios_rol_valido",
        "usuarios",
        type_="check",
    )

    op.create_check_constraint(
        "ck_usuarios_rol_valido",
        "usuarios",
        (
            "rol IN ("
            "'ADMIN', "
            "'ALMACEN', "
            "'HSE', "
            "'CONTABILIDAD', "
            "'CONSULTA'"
            ")"
        ),
    )

    op.drop_index(
        "ix_usuarios_proveedor_id",
        table_name="usuarios",
    )

    op.drop_constraint(
        "fk_usuarios_proveedor",
        "usuarios",
        type_="foreignkey",
    )

    op.drop_column(
        "usuarios",
        "proveedor_id",
    )
