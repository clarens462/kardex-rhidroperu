"""vida util epp con unidades

Revision ID: c41e0b27a9d3
Revises: 8e2893d9c792
Create Date: 2026-09-10

"""

from alembic import op
import sqlalchemy as sa


revision = "c41e0b27a9d3"
down_revision = "8e2893d9c792"
branch_labels = None
depends_on = None


UNIDADES = (
    "'DIAS', "
    "'SEMANAS', "
    "'MESES', "
    "'ANIOS'"
)


def upgrade() -> None:
    # =====================================================
    # TIPOS EPP
    # =====================================================

    op.drop_constraint(
        "ck_tipos_epp_vida_util_positiva",
        "tipos_epp",
        type_="check",
    )

    op.alter_column(
        "tipos_epp",
        "vida_util_meses",
        new_column_name="vida_util_valor",
        existing_type=sa.Integer(),
        existing_nullable=True,
    )

    op.add_column(
        "tipos_epp",
        sa.Column(
            "vida_util_unidad",
            sa.String(length=10),
            nullable=True,
        ),
    )

    op.execute(
        """
        UPDATE tipos_epp
        SET vida_util_unidad = 'MESES'
        WHERE vida_util_valor IS NOT NULL
        """
    )

    op.create_check_constraint(
        "ck_tipos_epp_vida_util",
        "tipos_epp",
        """
        (
            vida_util_valor IS NULL
            AND vida_util_unidad IS NULL
        )
        OR
        (
            vida_util_valor IS NOT NULL
            AND vida_util_valor > 0
            AND vida_util_unidad IS NOT NULL
            AND vida_util_unidad IN (
                'DIAS',
                'SEMANAS',
                'MESES',
                'ANIOS'
            )
        )
        """,
    )

    # =====================================================
    # MATRIZ EPP DETALLES
    # =====================================================

    op.drop_constraint(
        "ck_matriz_epp_vida_util_positiva",
        "matriz_epp_detalles",
        type_="check",
    )

    op.alter_column(
        "matriz_epp_detalles",
        "vida_util_meses",
        new_column_name="vida_util_valor",
        existing_type=sa.Integer(),
        existing_nullable=True,
    )

    op.add_column(
        "matriz_epp_detalles",
        sa.Column(
            "vida_util_unidad",
            sa.String(length=10),
            nullable=True,
        ),
    )

    op.execute(
        """
        UPDATE matriz_epp_detalles
        SET vida_util_unidad = 'MESES'
        WHERE vida_util_valor IS NOT NULL
        """
    )

    op.create_check_constraint(
        "ck_matriz_epp_vida_util",
        "matriz_epp_detalles",
        """
        (
            vida_util_valor IS NULL
            AND vida_util_unidad IS NULL
        )
        OR
        (
            vida_util_valor IS NOT NULL
            AND vida_util_valor > 0
            AND vida_util_unidad IS NOT NULL
            AND vida_util_unidad IN (
                'DIAS',
                'SEMANAS',
                'MESES',
                'ANIOS'
            )
        )
        """,
    )

    # =====================================================
    # ENTREGA EPP DETALLES
    # =====================================================

    op.drop_constraint(
        "ck_entrega_epp_vida_util_positiva",
        "entregas_epp_detalles",
        type_="check",
    )

    op.alter_column(
        "entregas_epp_detalles",
        "vida_util_meses_aplicada",
        new_column_name=(
            "vida_util_valor_aplicada"
        ),
        existing_type=sa.Integer(),
        existing_nullable=True,
    )

    op.add_column(
        "entregas_epp_detalles",
        sa.Column(
            "vida_util_unidad_aplicada",
            sa.String(length=10),
            nullable=True,
        ),
    )

    op.execute(
        """
        UPDATE entregas_epp_detalles
        SET vida_util_unidad_aplicada = 'MESES'
        WHERE vida_util_valor_aplicada IS NOT NULL
        """
    )

    op.create_check_constraint(
        "ck_entrega_epp_vida_util",
        "entregas_epp_detalles",
        """
        (
            vida_util_valor_aplicada IS NULL
            AND vida_util_unidad_aplicada IS NULL
        )
        OR
        (
            vida_util_valor_aplicada IS NOT NULL
            AND vida_util_valor_aplicada > 0
            AND vida_util_unidad_aplicada
                IS NOT NULL
            AND vida_util_unidad_aplicada IN (
                'DIAS',
                'SEMANAS',
                'MESES',
                'ANIOS'
            )
        )
        """,
    )


