"""agregar roles hse contabilidad y almacenes hse

Revision ID: 679d725bd77b
Revises: f796973c0f38
Create Date: 2026-09-09

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from migrations.installation_mode import generic_empty_installation


# revision identifiers, used by Alembic.
revision: str = "679d725bd77b"
down_revision: Union[str, Sequence[str], None] = "f796973c0f38"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ============================================================
    # 1. AMPLIAR ROLES DE USUARIO
    # ============================================================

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

    # ============================================================
    # 2. CREAR ALMACENES LOGICOS HSE
    # ============================================================

    if not generic_empty_installation(op.get_bind()):
        op.execute(
            sa.text(
                """
                INSERT INTO almacenes (
                    codigo,
                    nombre,
                    activo
                )
                VALUES
                    (
                        'HSE-EPP',
                        'HSE - EPP para trabajadores',
                        TRUE
                    ),
                    (
                        'HSE-BOT',
                        'HSE - Insumos de botiquines',
                        TRUE
                    ),
                    (
                        'HSE-KIT',
                        'HSE - Kits e insumos antiderrame',
                        TRUE
                    )
                ON CONFLICT (codigo) DO NOTHING
                """
            )
        )


def downgrade() -> None:
    # ============================================================
    # 1. ELIMINAR ALMACENES LOGICOS HSE
    #
    # Esto funcionara mientras estos almacenes aun no tengan
    # movimientos, lotes, stock u otros registros relacionados.
    # ============================================================

    op.execute(
        sa.text(
            """
            DELETE FROM almacenes
            WHERE codigo IN (
                'HSE-EPP',
                'HSE-BOT',
                'HSE-KIT'
            )
            """
        )
    )

    # ============================================================
    # 2. RESTAURAR ROLES ANTERIORES
    #
    # El downgrade debe hacerse antes de crear usuarios HSE o
    # CONTABILIDAD, de lo contrario PostgreSQL impedira restaurar
    # correctamente el constraint anterior.
    # ============================================================

    op.drop_constraint(
        "ck_usuarios_rol_valido",
        "usuarios",
        type_="check",
    )

    op.create_check_constraint(
        "ck_usuarios_rol_valido",
        "usuarios",
        "rol IN ('ADMIN', 'ALMACEN', 'CONSULTA')",
    )