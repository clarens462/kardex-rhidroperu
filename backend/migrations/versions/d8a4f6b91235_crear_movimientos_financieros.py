"""Crear movimientos financieros y evidencias.

Revision ID: d8a4f6b91235
Revises: c7d3e5f80124
Create Date: 2026-09-21
"""

from alembic import op
import sqlalchemy as sa


revision = "d8a4f6b91235"
down_revision = "c7d3e5f80124"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "movimientos_financieros",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "tipo",
            sa.String(length=20),
            nullable=False,
        ),
        sa.Column(
            "fecha",
            sa.Date(),
            nullable=False,
        ),
        sa.Column(
            "categoria",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "descripcion",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "tipo_tercero",
            sa.String(length=20),
            nullable=False,
        ),
        sa.Column(
            "tercero_nombre",
            sa.String(length=200),
            nullable=False,
        ),
        sa.Column(
            "proveedor_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "medio_pago",
            sa.String(length=50),
            nullable=False,
        ),
        sa.Column(
            "numero_documento",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "numero_operacion",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "moneda",
            sa.String(length=3),
            server_default="PEN",
            nullable=False,
        ),
        sa.Column(
            "monto",
            sa.Numeric(
                precision=18,
                scale=2,
            ),
            nullable=False,
        ),
        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "cotizacion_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "compra_movimiento_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "estado",
            sa.String(length=20),
            server_default="ACTIVO",
            nullable=False,
        ),
        sa.Column(
            "usuario_registro_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "tipo IN ('INGRESO', 'SALIDA')",
            name="ck_mov_fin_tipo",
        ),
        sa.CheckConstraint(
            "tipo_tercero IN ("
            "'CLIENTE', "
            "'PROVEEDOR', "
            "'BENEFICIARIO', "
            "'OTRO'"
            ")",
            name="ck_mov_fin_tipo_tercero",
        ),
        sa.CheckConstraint(
            "moneda IN ('PEN', 'USD')",
            name="ck_mov_fin_moneda",
        ),
        sa.CheckConstraint(
            "monto > 0",
            name="ck_mov_fin_monto",
        ),
        sa.CheckConstraint(
            "estado IN ('ACTIVO', 'ANULADO')",
            name="ck_mov_fin_estado",
        ),
        sa.ForeignKeyConstraint(
            ["proveedor_id"],
            ["proveedores.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cotizacion_id"],
            ["cotizaciones.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["compra_movimiento_id"],
            ["movimientos.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_registro_id"],
            ["usuarios.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint(
            "id",
        ),
        sa.UniqueConstraint(
            "cotizacion_id",
            name="uq_mov_fin_cotizacion",
        ),
        sa.UniqueConstraint(
            "compra_movimiento_id",
            name="uq_mov_fin_compra_movimiento",
        ),
    )

    for columna in (
        "tipo",
        "fecha",
        "categoria",
        "tipo_tercero",
        "tercero_nombre",
        "proveedor_id",
        "medio_pago",
        "numero_documento",
        "numero_operacion",
        "cotizacion_id",
        "compra_movimiento_id",
        "estado",
        "usuario_registro_id",
    ):
        op.create_index(
            f"ix_movimientos_financieros_{columna}",
            "movimientos_financieros",
            [columna],
            unique=False,
        )

    op.create_table(
        "movimiento_financiero_archivos",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "movimiento_financiero_id",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "nombre_original",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "nombre_guardado",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "ruta_relativa",
            sa.String(length=500),
            nullable=False,
        ),
        sa.Column(
            "mime_type",
            sa.String(length=100),
            nullable=False,
        ),
        sa.Column(
            "tamano_bytes",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "hash_sha256",
            sa.String(length=64),
            nullable=False,
        ),
        sa.Column(
            "version",
            sa.Integer(),
            server_default="1",
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "usuario_subida_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "fecha_subida",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "tamano_bytes > 0",
            name="ck_mov_fin_archivo_tamano",
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_financiero_id"],
            ["movimientos_financieros.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_subida_id"],
            ["usuarios.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint(
            "id",
        ),
        sa.UniqueConstraint(
            "movimiento_financiero_id",
            "version",
            name="uq_mov_fin_archivo_version",
        ),
    )

    op.create_index(
        "ix_mov_fin_archivo_movimiento",
        "movimiento_financiero_archivos",
        ["movimiento_financiero_id"],
        unique=False,
    )

    op.create_index(
        "ix_mov_fin_archivo_hash",
        "movimiento_financiero_archivos",
        ["hash_sha256"],
        unique=False,
    )

    op.create_index(
        "ix_mov_fin_archivo_activo",
        "movimiento_financiero_archivos",
        ["activo"],
        unique=False,
    )

    op.create_index(
        "ix_mov_fin_archivo_usuario",
        "movimiento_financiero_archivos",
        ["usuario_subida_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_mov_fin_archivo_usuario",
        table_name="movimiento_financiero_archivos",
    )

    op.drop_index(
        "ix_mov_fin_archivo_activo",
        table_name="movimiento_financiero_archivos",
    )

    op.drop_index(
        "ix_mov_fin_archivo_hash",
        table_name="movimiento_financiero_archivos",
    )

    op.drop_index(
        "ix_mov_fin_archivo_movimiento",
        table_name="movimiento_financiero_archivos",
    )

    op.drop_table(
        "movimiento_financiero_archivos"
    )

    for columna in (
        "usuario_registro_id",
        "estado",
        "compra_movimiento_id",
        "cotizacion_id",
        "numero_operacion",
        "numero_documento",
        "medio_pago",
        "proveedor_id",
        "tercero_nombre",
        "tipo_tercero",
        "categoria",
        "fecha",
        "tipo",
    ):
        op.drop_index(
            f"ix_movimientos_financieros_{columna}",
            table_name="movimientos_financieros",
        )

    op.drop_table(
        "movimientos_financieros"
    )