def downgrade() -> None:
    conexion = op.get_bind()

    # El esquema antiguo solo sabe representar MESES.
    # No hacemos conversiones silenciosas que puedan
    # alterar la sem?ntica de DIAS o SEMANAS.

    validaciones = (
        (
            "tipos_epp",
            "vida_util_unidad",
        ),
        (
            "matriz_epp_detalles",
            "vida_util_unidad",
        ),
        (
            "entregas_epp_detalles",
            "vida_util_unidad_aplicada",
        ),
    )

    for tabla, columna in validaciones:
        cantidad = conexion.execute(
            sa.text(
                f"""
                SELECT COUNT(*)
                FROM {tabla}
                WHERE {columna} IS NOT NULL
                  AND {columna} <> 'MESES'
                """
            )
        ).scalar_one()

        if cantidad:
            raise RuntimeError(
                "Downgrade abortado: existen "
                f"{cantidad} registros en {tabla} "
                "con una vida util distinta de MESES. "
                "El esquema anterior no puede "
                "representarlos sin perder informacion."
            )

    # =====================================================
    # ENTREGA EPP DETALLES
    # =====================================================

    op.drop_constraint(
        "ck_entrega_epp_vida_util",
        "entregas_epp_detalles",
        type_="check",
    )

    op.drop_column(
        "entregas_epp_detalles",
        "vida_util_unidad_aplicada",
    )

    op.alter_column(
        "entregas_epp_detalles",
        "vida_util_valor_aplicada",
        new_column_name=(
            "vida_util_meses_aplicada"
        ),
        existing_type=sa.Integer(),
        existing_nullable=True,
    )

    op.create_check_constraint(
        "ck_entrega_epp_vida_util_positiva",
        "entregas_epp_detalles",
        """
        vida_util_meses_aplicada IS NULL
        OR vida_util_meses_aplicada > 0
        """,
    )

    # =====================================================
    # MATRIZ EPP DETALLES
    # =====================================================

    op.drop_constraint(
        "ck_matriz_epp_vida_util",
        "matriz_epp_detalles",
        type_="check",
    )

    op.drop_column(
        "matriz_epp_detalles",
        "vida_util_unidad",
    )

    op.alter_column(
        "matriz_epp_detalles",
        "vida_util_valor",
        new_column_name="vida_util_meses",
        existing_type=sa.Integer(),
        existing_nullable=True,
    )

    op.create_check_constraint(
        "ck_matriz_epp_vida_util_positiva",
        "matriz_epp_detalles",
        """
        vida_util_meses IS NULL
        OR vida_util_meses > 0
        """,
    )

    # =====================================================
    # TIPOS EPP
    # =====================================================

    op.drop_constraint(
        "ck_tipos_epp_vida_util",
        "tipos_epp",
        type_="check",
    )

    op.drop_column(
        "tipos_epp",
        "vida_util_unidad",
    )

    op.alter_column(
        "tipos_epp",
        "vida_util_valor",
        new_column_name="vida_util_meses",
        existing_type=sa.Integer(),
        existing_nullable=True,
    )

    op.create_check_constraint(
        "ck_tipos_epp_vida_util_positiva",
        "tipos_epp",
        """
        vida_util_meses IS NULL
        OR vida_util_meses > 0
        """,
    )
