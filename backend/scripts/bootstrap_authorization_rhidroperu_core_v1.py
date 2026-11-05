from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(BACKEND_ROOT),
    )

# Settings currently resolves backend runtime
# configuration relative to the process cwd.
# Deployment scripts therefore anchor cwd to backend
# before importing app.database.connection.
os.chdir(BACKEND_ROOT)


from sqlalchemy import text

from app.database.connection import engine


TENANT_CODE = "RHIDROPERU"
TENANT_NAME = "rhidroperu"

CORE_AREAS = (
    ("ADMINISTRACION", "Administracion"),
    (
        "PROVEEDORES_EXTERNOS",
        "PROVEEDORES EXTERNOS",
    ),
)

CANONICAL_ROLES = (
    "ADMIN",
    "ALMACEN",
    "CONSULTA",
    "CONTABILIDAD",
    "HSE",
    "PROVEEDOR",
)

ROLE_PERMISSION_PAIRS = (('ADMIN', 'activos.asignaciones.crear'),
 ('ADMIN', 'activos.cerrar_asignacion'),
 ('ADMIN', 'activos.crear'),
 ('ADMIN', 'activos.editar'),
 ('ADMIN', 'activos.historial.ver'),
 ('ADMIN', 'activos.inspecciones.ver'),
 ('ADMIN', 'activos.ver'),
 ('ADMIN', 'auditoria.ver'),
 ('ADMIN', 'cargos.crear'),
 ('ADMIN', 'cargos.editar'),
 ('ADMIN', 'cargos.ver'),
 ('ADMIN', 'catalogos.almacenes.ver'),
 ('ADMIN', 'catalogos.productos.crear'),
 ('ADMIN', 'catalogos.productos.ver'),
 ('ADMIN', 'catalogos.proveedores.crear'),
 ('ADMIN', 'catalogos.proveedores.ver'),
 ('ADMIN', 'catalogos.unidades.ver'),
 ('ADMIN', 'catalogos.ver'),
 ('ADMIN', 'checklists.crear'),
 ('ADMIN', 'checklists.editar'),
 ('ADMIN', 'checklists.items.crear'),
 ('ADMIN', 'checklists.ver'),
 ('ADMIN', 'compras.catalogos.productos.ver'),
 ('ADMIN', 'compras.crear'),
 ('ADMIN', 'compras.simular'),
 ('ADMIN', 'contabilidad.movimientos.crear'),
 ('ADMIN', 'contabilidad.movimientos.evidencia.crear'),
 ('ADMIN', 'contabilidad.movimientos.evidencia.ver'),
 ('ADMIN', 'contabilidad.movimientos.saldos.ver'),
 ('ADMIN', 'contabilidad.movimientos.ver'),
 ('ADMIN', 'cotizaciones.aprobar_pago'),
 ('ADMIN', 'cotizaciones.archivo.crear'),
 ('ADMIN', 'cotizaciones.archivo.ver'),
 ('ADMIN', 'cotizaciones.catalogos.proveedores.crear'),
 ('ADMIN', 'cotizaciones.catalogos.proveedores.ver'),
 ('ADMIN', 'cotizaciones.orden_compra.crear'),
 ('ADMIN', 'cotizaciones.ordenes_compra.ver'),
 ('ADMIN', 'cotizaciones.pago.crear'),
 ('ADMIN', 'cotizaciones.pago.ver'),
 ('ADMIN', 'cotizaciones.ver'),
 ('ADMIN', 'detalles.ver'),
 ('ADMIN', 'devoluciones.crear'),
 ('ADMIN', 'devoluciones.simular'),
 ('ADMIN', 'documentos.archivo.ver'),
 ('ADMIN', 'entregas.crear'),
 ('ADMIN', 'historial.ver'),
 ('ADMIN', 'inspecciones.crear'),
 ('ADMIN', 'inspecciones.ver'),
 ('ADMIN', 'inventario.catalogos.ver'),
 ('ADMIN', 'inventario.ver'),
 ('ADMIN', 'inventarios_fisicos.analizar'),
 ('ADMIN', 'inventarios_fisicos.cancelar'),
 ('ADMIN', 'inventarios_fisicos.cerrar'),
 ('ADMIN', 'inventarios_fisicos.cerrar.simular'),
 ('ADMIN', 'inventarios_fisicos.conteos.editar'),
 ('ADMIN', 'inventarios_fisicos.crear'),
 ('ADMIN', 'inventarios_fisicos.iniciar'),
 ('ADMIN', 'inventarios_fisicos.ver'),
 ('ADMIN', 'inventarios_fisicos.volver_conteo'),
 ('ADMIN', 'items.editar'),
 ('ADMIN', 'maar.anular'),
 ('ADMIN', 'maar.cerrar'),
 ('ADMIN', 'maar.crear'),
 ('ADMIN', 'maar.evidencias.archivo.ver'),
 ('ADMIN', 'maar.evidencias.crear'),
 ('ADMIN', 'maar.evidencias.ver'),
 ('ADMIN', 'maar.seguimientos.crear'),
 ('ADMIN', 'maar.seguimientos.ver'),
 ('ADMIN', 'maar.ver'),
 ('ADMIN', 'matrices.crear'),
 ('ADMIN', 'matrices.detalles.crear'),
 ('ADMIN', 'matrices.detalles.editar'),
 ('ADMIN', 'matrices.editar'),
 ('ADMIN', 'matrices.ver'),
 ('ADMIN', 'movimientos.anular'),
 ('ADMIN', 'movimientos.documentos.crear'),
 ('ADMIN', 'movimientos.documentos.ver'),
 ('ADMIN', 'movimientos.entregas.crear'),
 ('ADMIN', 'movimientos.entregas.simular'),
 ('ADMIN', 'movimientos.revision.editar'),
 ('ADMIN', 'movimientos.ver'),
 ('ADMIN', 'negativos.crear'),
 ('ADMIN', 'negativos.simular'),
 ('ADMIN', 'ordenes_compra.aprobar'),
 ('ADMIN', 'ordenes_compra.enviar_aprobacion'),
 ('ADMIN', 'ordenes_compra.enviar_proveedor'),
 ('ADMIN', 'ordenes_compra.nueva_version'),
 ('ADMIN', 'ordenes_compra.pagos.crear'),
 ('ADMIN', 'ordenes_compra.pagos.ver'),
 ('ADMIN', 'ordenes_compra.pdf.ver'),
 ('ADMIN', 'ordenes_compra.ver'),
 ('ADMIN', 'positivos.crear'),
 ('ADMIN', 'positivos.simular'),
 ('ADMIN', 'productos.crear'),
 ('ADMIN', 'productos.editar'),
 ('ADMIN', 'productos.ver'),
 ('ADMIN', 'proyectos.asignaciones.gestionar'),
 ('ADMIN', 'proyectos.crear'),
 ('ADMIN', 'proyectos.editar'),
 ('ADMIN', 'proyectos.estado.editar'),
 ('ADMIN', 'proyectos.ver'),
 ('ADMIN', 'reposiciones.crear'),
 ('ADMIN', 'requerimientos.cotizaciones.crear'),
 ('ADMIN', 'requerimientos.cotizaciones.enviar_revision'),
 ('ADMIN', 'requerimientos.cotizaciones.ver'),
 ('ADMIN', 'requerimientos.crear'),
 ('ADMIN', 'requerimientos.enviar'),
 ('ADMIN', 'requerimientos.ver'),
 ('ADMIN', 'stock.minimo.editar'),
 ('ADMIN', 'tipos.crear'),
 ('ADMIN', 'tipos.editar'),
 ('ADMIN', 'tipos.ver'),
 ('ADMIN', 'trabajadores.crear'),
 ('ADMIN', 'trabajadores.dotacion.ver'),
 ('ADMIN', 'trabajadores.editar'),
 ('ADMIN', 'trabajadores.historial.ver'),
 ('ADMIN', 'trabajadores.ver'),
 ('ADMIN', 'usuarios.crear'),
 ('ADMIN', 'usuarios.estado.editar'),
 ('ADMIN', 'usuarios.ver'),
 ('ALMACEN', 'catalogos.almacenes.ver'),
 ('ALMACEN', 'catalogos.productos.crear'),
 ('ALMACEN', 'catalogos.productos.ver'),
 ('ALMACEN', 'catalogos.proveedores.crear'),
 ('ALMACEN', 'catalogos.proveedores.ver'),
 ('ALMACEN', 'catalogos.unidades.ver'),
 ('ALMACEN', 'catalogos.ver'),
 ('ALMACEN', 'compras.catalogos.productos.ver'),
 ('ALMACEN', 'compras.crear'),
 ('ALMACEN', 'compras.simular'),
 ('ALMACEN', 'cotizaciones.archivo.crear'),
 ('ALMACEN', 'cotizaciones.archivo.ver'),
 ('ALMACEN', 'cotizaciones.catalogos.proveedores.crear'),
 ('ALMACEN', 'cotizaciones.catalogos.proveedores.ver'),
 ('ALMACEN', 'cotizaciones.orden_compra.crear'),
 ('ALMACEN', 'cotizaciones.ordenes_compra.ver'),
 ('ALMACEN', 'cotizaciones.ver'),
 ('ALMACEN', 'devoluciones.crear'),
 ('ALMACEN', 'devoluciones.simular'),
 ('ALMACEN', 'documentos.archivo.ver'),
 ('ALMACEN', 'historial.ver'),
 ('ALMACEN', 'inventario.catalogos.ver'),
 ('ALMACEN', 'inventario.ver'),
 ('ALMACEN', 'inventarios_fisicos.analizar'),
 ('ALMACEN', 'inventarios_fisicos.cancelar'),
 ('ALMACEN', 'inventarios_fisicos.cerrar'),
 ('ALMACEN', 'inventarios_fisicos.cerrar.simular'),
 ('ALMACEN', 'inventarios_fisicos.conteos.editar'),
 ('ALMACEN', 'inventarios_fisicos.crear'),
 ('ALMACEN', 'inventarios_fisicos.iniciar'),
 ('ALMACEN', 'inventarios_fisicos.ver'),
 ('ALMACEN', 'inventarios_fisicos.volver_conteo'),
 ('ALMACEN', 'movimientos.anular'),
 ('ALMACEN', 'movimientos.documentos.crear'),
 ('ALMACEN', 'movimientos.documentos.ver'),
 ('ALMACEN', 'movimientos.entregas.crear'),
 ('ALMACEN', 'movimientos.entregas.simular'),
 ('ALMACEN', 'movimientos.ver'),
 ('ALMACEN', 'negativos.crear'),
 ('ALMACEN', 'negativos.simular'),
 ('ALMACEN', 'ordenes_compra.enviar_aprobacion'),
 ('ALMACEN', 'ordenes_compra.enviar_proveedor'),
 ('ALMACEN', 'ordenes_compra.nueva_version'),
 ('ALMACEN', 'ordenes_compra.pdf.ver'),
 ('ALMACEN', 'ordenes_compra.ver'),
 ('ALMACEN', 'positivos.crear'),
 ('ALMACEN', 'positivos.simular'),
 ('ALMACEN', 'proyectos.crear'),
 ('ALMACEN', 'proyectos.editar'),
 ('ALMACEN', 'proyectos.estado.editar'),
 ('ALMACEN', 'proyectos.ver'),
 ('ALMACEN', 'requerimientos.cotizaciones.crear'),
 ('ALMACEN', 'requerimientos.cotizaciones.enviar_revision'),
 ('ALMACEN', 'requerimientos.cotizaciones.ver'),
 ('ALMACEN', 'requerimientos.crear'),
 ('ALMACEN', 'requerimientos.enviar'),
 ('ALMACEN', 'requerimientos.ver'),
 ('ALMACEN', 'stock.minimo.editar'),
 ('CONSULTA', 'catalogos.productos.ver'),
 ('CONSULTA', 'catalogos.proveedores.ver'),
 ('CONSULTA', 'catalogos.ver'),
 ('CONSULTA', 'cotizaciones.archivo.ver'),
 ('CONSULTA', 'cotizaciones.ordenes_compra.ver'),
 ('CONSULTA', 'cotizaciones.ver'),
 ('CONSULTA', 'historial.ver'),
 ('CONSULTA', 'inventario.catalogos.ver'),
 ('CONSULTA', 'inventario.ver'),
 ('CONSULTA', 'inventarios_fisicos.ver'),
 ('CONSULTA', 'movimientos.ver'),
 ('CONSULTA', 'ordenes_compra.pdf.ver'),
 ('CONSULTA', 'ordenes_compra.ver'),
 ('CONSULTA', 'proyectos.ver'),
 ('CONSULTA', 'requerimientos.cotizaciones.ver'),
 ('CONSULTA', 'requerimientos.crear'),
 ('CONSULTA', 'requerimientos.enviar'),
 ('CONSULTA', 'requerimientos.ver'),
 ('CONTABILIDAD', 'catalogos.productos.ver'),
 ('CONTABILIDAD', 'catalogos.ver'),
 ('CONTABILIDAD', 'contabilidad.movimientos.crear'),
 ('CONTABILIDAD', 'contabilidad.movimientos.evidencia.crear'),
 ('CONTABILIDAD', 'contabilidad.movimientos.evidencia.ver'),
 ('CONTABILIDAD', 'contabilidad.movimientos.saldos.ver'),
 ('CONTABILIDAD', 'contabilidad.movimientos.ver'),
 ('CONTABILIDAD', 'cotizaciones.aprobar_pago'),
 ('CONTABILIDAD', 'cotizaciones.archivo.ver'),
 ('CONTABILIDAD', 'cotizaciones.ordenes_compra.ver'),
 ('CONTABILIDAD', 'cotizaciones.pago.crear'),
 ('CONTABILIDAD', 'cotizaciones.pago.ver'),
 ('CONTABILIDAD', 'cotizaciones.ver'),
 ('CONTABILIDAD', 'documentos.archivo.ver'),
 ('CONTABILIDAD', 'movimientos.documentos.ver'),
 ('CONTABILIDAD', 'movimientos.revision.editar'),
 ('CONTABILIDAD', 'ordenes_compra.aprobar'),
 ('CONTABILIDAD', 'ordenes_compra.pagos.crear'),
 ('CONTABILIDAD', 'ordenes_compra.pagos.ver'),
 ('CONTABILIDAD', 'ordenes_compra.pdf.ver'),
 ('CONTABILIDAD', 'ordenes_compra.ver'),
 ('CONTABILIDAD', 'proyectos.ver'),
 ('CONTABILIDAD', 'requerimientos.cotizaciones.ver'),
 ('CONTABILIDAD', 'requerimientos.crear'),
 ('CONTABILIDAD', 'requerimientos.enviar'),
 ('CONTABILIDAD', 'requerimientos.ver'),
 ('HSE', 'activos.asignaciones.crear'),
 ('HSE', 'activos.cerrar_asignacion'),
 ('HSE', 'activos.crear'),
 ('HSE', 'activos.editar'),
 ('HSE', 'activos.historial.ver'),
 ('HSE', 'activos.inspecciones.ver'),
 ('HSE', 'activos.ver'),
 ('HSE', 'cargos.crear'),
 ('HSE', 'cargos.editar'),
 ('HSE', 'cargos.ver'),
 ('HSE', 'catalogos.almacenes.ver'),
 ('HSE', 'catalogos.productos.ver'),
 ('HSE', 'catalogos.proveedores.ver'),
 ('HSE', 'catalogos.unidades.ver'),
 ('HSE', 'catalogos.ver'),
 ('HSE', 'checklists.crear'),
 ('HSE', 'checklists.editar'),
 ('HSE', 'checklists.items.crear'),
 ('HSE', 'checklists.ver'),
 ('HSE', 'compras.catalogos.productos.ver'),
 ('HSE', 'compras.crear'),
 ('HSE', 'compras.simular'),
 ('HSE', 'cotizaciones.archivo.crear'),
 ('HSE', 'cotizaciones.archivo.ver'),
 ('HSE', 'cotizaciones.catalogos.proveedores.crear'),
 ('HSE', 'cotizaciones.catalogos.proveedores.ver'),
 ('HSE', 'cotizaciones.orden_compra.crear'),
 ('HSE', 'cotizaciones.ordenes_compra.ver'),
 ('HSE', 'cotizaciones.ver'),
 ('HSE', 'detalles.ver'),
 ('HSE', 'documentos.archivo.ver'),
 ('HSE', 'entregas.crear'),
 ('HSE', 'inspecciones.crear'),
 ('HSE', 'inspecciones.ver'),
 ('HSE', 'inventarios_fisicos.analizar'),
 ('HSE', 'inventarios_fisicos.cancelar'),
 ('HSE', 'inventarios_fisicos.cerrar'),
 ('HSE', 'inventarios_fisicos.cerrar.simular'),
 ('HSE', 'inventarios_fisicos.conteos.editar'),
 ('HSE', 'inventarios_fisicos.crear'),
 ('HSE', 'inventarios_fisicos.iniciar'),
 ('HSE', 'inventarios_fisicos.ver'),
 ('HSE', 'inventarios_fisicos.volver_conteo'),
 ('HSE', 'items.editar'),
 ('HSE', 'maar.anular'),
 ('HSE', 'maar.cerrar'),
 ('HSE', 'maar.crear'),
 ('HSE', 'maar.evidencias.archivo.ver'),
 ('HSE', 'maar.evidencias.crear'),
 ('HSE', 'maar.evidencias.ver'),
 ('HSE', 'maar.seguimientos.crear'),
 ('HSE', 'maar.seguimientos.ver'),
 ('HSE', 'maar.ver'),
 ('HSE', 'matrices.crear'),
 ('HSE', 'matrices.detalles.crear'),
 ('HSE', 'matrices.detalles.editar'),
 ('HSE', 'matrices.editar'),
 ('HSE', 'matrices.ver'),
 ('HSE', 'movimientos.documentos.crear'),
 ('HSE', 'movimientos.documentos.ver'),
 ('HSE', 'ordenes_compra.enviar_aprobacion'),
 ('HSE', 'ordenes_compra.enviar_proveedor'),
 ('HSE', 'ordenes_compra.nueva_version'),
 ('HSE', 'ordenes_compra.pdf.ver'),
 ('HSE', 'ordenes_compra.ver'),
 ('HSE', 'productos.crear'),
 ('HSE', 'productos.editar'),
 ('HSE', 'productos.ver'),
 ('HSE', 'proyectos.ver'),
 ('HSE', 'reposiciones.crear'),
 ('HSE', 'requerimientos.cotizaciones.crear'),
 ('HSE', 'requerimientos.cotizaciones.enviar_revision'),
 ('HSE', 'requerimientos.cotizaciones.ver'),
 ('HSE', 'requerimientos.crear'),
 ('HSE', 'requerimientos.enviar'),
 ('HSE', 'requerimientos.ver'),
 ('HSE', 'tipos.crear'),
 ('HSE', 'tipos.editar'),
 ('HSE', 'tipos.ver'),
 ('HSE', 'trabajadores.crear'),
 ('HSE', 'trabajadores.dotacion.ver'),
 ('HSE', 'trabajadores.editar'),
 ('HSE', 'trabajadores.historial.ver'),
 ('HSE', 'trabajadores.ver'))

