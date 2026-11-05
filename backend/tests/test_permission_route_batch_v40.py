from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_permiso
from app.database.connection import engine


ALL_ROLES = (
    "ADMIN",
    "ALMACEN",
    "CONSULTA",
    "CONTABILIDAD",
    "HSE",
    "PROVEEDOR",
)


TARGETS = (
    (
        "inventario.catalogos.ver",
        {
            "ADMIN",
            "ALMACEN",
            "CONSULTA",
        },
    ),
    (
        "catalogos.productos.ver",
        {
            "ADMIN",
            "ALMACEN",
            "CONSULTA",
            "CONTABILIDAD",
            "HSE",
        },
    ),
    (
        "checklists.ver",
        {
            "ADMIN",
            "HSE",
        },
    ),
    (
        "movimientos.ver",
        {
            "ADMIN",
            "ALMACEN",
            "CONSULTA",
        },
    ),
)


CASES = [
    pytest.param(
        permission,
        role_code,
        role_code in roles,
        id=permission + "-" + role_code,
    )
    for permission, roles in TARGETS
    for role_code in ALL_ROLES
]


@pytest.fixture()
def db():

    connection = engine.connect()

    session = Session(
        bind=connection,
        expire_on_commit=False,
    )

    try:
        yield session

    finally:
        session.close()
        connection.close()


def principal_for_role(
    db,
    role_code,
):

    row = db.execute(
        text(
            """
            SELECT
                r.id AS role_id,
                r.codigo,
                r.tenant_id,
                MIN(a.id) AS area_id
            FROM public.roles r
            JOIN public.areas_organizacionales a
              ON a.tenant_id = r.tenant_id
             AND a.activo = true
            WHERE r.codigo = :role_code
              AND r.activo = true
            GROUP BY
                r.id,
                r.codigo,
                r.tenant_id
            """
        ),
        {
            "role_code":
                role_code,
        },
    ).mappings().one()

    return SimpleNamespace(
        id=(
            -1900000
            - ALL_ROLES.index(
                role_code
            )
        ),
        username=(
            "batchv6_"
            + role_code.lower()
        ),
        activo=True,
        tenant_id=int(
            row[
                "tenant_id"
            ]
        ),
        area_organizacional_id=int(
            row[
                "area_id"
            ]
        ),
        rol_id=int(
            row[
                "role_id"
            ]
        ),
        rol=str(
            row[
                "codigo"
            ]
        ),
        proveedor_id=None,
    )


@pytest.mark.parametrize(
    (
        "permission_code",
        "role_code",
        "expected",
    ),
    [('cotizaciones.catalogos.proveedores.ver', 'ADMIN', True), ('cotizaciones.catalogos.proveedores.ver', 'ALMACEN', True), ('cotizaciones.catalogos.proveedores.ver', 'CONSULTA', False), ('cotizaciones.catalogos.proveedores.ver', 'CONTABILIDAD', False), ('cotizaciones.catalogos.proveedores.ver', 'HSE', True), ('cotizaciones.catalogos.proveedores.ver', 'PROVEEDOR', False)],
)
def test_batch_v40_permission_matrix(
    db,
    permission_code,
    role_code,
    expected,
):

    principal = principal_for_role(
        db,
        role_code,
    )

    before = dict(
        vars(
            principal
        )
    )

    dependency = requerir_permiso(
        permission_code
    )

    if expected:

        result = dependency(
            db=db,
            usuario=principal,
        )

        assert result is principal
        assert dict(vars(principal)) == before
        assert principal.rol == role_code
        return

    with pytest.raises(
        HTTPException
    ) as error:

        dependency(
            db=db,
            usuario=principal,
        )

    assert error.value.status_code == 403
    assert dict(vars(principal)) == before
    assert principal.rol == role_code



def call_name(call):

    if isinstance(
        call.func,
        ast.Name,
    ):
        return call.func.id

    if isinstance(
        call.func,
        ast.Attribute,
    ):
        return call.func.attr

    return ""


