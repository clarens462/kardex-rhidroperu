"""crear requerimientos cotizaciones y tracker

Revision ID: b96d4f72c1aa
Revises: e4b7c9d2a631
Create Date: 2026-09-21
"""

from alembic import op
import sqlalchemy as sa
from migrations.installation_mode import generic_empty_installation


revision = "b96d4f72c1aa"
down_revision = "e4b7c9d2a631"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "areas_requerimiento",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "codigo",
            sa.String(length=30),
            nullable=False,
        ),
        sa.Column(
            "nombre",
            sa.String(length=120),
            nullable=False,
        ),
        sa.Column(
            "habilitada",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "codigo",
            name="uq_areas_requerimiento_codigo",
        ),
    )
    op.create_index(
        "ix_areas_requerimiento_codigo",
        "areas_requerimiento",
        ["codigo"],
    )
    op.create_index(
        "ix_areas_requerimiento_habilitada",
        "areas_requerimiento",
        ["habilitada"],
    )

    op.create_table(
        "areas_requerimiento_almacenes",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "area_requerimiento_id",
            sa.Integer(),
            sa.ForeignKey(
                "areas_requerimiento.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "almacen_id",
            sa.Integer(),
            sa.ForeignKey(
                "almacenes.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.UniqueConstraint(
            "area_requerimiento_id",
            "almacen_id",
            name="uq_area_req_almacen",
        ),
    )
    op.create_index(
        "ix_area_req_almacen_area",
        "areas_requerimiento_almacenes",
        ["area_requerimiento_id"],
    )
    op.create_index(
        "ix_area_req_almacen_almacen",
        "areas_requerimiento_almacenes",
        ["almacen_id"],
    )

    op.create_table(
        "catalogo_requerimiento_productos",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "area_requerimiento_id",
            sa.Integer(),
            sa.ForeignKey(
                "areas_requerimiento.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "almacen_id",
            sa.Integer(),
            sa.ForeignKey(
                "almacenes.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "producto_id",
            sa.Integer(),
            sa.ForeignKey(
                "productos.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "area_requerimiento_id",
            "almacen_id",
            "producto_id",
            name="uq_catalogo_req_producto",
        ),
    )
    op.create_index(
        "ix_catalogo_req_area",
        "catalogo_requerimiento_productos",
        ["area_requerimiento_id"],
    )
    op.create_index(
        "ix_catalogo_req_almacen",
        "catalogo_requerimiento_productos",
        ["almacen_id"],
    )
    op.create_index(
        "ix_catalogo_req_producto",
        "catalogo_requerimiento_productos",
        ["producto_id"],
    )
    op.create_index(
        "ix_catalogo_req_activo",
        "catalogo_requerimiento_productos",
        ["activo"],
    )

    op.create_table(
        "requerimientos",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "codigo",
            sa.String(length=30),
            nullable=False,
        ),
        sa.Column(
            "area_requerimiento_id",
            sa.Integer(),
            sa.ForeignKey(
                "areas_requerimiento.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "almacen_destino_id",
            sa.Integer(),
            sa.ForeignKey(
                "almacenes.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "proyecto_id",
            sa.Integer(),
            sa.ForeignKey(
                "proyectos.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "solicitante_usuario_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuarios.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "fecha",
            sa.Date(),
            nullable=False,
        ),
        sa.Column(
            "obra_frente",
            sa.String(length=200),
            nullable=True,
        ),
        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "estado_actual",
            sa.String(length=30),
            nullable=False,
            server_default="BORRADOR",
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "estado_actual IN ("
            "'BORRADOR', "
            "'ENVIADO', "
            "'EN_COTIZACION', "
            "'PENDIENTE_APROBACION', "
            "'APROBADO_PAGO', "
            "'PAGADO', "
            "'COMPRA_REGISTRADA', "
            "'CERRADO', "
            "'OBSERVADO', "
            "'RECHAZADO', "
            "'CANCELADO'"
            ")",
            name="ck_requerimiento_estado",
        ),
        sa.UniqueConstraint(
            "codigo",
            name="uq_requerimientos_codigo",
        ),
    )
    op.create_index(
        "ix_requerimientos_codigo",
        "requerimientos",
        ["codigo"],
    )
    op.create_index(
        "ix_requerimientos_area",
        "requerimientos",
        ["area_requerimiento_id"],
    )
    op.create_index(
        "ix_requerimientos_almacen",
        "requerimientos",
        ["almacen_destino_id"],
    )
    op.create_index(
        "ix_requerimientos_proyecto",
        "requerimientos",
        ["proyecto_id"],
    )
    op.create_index(
        "ix_requerimientos_solicitante",
        "requerimientos",
        ["solicitante_usuario_id"],
    )
    op.create_index(
        "ix_requerimientos_fecha",
        "requerimientos",
        ["fecha"],
    )
    op.create_index(
        "ix_requerimientos_estado",
        "requerimientos",
        ["estado_actual"],
    )

    op.create_table(
        "requerimiento_detalles",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "requerimiento_id",
            sa.Integer(),
            sa.ForeignKey(
                "requerimientos.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "producto_id",
            sa.Integer(),
            sa.ForeignKey(
                "productos.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "cantidad",
            sa.Numeric(18, 4),
            nullable=False,
        ),
        sa.Column(
            "descripcion_snapshot",
            sa.String(length=300),
            nullable=False,
        ),
        sa.Column(
            "marca_snapshot",
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            "unidad_snapshot",
            sa.String(length=30),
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
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "cantidad > 0",
            name="ck_req_det_cantidad",
        ),
    )
    op.create_index(
        "ix_req_det_requerimiento",
        "requerimiento_detalles",
        ["requerimiento_id"],
    )
    op.create_index(
        "ix_req_det_producto",
        "requerimiento_detalles",
        ["producto_id"],
    )

    op.create_table(
        "requerimiento_eventos",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "requerimiento_id",
            sa.Integer(),
            sa.ForeignKey(
                "requerimientos.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "tipo_evento",
            sa.String(length=40),
            nullable=False,
        ),
        sa.Column(
            "estado_anterior",
            sa.String(length=30),
            nullable=True,
        ),
        sa.Column(
            "estado_nuevo",
            sa.String(length=30),
            nullable=True,
        ),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuarios.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "comentario",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "entidad_tipo",
            sa.String(length=40),
            nullable=True,
        ),
        sa.Column(
            "entidad_id",
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_req_evento_requerimiento",
        "requerimiento_eventos",
        ["requerimiento_id"],
    )
    op.create_index(
        "ix_req_evento_tipo",
        "requerimiento_eventos",
        ["tipo_evento"],
    )
    op.create_index(
        "ix_req_evento_usuario",
        "requerimiento_eventos",
        ["usuario_id"],
    )
    op.create_index(
        "ix_req_evento_creado",
        "requerimiento_eventos",
        ["creado_en"],
    )

    op.create_table(
        "cotizaciones",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "requerimiento_id",
            sa.Integer(),
            sa.ForeignKey(
                "requerimientos.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "proveedor_id",
            sa.Integer(),
            sa.ForeignKey(
                "proveedores.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "numero",
            sa.String(length=80),
            nullable=True,
        ),
        sa.Column(
            "fecha",
            sa.Date(),
            nullable=False,
        ),
        sa.Column(
            "moneda",
            sa.String(length=3),
            nullable=False,
            server_default="PEN",
        ),
        sa.Column(
            "importe_total",
            sa.Numeric(18, 4),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "prioridad",
            sa.String(length=20),
            nullable=False,
            server_default="NORMAL",
        ),
        sa.Column(
            "motivo_prioridad",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "estado",
            sa.String(length=30),
            nullable=False,
            server_default="REGISTRADA",
        ),
        sa.Column(
            "usuario_cotizador_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuarios.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "observacion",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "prioridad IN ("
            "'NORMAL', "
            "'IMPORTANTE', "
            "'URGENTE'"
            ")",
            name="ck_cotizacion_prioridad",
        ),
        sa.CheckConstraint(
            "estado IN ("
            "'REGISTRADA', "
            "'PENDIENTE_REVISION', "
            "'APROBADA_PAGO', "
            "'OBSERVADA', "
            "'RECHAZADA', "
            "'PAGADA', "
            "'VENCIDA', "
            "'CANCELADA'"
            ")",
            name="ck_cotizacion_estado",
        ),
        sa.CheckConstraint(
            "importe_total >= 0",
            name="ck_cotizacion_total",
        ),
    )
    op.create_index(
        "ix_cotizaciones_requerimiento",
        "cotizaciones",
        ["requerimiento_id"],
    )
    op.create_index(
        "ix_cotizaciones_proveedor",
        "cotizaciones",
        ["proveedor_id"],
    )
    op.create_index(
        "ix_cotizaciones_numero",
        "cotizaciones",
        ["numero"],
    )
    op.create_index(
        "ix_cotizaciones_fecha",
        "cotizaciones",
        ["fecha"],
    )
    op.create_index(
        "ix_cotizaciones_prioridad",
        "cotizaciones",
        ["prioridad"],
    )
    op.create_index(
        "ix_cotizaciones_estado",
        "cotizaciones",
        ["estado"],
    )
    op.create_index(
        "ix_cotizaciones_usuario",
        "cotizaciones",
        ["usuario_cotizador_id"],
    )

    op.create_table(
        "cotizacion_detalles",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "cotizacion_id",
            sa.Integer(),
            sa.ForeignKey(
                "cotizaciones.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "requerimiento_detalle_id",
            sa.Integer(),
            sa.ForeignKey(
                "requerimiento_detalles.id",
                ondelete="RESTRICT",
            ),
            nullable=False,
        ),
        sa.Column(
            "cantidad",
            sa.Numeric(18, 4),
            nullable=False,
        ),
        sa.Column(
            "precio_unitario",
            sa.Numeric(18, 6),
            nullable=False,
        ),
        sa.Column(
            "subtotal",
            sa.Numeric(18, 4),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "cotizacion_id",
            "requerimiento_detalle_id",
            name="uq_cot_det_req_det",
        ),
        sa.CheckConstraint(
            "cantidad > 0",
            name="ck_cot_det_cantidad",
        ),
        sa.CheckConstraint(
            "precio_unitario >= 0",
            name="ck_cot_det_precio",
        ),
        sa.CheckConstraint(
            "subtotal >= 0",
            name="ck_cot_det_subtotal",
        ),
    )
    op.create_index(
        "ix_cot_det_cotizacion",
        "cotizacion_detalles",
        ["cotizacion_id"],
    )
    op.create_index(
        "ix_cot_det_req_detalle",
        "cotizacion_detalles",
        ["requerimiento_detalle_id"],
    )

    op.create_table(
        "cotizacion_archivos",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
        ),
        sa.Column(
            "cotizacion_id",
            sa.Integer(),
            sa.ForeignKey(
                "cotizaciones.id",
                ondelete="RESTRICT",
            ),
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
            nullable=False,
            server_default="1",
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "usuario_subida_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuarios.id",
                ondelete="SET NULL",
            ),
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
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "cotizacion_id",
            "version",
            name="uq_cot_archivo_version",
        ),
        sa.CheckConstraint(
            "tamano_bytes > 0",
            name="ck_cot_archivo_tamano",
        ),
    )
    op.create_index(
        "ix_cot_archivo_cotizacion",
        "cotizacion_archivos",
        ["cotizacion_id"],
    )
    op.create_index(
        "ix_cot_archivo_hash",
        "cotizacion_archivos",
        ["hash_sha256"],
    )
    op.create_index(
        "ix_cot_archivo_activo",
        "cotizacion_archivos",
        ["activo"],
    )
    op.create_index(
        "ix_cot_archivo_usuario",
        "cotizacion_archivos",
        ["usuario_subida_id"],
    )

    # -----------------------------------------------------
    # Areas preparadas.
    # Solo Constructoras y HSE quedan habilitadas.
    # -----------------------------------------------------
    if not generic_empty_installation(op.get_bind()):
        op.execute(
            sa.text(
                """
                INSERT INTO areas_requerimiento
                    (codigo, nombre, habilitada)
                VALUES
                    ('CONSTRUCTORAS', 'Constructoras', true),
                    ('HSE', 'HSE', true),
                    ('HABILITACIONES', 'Habilitaciones', false),
                    ('TESORERIA', 'Tesoreria', false),
                    ('PUERTAS', 'Puertas', false)
                """
            )
        )

    # -----------------------------------------------------
    # Destinos habilitados para la primera beta.
    # -----------------------------------------------------
    if not generic_empty_installation(op.get_bind()):
        op.execute(
            sa.text(
                """
                INSERT INTO areas_requerimiento_almacenes
                    (
                        area_requerimiento_id,
                        almacen_id,
                        activo
                    )
                SELECT
                    ar.id,
                    a.id,
                    true
                FROM areas_requerimiento ar
                JOIN almacenes a
                  ON (
                        ar.codigo = 'CONSTRUCTORAS'
                        AND a.codigo = 'ALM-001'
                     )
                  OR (
                        ar.codigo = 'HSE'
                        AND a.codigo IN (
                            'HSE-EPP',
                            'HSE-BOT',
                            'HSE-KIT'
                        )
                     )
                """
            )
        )

    # -----------------------------------------------------
    # Catalogo inicial:
    # toma la afiliacion actual producto/almacen,
    # NO la cantidad disponible.
    #
    # La columna de stock del Excel de requerimientos
    # no participa del flujo.
    # -----------------------------------------------------
    if not generic_empty_installation(op.get_bind()):
        op.execute(
            sa.text(
                """
                INSERT INTO catalogo_requerimiento_productos
                    (
                        area_requerimiento_id,
                        almacen_id,
                        producto_id,
                        activo
                    )
                SELECT DISTINCT
                    ara.area_requerimiento_id,
                    s.almacen_id,
                    s.producto_id,
                    true
                FROM stock_almacen s
                JOIN areas_requerimiento_almacenes ara
                  ON ara.almacen_id = s.almacen_id
                 AND ara.activo = true
                """
            )
        )


def downgrade() -> None:
    op.drop_index(
        "ix_cot_archivo_usuario",
        table_name="cotizacion_archivos",
    )
    op.drop_index(
        "ix_cot_archivo_activo",
        table_name="cotizacion_archivos",
    )
    op.drop_index(
        "ix_cot_archivo_hash",
        table_name="cotizacion_archivos",
    )
    op.drop_index(
        "ix_cot_archivo_cotizacion",
        table_name="cotizacion_archivos",
    )
    op.drop_table("cotizacion_archivos")

    op.drop_index(
        "ix_cot_det_req_detalle",
        table_name="cotizacion_detalles",
    )
    op.drop_index(
        "ix_cot_det_cotizacion",
        table_name="cotizacion_detalles",
    )
    op.drop_table("cotizacion_detalles")

    op.drop_index(
        "ix_cotizaciones_usuario",
        table_name="cotizaciones",
    )
    op.drop_index(
        "ix_cotizaciones_estado",
        table_name="cotizaciones",
    )
    op.drop_index(
        "ix_cotizaciones_prioridad",
        table_name="cotizaciones",
    )
    op.drop_index(
        "ix_cotizaciones_fecha",
        table_name="cotizaciones",
    )
    op.drop_index(
        "ix_cotizaciones_numero",
        table_name="cotizaciones",
    )
    op.drop_index(
        "ix_cotizaciones_proveedor",
        table_name="cotizaciones",
    )
    op.drop_index(
        "ix_cotizaciones_requerimiento",
        table_name="cotizaciones",
    )
    op.drop_table("cotizaciones")

    op.drop_index(
        "ix_req_evento_creado",
        table_name="requerimiento_eventos",
    )
    op.drop_index(
        "ix_req_evento_usuario",
        table_name="requerimiento_eventos",
    )
    op.drop_index(
        "ix_req_evento_tipo",
        table_name="requerimiento_eventos",
    )
    op.drop_index(
        "ix_req_evento_requerimiento",
        table_name="requerimiento_eventos",
    )
    op.drop_table("requerimiento_eventos")

    op.drop_index(
        "ix_req_det_producto",
        table_name="requerimiento_detalles",
    )
    op.drop_index(
        "ix_req_det_requerimiento",
        table_name="requerimiento_detalles",
    )
    op.drop_table("requerimiento_detalles")

    op.drop_index(
        "ix_requerimientos_estado",
        table_name="requerimientos",
    )
    op.drop_index(
        "ix_requerimientos_fecha",
        table_name="requerimientos",
    )
    op.drop_index(
        "ix_requerimientos_solicitante",
        table_name="requerimientos",
    )
    op.drop_index(
        "ix_requerimientos_proyecto",
        table_name="requerimientos",
    )
    op.drop_index(
        "ix_requerimientos_almacen",
        table_name="requerimientos",
    )
    op.drop_index(
        "ix_requerimientos_area",
        table_name="requerimientos",
    )
    op.drop_index(
        "ix_requerimientos_codigo",
        table_name="requerimientos",
    )
    op.drop_table("requerimientos")

    op.drop_index(
        "ix_catalogo_req_activo",
        table_name="catalogo_requerimiento_productos",
    )
    op.drop_index(
        "ix_catalogo_req_producto",
        table_name="catalogo_requerimiento_productos",
    )
    op.drop_index(
        "ix_catalogo_req_almacen",
        table_name="catalogo_requerimiento_productos",
    )
    op.drop_index(
        "ix_catalogo_req_area",
        table_name="catalogo_requerimiento_productos",
    )
    op.drop_table("catalogo_requerimiento_productos")

    op.drop_index(
        "ix_area_req_almacen_almacen",
        table_name="areas_requerimiento_almacenes",
    )
    op.drop_index(
        "ix_area_req_almacen_area",
        table_name="areas_requerimiento_almacenes",
    )
    op.drop_table("areas_requerimiento_almacenes")

    op.drop_index(
        "ix_areas_requerimiento_habilitada",
        table_name="areas_requerimiento",
    )
    op.drop_index(
        "ix_areas_requerimiento_codigo",
        table_name="areas_requerimiento",
    )
    op.drop_table("areas_requerimiento")