EXPECTED_ROLE_COUNTS = {
    "ADMIN": 118,
    "ALMACEN": 57,
    "CONSULTA": 17,
    "CONTABILIDAD": 25,
    "HSE": 83,
    "PROVEEDOR": 0,
}


def quote_schema(schema: str) -> str:

    if not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]*",
        schema,
    ):
        raise RuntimeError(
            "Unsafe schema name."
        )

    return '"' + schema + '"'


def main() -> None:

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--schema",
        default="public",
    )

    parser.add_argument(
        "--expected-db",
        default=None,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    schema = args.schema
    quoted = quote_schema(schema)

    if not args.apply:

        print(
            "DRY_RUN = YES"
        )

        print(
            "TENANT = RHIDROPERU"
        )

        print(
            "CORE_AREAS = 2"
        )

        print(
            "CANONICAL_ROLES = 6"
        )

        print(
            "ROLE_PERMISSION_PAIRS = 306"
        )

        print(
            "PUBLIC_WRITE = NO"
        )

        return

    with engine.begin() as conn:

        current_db = conn.execute(
            text(
                "SELECT current_database()"
            )
        ).scalar_one()

        if (
            schema == "public"
            and args.expected_db is None
        ):
            raise RuntimeError(
                "--expected-db is required "
                "for public writes."
            )

        if (
            args.expected_db is not None
            and current_db
            != args.expected_db
        ):
            raise RuntimeError(
                "Connected database does not "
                "match --expected-db."
            )

        conn.exec_driver_sql(
            f"SET LOCAL search_path "
            f"TO {quoted}"
        )

        required_tables = {
            "tenants",
            "areas_organizacionales",
            "roles",
            "permisos",
            "asignaciones_permiso",
            "alcances_permiso",
        }

        existing_tables = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = :schema
                    """
                ),
                {
                    "schema": schema,
                },
            )
        }

        missing = sorted(
            required_tables
            - existing_tables
        )

        if missing:
            raise RuntimeError(
                "Authorization foundation "
                "missing tables: "
                + ",".join(missing)
            )

        permission_count = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM permisos
                    """
                )
            ).scalar_one()
        )

        if permission_count != 121:
            raise RuntimeError(
                "Expected 121 permissions."
            )

        stock_permission_count = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM permisos
                    WHERE codigo = 'stock.ver'
                    """
                )
            ).scalar_one()
        )

        if stock_permission_count != 1:
            raise RuntimeError(
                "stock.ver catalog row missing."
            )

        tenant_id = conn.execute(
            text(
                """
                INSERT INTO tenants
                    (
                        codigo,
                        nombre,
                        activo
                    )
                VALUES
                    (
                        :code,
                        :name,
                        true
                    )
                ON CONFLICT (codigo)
                DO UPDATE SET
                    nombre = EXCLUDED.nombre,
                    activo = true
                RETURNING id
                """
            ),
            {
                "code": TENANT_CODE,
                "name": TENANT_NAME,
            },
        ).scalar_one()

        for code, name in CORE_AREAS:

            conn.execute(
                text(
                    """
                    INSERT INTO areas_organizacionales
                        (
                            tenant_id,
                            codigo,
                            nombre,
                            activo
                        )
                    VALUES
                        (
                            :tenant,
                            :code,
                            :name,
                            true
                        )
                    ON CONFLICT (
                        tenant_id,
                        codigo
                    )
                    DO UPDATE SET
                        nombre = EXCLUDED.nombre,
                        activo = true
                    """
                ),
                {
                    "tenant": tenant_id,
                    "code": code,
                    "name": name,
                },
            )

        role_ids = {}

        for role_code in CANONICAL_ROLES:

            role_ids[role_code] = (
                conn.execute(
                    text(
                        """
                        INSERT INTO roles
                            (
                                tenant_id,
                                codigo,
                                nombre,
                                es_sistema,
                                activo
                            )
                        VALUES
                            (
                                :tenant,
                                :code,
                                :name,
                                true,
                                true
                            )
                        ON CONFLICT (
                            tenant_id,
                            codigo
                        )
                        DO UPDATE SET
                            nombre =
                                EXCLUDED.nombre,
                            es_sistema = true,
                            activo = true
                        RETURNING id
                        """
                    ),
                    {
                        "tenant": tenant_id,
                        "code": role_code,
                        "name": role_code,
                    },
                ).scalar_one()
            )

        permission_ids = {
            row[0]: int(row[1])
            for row in conn.execute(
                text(
                    """
                    SELECT codigo, id
                    FROM permisos
                    """
                )
            )
        }

        for (
            role_code,
            permission_code,
        ) in ROLE_PERMISSION_PAIRS:

            role_id = role_ids[
                role_code
            ]

            permission_id = permission_ids[
                permission_code
            ]

            existing = conn.execute(
                text(
                    """
                    SELECT
                        id,
                        scope_mode,
                        activo
                    FROM asignaciones_permiso
                    WHERE rol_id = :role
                      AND permiso_id =
                          :permission
                    """
                ),
                {
                    "role": role_id,
                    "permission":
                        permission_id,
                },
            ).one_or_none()

            if existing is None:

                conn.execute(
                    text(
                        """
                        INSERT INTO
                            asignaciones_permiso
                            (
                                permiso_id,
                                rol_id,
                                activo,
                                scope_mode
                            )
                        VALUES
                            (
                                :permission,
                                :role,
                                true,
                                'GLOBAL'
                            )
                        """
                    ),
                    {
                        "permission":
                            permission_id,
                        "role":
                            role_id,
                    },
                )

                continue

            if existing[1] != "GLOBAL":

                raise RuntimeError(
                    "Existing compatibility "
                    "grant is not GLOBAL: "
                    + role_code
                    + " / "
                    + permission_code
                )

            if existing[2] is not True:

                raise RuntimeError(
                    "Existing compatibility "
                    "grant is inactive: "
                    + role_code
                    + " / "
                    + permission_code
                )

            scope_count = int(
                conn.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM alcances_permiso
                        WHERE
                            asignacion_permiso_id
                            = :assignment
                        """
                    ),
                    {
                        "assignment":
                            existing[0],
                    },
                ).scalar_one()
            )

            if scope_count != 0:

                raise RuntimeError(
                    "GLOBAL compatibility grant "
                    "has resource scopes."
                )

        protected_roles = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM roles
                    WHERE tenant_id = :tenant
                      AND codigo = ANY(:codes)
                      AND es_sistema = true
                      AND activo = true
                    """
                ),
                {
                    "tenant": tenant_id,
                    "codes":
                        list(CANONICAL_ROLES),
                },
            ).scalar_one()
        )

        if protected_roles != 6:
            raise RuntimeError(
                "Canonical roles are not all "
                "protected with es_sistema=true."
            )

        grant_rows = list(
            conn.execute(
                text(
                    """
                    SELECT
                        r.codigo,
                        p.codigo,
                        ap.scope_mode
                    FROM asignaciones_permiso ap
                    JOIN roles r
                      ON r.id = ap.rol_id
                    JOIN permisos p
                      ON p.id = ap.permiso_id
                    WHERE r.tenant_id = :tenant
                    ORDER BY
                        r.codigo,
                        p.codigo
                    """
                ),
                {
                    "tenant": tenant_id,
                },
            )
        )

        if len(grant_rows) != 306:
            raise RuntimeError(
                "Expected exactly 306 "
                "role grants."
            )

        actual_pairs = {
            (
                row[0],
                row[1],
            )
            for row in grant_rows
        }

        if actual_pairs != set(
            ROLE_PERMISSION_PAIRS
        ):
            raise RuntimeError(
                "Persisted role grants differ "
                "from approved matrix."
            )

        if any(
            row[2] != "GLOBAL"
            for row in grant_rows
        ):
            raise RuntimeError(
                "Compatibility scope_mode "
                "must be GLOBAL."
            )

        stock_grants = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM asignaciones_permiso ap
                    JOIN permisos p
                      ON p.id = ap.permiso_id
                    WHERE p.codigo = 'stock.ver'
                    """
                )
            ).scalar_one()
        )

        provider_grants = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM asignaciones_permiso ap
                    JOIN roles r
                      ON r.id = ap.rol_id
                    WHERE r.tenant_id = :tenant
                      AND r.codigo =
                          'PROVEEDOR'
                    """
                ),
                {
                    "tenant": tenant_id,
                },
            ).scalar_one()
        )

        if stock_grants != 0:
            raise RuntimeError(
                "stock.ver must not receive "
                "legacy role grants."
            )

        if provider_grants != 0:
            raise RuntimeError(
                "PROVEEDOR must have zero "
                "derived role grants."
            )

    print(
        "CORE_BOOTSTRAP = PASS"
    )

    print(
        "TENANT = RHIDROPERU"
    )

    print(
        "CORE_AREAS = 2"
    )

    print(
        "CANONICAL_ROLES = 6"
    )

    print(
        "CANONICAL_ROLES_ES_SISTEMA = TRUE"
    )

    print(
        "ROLE_PERMISSION_GRANTS = 306"
    )

    print(
        "COMPATIBILITY_SCOPE_MODE = GLOBAL"
    )

    print(
        "STOCK_VER_ROLE_GRANTS = 0"
    )

    print(
        "PROVEEDOR_ROLE_GRANTS = 0"
    )


if __name__ == "__main__":
    main()