def test_batch_v40_permission_route_preserved():
    path = Path('app/api/compras.py')
    tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    matches = [function for function in tree.body if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) and function.name == 'listar_proveedores_compra']
    assert len(matches) == 1
    guards = [node for node in ast.walk(matches[0].args) if isinstance(node, ast.Call) and call_name(node) in {'requerir_roles', 'requerir_permiso'}]
    assert len(guards) == 1
    assert call_name(guards[0]) == 'requerir_permiso'
    assert len(guards[0].args) == 1
    assert isinstance(guards[0].args[0], ast.Constant)
    assert guards[0].args[0].value == 'cotizaciones.catalogos.proveedores.ver'



def test_batch_v1_to_v40_permission_inventory_preserved():
    expected = {('app/api/activos_hse.py', 'consultar_activo_hse', 'activos.ver'), ('app/api/activos_hse.py', 'consultar_activos_hse', 'activos.ver'), ('app/api/activos_hse.py', 'consultar_historial_activo', 'activos.historial.ver'), ('app/api/checklists_hse.py', 'consultar_checklist', 'checklists.ver'), ('app/api/checklists_hse.py', 'consultar_checklists', 'checklists.ver'), ('app/api/compras.py', 'listar_almacenes_compra', 'catalogos.almacenes.ver'), ('app/api/compras.py', 'listar_historial_compras', 'historial.ver'), ('app/api/compras.py', 'listar_proveedores_compra', 'cotizaciones.catalogos.proveedores.ver'), ('app/api/compras.py', 'listar_unidades_compra', 'catalogos.unidades.ver'), ('app/api/control_documentario.py', 'consultar_control_documentario', 'movimientos.documentos.ver'), ('app/api/cotizaciones.py', 'consultar_cotizacion', 'cotizaciones.ver'), ('app/api/cotizaciones.py', 'listar_cotizaciones', 'requerimientos.cotizaciones.ver'), ('app/api/cotizaciones.py', 'listar_proveedores', 'cotizaciones.catalogos.proveedores.ver'), ('app/api/cotizaciones.py', 'ver_archivo', 'cotizaciones.archivo.ver'), ('app/api/documentos_compra.py', 'obtener_archivo_documento', 'documentos.archivo.ver'), ('app/api/epp.py', 'obtener_dotacion_epp', 'trabajadores.dotacion.ver'), ('app/api/epp.py', 'obtener_historial_epp', 'trabajadores.historial.ver'), ('app/api/evidencias_maar.py', 'consultar_evidencias_maar', 'maar.evidencias.ver'), ('app/api/evidencias_maar.py', 'obtener_archivo_evidencia', 'maar.evidencias.archivo.ver'), ('app/api/inspecciones_hse.py', 'consultar_inspeccion', 'inspecciones.ver'), ('app/api/inspecciones_hse.py', 'consultar_inspecciones_activo', 'activos.inspecciones.ver'), ('app/api/inventarios_fisicos.py', 'listar_inventarios', 'inventarios_fisicos.ver'), ('app/api/inventarios_fisicos.py', 'obtener_inventario', 'inventarios_fisicos.ver'), ('app/api/maar.py', 'consultar_maar', 'maar.ver'), ('app/api/maar.py', 'consultar_maars', 'maar.ver'), ('app/api/maar.py', 'consultar_seguimientos', 'maar.seguimientos.ver'), ('app/api/maestros_epp.py', 'consultar_productos_epp', 'productos.ver'), ('app/api/maestros_epp.py', 'consultar_tipos_epp', 'tipos.ver'), ('app/api/movimientos.py', 'listar_movimientos', 'movimientos.ver'), ('app/api/movimientos.py', 'listar_proveedores_movimiento', 'inventario.catalogos.ver'), ('app/api/movimientos.py', 'obtener_movimiento', 'movimientos.ver'), ('app/api/movimientos_financieros.py', 'consultar_movimiento', 'contabilidad.movimientos.ver'), ('app/api/movimientos_financieros.py', 'consultar_pago_cotizacion', 'cotizaciones.pago.ver'), ('app/api/movimientos_financieros.py', 'consultar_saldos', 'contabilidad.movimientos.saldos.ver'), ('app/api/movimientos_financieros.py', 'listar_movimientos', 'contabilidad.movimientos.ver'), ('app/api/movimientos_financieros.py', 'ver_evidencia', 'contabilidad.movimientos.evidencia.ver'), ('app/api/ordenes_compra.py', 'consultar_orden_compra', 'ordenes_compra.ver'), ('app/api/ordenes_compra.py', 'descargar_pdf_orden_compra', 'ordenes_compra.pdf.ver'), ('app/api/ordenes_compra.py', 'listar_ordenes_compra', 'cotizaciones.ordenes_compra.ver'), ('app/api/pagos_orden_compra.py', 'consultar_pagos_orden_compra', 'ordenes_compra.pagos.ver'), ('app/api/personal_matriz_epp.py', 'consultar_cargos', 'cargos.ver'), ('app/api/personal_matriz_epp.py', 'consultar_matrices', 'matrices.ver'), ('app/api/personal_matriz_epp.py', 'consultar_trabajadores', 'trabajadores.ver'), ('app/api/reportes.py', 'obtener_catalogos_reporte', 'inventario.catalogos.ver'), ('app/api/reportes.py', 'obtener_reporte_inventario', 'inventario.ver'), ('app/api/reposiciones_hse.py', 'consultar_estado_reposicion', 'detalles.ver'), ('app/api/requerimientos.py', 'consultar_catalogos', 'catalogos.ver'), ('app/api/requerimientos.py', 'consultar_productos_catalogo', 'catalogos.productos.ver'), ('app/api/requerimientos.py', 'consultar_requerimiento', 'requerimientos.ver'), ('app/api/requerimientos.py', 'consultar_requerimientos', 'requerimientos.ver')}
    actual = set()
    for path in Path('app/api').rglob('*.py'):
        tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
        relative = path.as_posix()
        for function in tree.body:
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(function.args):
                if not (isinstance(node, ast.Call) and call_name(node) == 'requerir_permiso'):
                    continue
                assert len(node.args) == 1
                assert isinstance(node.args[0], ast.Constant)
                actual.add((relative, function.name, node.args[0].value))
    assert expected.issubset(actual)





























