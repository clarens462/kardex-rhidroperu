"""crear estructura maestra epp

Revision ID: da4947f2de4c
Revises: 0e61796e5e2c
Create Date: 2026-09-09 11:30:50.983794

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# =========================================================
# IDENTIFICADORES ALEMBIC
# =========================================================

revision: str = "da4947f2de4c"

down_revision: Union[
    str,
    Sequence[str],
    None,
] = "0e61796e5e2c"

branch_labels: Union[
    str,
    Sequence[str],
    None,
] = None

depends_on: Union[
    str,
    Sequence[str],
    None,
] = None


# =========================================================
# UPGRADE
# =========================================================

def upgrade() -> None:

    # =====================================================
    # 1. TIPOS DE EPP
    # =====================================================

    op.create_table(
        "tipos_epp",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "codigo",
            sa.String(length=30),
            nullable=False,
        ),

        sa.Column(
            "nombre",
            sa.String(length=150),
            nullable=False,
        ),

        sa.Column(
            "categoria",
            sa.String(length=100),
            nullable=True,
        ),

        sa.Column(
            "vida_util_meses",
            sa.Integer(),
            nullable=True,
        ),

        sa.Column(
            "factor_riesgo",
            sa.String(length=150),
            nullable=True,
        ),

        sa.Column(
            "descripcion_riesgo",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "uso",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "especificaciones",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "norma",
            sa.String(length=250),
            nullable=True,
        ),

        sa.Column(
            "activo",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),

        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        # Vida util, si existe, debe ser mayor a cero.
        sa.CheckConstraint(
            (
                "vida_util_meses IS NULL "
                "OR vida_util_meses > 0"
            ),
            name="ck_tipos_epp_vida_util_positiva",
        ),

        sa.PrimaryKeyConstraint(
            "id",
        ),
    )

    op.create_index(
        op.f("ix_tipos_epp_categoria"),
        "tipos_epp",
        ["categoria"],
        unique=False,
    )

    op.create_index(
        op.f("ix_tipos_epp_codigo"),
        "tipos_epp",
        ["codigo"],
        unique=True,
    )

    op.create_index(
        op.f("ix_tipos_epp_nombre"),
        "tipos_epp",
        ["nombre"],
        unique=True,
    )

    # =====================================================
    # 2. MATRICES EPP
    #
    # FK:
    # cargo_id -> cargos.id
    # =====================================================

    op.create_table(
        "matrices_epp",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "cargo_id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "nombre",
            sa.String(length=200),
            nullable=False,
        ),

        sa.Column(
            "vigencia_desde",
            sa.Date(),
            nullable=True,
        ),

        sa.Column(
            "vigencia_hasta",
            sa.Date(),
            nullable=True,
        ),

        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "activo",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),

        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        # Si ambas fechas existen,
        # vigencia_hasta no puede ser menor
        # que vigencia_desde.
        sa.CheckConstraint(
            (
                "vigencia_desde IS NULL "
                "OR vigencia_hasta IS NULL "
                "OR vigencia_hasta >= vigencia_desde"
            ),
            name="ck_matrices_epp_vigencia",
        ),

        # FK: cargo de la matriz.
        sa.ForeignKeyConstraint(
            ["cargo_id"],
            ["cargos.id"],
            ondelete="RESTRICT",
        ),

        sa.PrimaryKeyConstraint(
            "id",
        ),
    )

    op.create_index(
        op.f("ix_matrices_epp_activo"),
        "matrices_epp",
        ["activo"],
        unique=False,
    )

    op.create_index(
        op.f("ix_matrices_epp_cargo_id"),
        "matrices_epp",
        ["cargo_id"],
        unique=False,
    )

    # =====================================================
    # 3. PRODUCTOS EPP
    #
    # FK:
    # producto_id -> productos.id
    # tipo_epp_id -> tipos_epp.id
    # =====================================================

    op.create_table(
        "productos_epp",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "producto_id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "tipo_epp_id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "talla",
            sa.String(length=30),
            nullable=True,
        ),

        sa.Column(
            "stock_minimo",
            sa.Numeric(
                precision=18,
                scale=4,
            ),
            server_default="0",
            nullable=False,
        ),

        sa.Column(
            "activo",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),

        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        # El stock minimo nunca puede ser negativo.
        sa.CheckConstraint(
            "stock_minimo >= 0",
            name="ck_productos_epp_stock_minimo",
        ),

        # FK al producto general.
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
            ondelete="RESTRICT",
        ),

        # FK al tipo conceptual de EPP.
        sa.ForeignKeyConstraint(
            ["tipo_epp_id"],
            ["tipos_epp.id"],
            ondelete="RESTRICT",
        ),

        sa.PrimaryKeyConstraint(
            "id",
        ),

        # Un producto general solo puede tener
        # una ficha EPP.
        sa.UniqueConstraint(
            "producto_id",
            name="uq_productos_epp_producto",
        ),
    )

    op.create_index(
        op.f("ix_productos_epp_producto_id"),
        "productos_epp",
        ["producto_id"],
        unique=False,
    )

    op.create_index(
        op.f("ix_productos_epp_talla"),
        "productos_epp",
        ["talla"],
        unique=False,
    )

    op.create_index(
        op.f("ix_productos_epp_tipo_epp_id"),
        "productos_epp",
        ["tipo_epp_id"],
        unique=False,
    )

    # =====================================================
    # 4. DETALLES DE MATRIZ EPP
    #
    # FK:
    # matriz_epp_id -> matrices_epp.id
    # tipo_epp_id   -> tipos_epp.id
    # =====================================================

    op.create_table(
        "matriz_epp_detalles",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "matriz_epp_id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "tipo_epp_id",
            sa.Integer(),
            nullable=False,
        ),

        sa.Column(
            "cantidad_requerida",
            sa.Integer(),
            server_default="1",
            nullable=False,
        ),

        sa.Column(
            "vida_util_meses",
            sa.Integer(),
            nullable=True,
        ),

        sa.Column(
            "obligatorio",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),

        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        # Cantidad requerida debe ser
        # como minimo 1.
        sa.CheckConstraint(
            "cantidad_requerida > 0",
            name="ck_matriz_epp_cantidad_positiva",
        ),

        # Vida util particular del cargo,
        # si se define, debe ser positiva.
        sa.CheckConstraint(
            (
                "vida_util_meses IS NULL "
                "OR vida_util_meses > 0"
            ),
            name="ck_matriz_epp_vida_util_positiva",
        ),

        # Al borrar una matriz completa,
        # sus detalles tambien se eliminan.
        sa.ForeignKeyConstraint(
            ["matriz_epp_id"],
            ["matrices_epp.id"],
            ondelete="CASCADE",
        ),

        # No se puede borrar un tipo EPP
        # que este siendo usado por una matriz.
        sa.ForeignKeyConstraint(
            ["tipo_epp_id"],
            ["tipos_epp.id"],
            ondelete="RESTRICT",
        ),

        sa.PrimaryKeyConstraint(
            "id",
        ),

        # Un mismo tipo de EPP solo puede
        # aparecer una vez dentro de la matriz.
        sa.UniqueConstraint(
            "matriz_epp_id",
            "tipo_epp_id",
            name="uq_matriz_epp_tipo",
        ),
    )

    op.create_index(
        op.f(
            "ix_matriz_epp_detalles_matriz_epp_id"
        ),
        "matriz_epp_detalles",
        ["matriz_epp_id"],
        unique=False,
    )

    op.create_index(
        op.f(
            "ix_matriz_epp_detalles_tipo_epp_id"
        ),
        "matriz_epp_detalles",
        ["tipo_epp_id"],
        unique=False,
    )


# =========================================================
# DOWNGRADE
# =========================================================

def downgrade() -> None:

    # =====================================================
    # 1. DETALLES MATRIZ
    # =====================================================

    op.drop_index(
        op.f(
            "ix_matriz_epp_detalles_tipo_epp_id"
        ),
        table_name="matriz_epp_detalles",
    )

    op.drop_index(
        op.f(
            "ix_matriz_epp_detalles_matriz_epp_id"
        ),
        table_name="matriz_epp_detalles",
    )

    op.drop_table(
        "matriz_epp_detalles"
    )

    # =====================================================
    # 2. PRODUCTOS EPP
    # =====================================================

    op.drop_index(
        op.f(
            "ix_productos_epp_tipo_epp_id"
        ),
        table_name="productos_epp",
    )

    op.drop_index(
        op.f(
            "ix_productos_epp_talla"
        ),
        table_name="productos_epp",
    )

    op.drop_index(
        op.f(
            "ix_productos_epp_producto_id"
        ),
        table_name="productos_epp",
    )

    op.drop_table(
        "productos_epp"
    )

    # =====================================================
    # 3. MATRICES EPP
    # =====================================================

    op.drop_index(
        op.f(
            "ix_matrices_epp_cargo_id"
        ),
        table_name="matrices_epp",
    )

    op.drop_index(
        op.f(
            "ix_matrices_epp_activo"
        ),
        table_name="matrices_epp",
    )

    op.drop_table(
        "matrices_epp"
    )

    # =====================================================
    # 4. TIPOS EPP
    # =====================================================

    op.drop_index(
        op.f(
            "ix_tipos_epp_nombre"
        ),
        table_name="tipos_epp",
    )

    op.drop_index(
        op.f(
            "ix_tipos_epp_codigo"
        ),
        table_name="tipos_epp",
    )

    op.drop_index(
        op.f(
            "ix_tipos_epp_categoria"
        ),
        table_name="tipos_epp",
    )

    op.drop_table(
        "tipos_epp"
    )