def test_scoped_target_v40():
    tree = ast.parse(Path('app/api/compras.py').read_text(encoding='utf-8-sig'))
    targets = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'listar_proveedores_compra']
    assert len(targets) == 1
    fn = targets[0]
    routes = [n for n in fn.decorator_list if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and (n.func.attr == 'get')]
    assert len(routes) == 1 and ast.literal_eval(routes[0].args[0]) == '/catalogos/proveedores'
    guards = [n for n in ast.walk(fn.args) if isinstance(n, ast.Call) and call_name(n) == 'requerir_permiso']
    assert len(guards) == 1 and ast.literal_eval(guards[0].args[0]) == 'cotizaciones.catalogos.proveedores.ver'
    assert not any((isinstance(n, ast.Call) and call_name(n) == 'requerir_roles' for n in ast.walk(fn.args)))
    selects = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and call_name(n) == 'select']
    assert len(selects) == 1 and ast.unparse(selects[0].args[0]) == 'Proveedor'
    assert any((isinstance(n, ast.Call) and call_name(n) == 'scalars' for n in ast.walk(fn)))
    assert not any((isinstance(n, ast.Call) and call_name(n) in {'add', 'flush', 'commit', 'delete'} for n in ast.walk(fn)))
    assert [n.attr for statement in fn.body for n in ast.walk(statement) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and (n.value.id == 'usuario')] == []
    hold_tree = ast.parse(Path('app/api/proyectos.py').read_text(encoding='utf-8-sig'))
    hold = next((n for n in hold_tree.body if isinstance(n, ast.FunctionDef) and n.name == 'listar_proyectos'))
    # Owner 2026-10-13: HOLD transferred to the stronger composed/ASGI resource contract.
    project_guards = [n for n in ast.walk(hold.args) if isinstance(n,ast.Call) and call_name(n)=='requerir_permiso']
    assert len(project_guards)==1 and ast.literal_eval(project_guards[0].args[0])=='proyectos.ver'
    project_policy = {k.arg:ast.literal_eval(k.value) for k in project_guards[0].keywords}
    assert set(project_policy['roles_permitidos'])=={'ADMIN','ALMACEN','HSE','CONTABILIDAD','CONSULTA'}
    assert project_policy['validar_query_antes'] is True
