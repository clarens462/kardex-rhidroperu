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
    [('usuarios.ver', 'ADMIN', True), ('usuarios.ver', 'ALMACEN', False), ('usuarios.ver', 'CONSULTA', False), ('usuarios.ver', 'CONTABILIDAD', False), ('usuarios.ver', 'HSE', False), ('usuarios.ver', 'PROVEEDOR', False)],
)
def test_batch_v120_permission_matrix(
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


def test_batch_v120_permission_route_preserved():
    path = Path('app/api/usuarios.py')
    tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    matches = [function for function in tree.body if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) and function.name == 'listar_usuarios']
    assert len(matches) == 1
    guards = [node for node in ast.walk(matches[0].args) if isinstance(node, ast.Call) and call_name(node) in {'requerir_roles', 'requerir_permiso'}]
    assert len(guards) == 1
    assert call_name(guards[0]) == 'requerir_permiso'
    assert len(guards[0].args) == 1
    assert isinstance(guards[0].args[0], ast.Constant)
    assert guards[0].args[0].value == 'usuarios.ver'



def test_batch_v1_to_v120_permission_inventory_preserved():
    expected = {('app/api/activos_hse.py', 'asignar_o_trasladar_activo', 'activos.asignaciones.crear'), ('app/api/activos_hse.py', 'cerrar_asignacion', 'activos.cerrar_asignacion'), ('app/api/activos_hse.py', 'consultar_activo_hse', 'activos.ver'), ('app/api/activos_hse.py', 'consultar_activos_hse', 'activos.ver'), ('app/api/activos_hse.py', 'consultar_historial_activo', 'activos.historial.ver'), ('app/api/activos_hse.py', 'modificar_activo_hse', 'activos.editar'), ('app/api/activos_hse.py', 'registrar_activo_hse', 'activos.crear'), ('app/api/ajustes.py', 'crear_ajuste_negativo', 'negativos.crear'), ('app/api/ajustes.py', 'crear_ajuste_positivo', 'positivos.crear'), ('app/api/ajustes.py', 'simular_ajuste_negativo', 'negativos.simular'), ('app/api/ajustes.py', 'simular_ajuste_positivo', 'positivos.simular'), ('app/api/anulaciones.py', 'anular_movimiento_api', 'movimientos.anular'), ('app/api/auditoria.py', 'listar_auditoria', 'auditoria.ver'), ('app/api/checklists_hse.py', 'consultar_checklist', 'checklists.ver'), ('app/api/checklists_hse.py', 'consultar_checklists', 'checklists.ver'), ('app/api/checklists_hse.py', 'modificar_checklist', 'checklists.editar'), ('app/api/checklists_hse.py', 'modificar_item', 'items.editar'), ('app/api/checklists_hse.py', 'registrar_checklist', 'checklists.crear'), ('app/api/checklists_hse.py', 'registrar_item', 'checklists.items.crear'), ('app/api/compras.py', 'crear_compra', 'compras.crear'), ('app/api/compras.py', 'crear_compra_desde_cotizacion_pagada', 'compras.crear'), ('app/api/compras.py', 'crear_compra_desde_pago_oc', 'compras.crear'), ('app/api/compras.py', 'crear_producto_catalogo_compra', 'catalogos.productos.crear'), ('app/api/compras.py', 'crear_proveedor_catalogo_compra', 'catalogos.proveedores.crear'), ('app/api/compras.py', 'listar_almacenes_compra', 'catalogos.almacenes.ver'), ('app/api/compras.py', 'listar_historial_compras', 'historial.ver'), ('app/api/compras.py', 'listar_productos_compra', 'compras.catalogos.productos.ver'), ('app/api/compras.py', 'listar_proveedores_compra', 'cotizaciones.catalogos.proveedores.ver'), ('app/api/compras.py', 'listar_unidades_compra', 'catalogos.unidades.ver'), ('app/api/compras.py', 'simular_compra', 'compras.simular'), ('app/api/control_documentario.py', 'consultar_control_documentario', 'movimientos.documentos.ver'), ('app/api/control_documentario.py', 'revisar_documentacion', 'movimientos.revision.editar'), ('app/api/cotizaciones.py', 'aprobar_para_pago', 'cotizaciones.aprobar_pago'), ('app/api/cotizaciones.py', 'consultar_cotizacion', 'cotizaciones.ver'), ('app/api/cotizaciones.py', 'crear_proveedor', 'cotizaciones.catalogos.proveedores.crear'), ('app/api/cotizaciones.py', 'enviar_revision', 'requerimientos.cotizaciones.enviar_revision'), ('app/api/cotizaciones.py', 'listar_cotizaciones', 'requerimientos.cotizaciones.ver'), ('app/api/cotizaciones.py', 'listar_proveedores', 'cotizaciones.catalogos.proveedores.ver'), ('app/api/cotizaciones.py', 'registrar_cotizacion', 'requerimientos.cotizaciones.crear'), ('app/api/cotizaciones.py', 'subir_archivo', 'cotizaciones.archivo.crear'), ('app/api/cotizaciones.py', 'ver_archivo', 'cotizaciones.archivo.ver'), ('app/api/devoluciones.py', 'crear_devolucion', 'devoluciones.crear'), ('app/api/devoluciones.py', 'simular_devolucion', 'devoluciones.simular'), ('app/api/documentos_compra.py', 'consultar_documentos_compra', 'movimientos.documentos.ver'), ('app/api/documentos_compra.py', 'obtener_archivo_documento', 'documentos.archivo.ver'), ('app/api/documentos_compra.py', 'subir_documento', 'movimientos.documentos.crear'), ('app/api/entregas.py', 'anular_entrega_registrada', 'movimientos.anular'), ('app/api/entregas.py', 'crear_entrega', 'movimientos.entregas.crear'), ('app/api/entregas.py', 'simular_entrega', 'movimientos.entregas.simular'), ('app/api/epp.py', 'crear_entrega_epp', 'entregas.crear'), ('app/api/epp.py', 'obtener_dotacion_epp', 'trabajadores.dotacion.ver'), ('app/api/epp.py', 'obtener_historial_epp', 'trabajadores.historial.ver'), ('app/api/evidencias_maar.py', 'consultar_evidencias_maar', 'maar.evidencias.ver'), ('app/api/evidencias_maar.py', 'obtener_archivo_evidencia', 'maar.evidencias.archivo.ver'), ('app/api/evidencias_maar.py', 'subir_evidencia_maar', 'maar.evidencias.crear'), ('app/api/inspecciones_hse.py', 'consultar_inspeccion', 'inspecciones.ver'), ('app/api/inspecciones_hse.py', 'consultar_inspecciones_activo', 'activos.inspecciones.ver'), ('app/api/inspecciones_hse.py', 'crear_inspeccion', 'inspecciones.crear'), ('app/api/inventarios_fisicos.py', 'analizar_inventario', 'inventarios_fisicos.analizar'), ('app/api/inventarios_fisicos.py', 'cancelar_inventario', 'inventarios_fisicos.cancelar'), ('app/api/inventarios_fisicos.py', 'cerrar_inventario', 'inventarios_fisicos.cerrar'), ('app/api/inventarios_fisicos.py', 'crear_inventario', 'inventarios_fisicos.crear'), ('app/api/inventarios_fisicos.py', 'guardar_conteos', 'inventarios_fisicos.conteos.editar'), ('app/api/inventarios_fisicos.py', 'iniciar_inventario', 'inventarios_fisicos.iniciar'), ('app/api/inventarios_fisicos.py', 'listar_inventarios', 'inventarios_fisicos.ver'), ('app/api/inventarios_fisicos.py', 'obtener_inventario', 'inventarios_fisicos.ver'), ('app/api/inventarios_fisicos.py', 'simular_cierre_inventario', 'inventarios_fisicos.cerrar.simular'), ('app/api/inventarios_fisicos.py', 'volver_conteo', 'inventarios_fisicos.volver_conteo'), ('app/api/maar.py', 'anular_reporte_maar', 'maar.anular'), ('app/api/maar.py', 'cerrar_reporte_maar', 'maar.cerrar'), ('app/api/maar.py', 'consultar_maar', 'maar.ver'), ('app/api/maar.py', 'consultar_maars', 'maar.ver'), ('app/api/maar.py', 'consultar_seguimientos', 'maar.seguimientos.ver'), ('app/api/maar.py', 'registrar_maar', 'maar.crear'), ('app/api/maar.py', 'registrar_seguimiento', 'maar.seguimientos.crear'), ('app/api/maestros_epp.py', 'consultar_productos_epp', 'productos.ver'), ('app/api/maestros_epp.py', 'consultar_tipos_epp', 'tipos.ver'), ('app/api/maestros_epp.py', 'modificar_producto_epp', 'productos.editar'), ('app/api/maestros_epp.py', 'modificar_tipo_epp', 'tipos.editar'), ('app/api/maestros_epp.py', 'registrar_producto_epp', 'productos.crear'), ('app/api/maestros_epp.py', 'registrar_tipo_epp', 'tipos.crear'), ('app/api/movimientos.py', 'listar_movimientos', 'movimientos.ver'), ('app/api/movimientos.py', 'listar_proveedores_movimiento', 'inventario.catalogos.ver'), ('app/api/movimientos.py', 'obtener_movimiento', 'movimientos.ver'), ('app/api/movimientos_financieros.py', 'consultar_movimiento', 'contabilidad.movimientos.ver'), ('app/api/movimientos_financieros.py', 'consultar_pago_cotizacion', 'cotizaciones.pago.ver'), ('app/api/movimientos_financieros.py', 'consultar_saldos', 'contabilidad.movimientos.saldos.ver'), ('app/api/movimientos_financieros.py', 'listar_movimientos', 'contabilidad.movimientos.ver'), ('app/api/movimientos_financieros.py', 'pagar_cotizacion', 'cotizaciones.pago.crear'), ('app/api/movimientos_financieros.py', 'registrar_movimiento', 'contabilidad.movimientos.crear'), ('app/api/movimientos_financieros.py', 'subir_evidencia', 'contabilidad.movimientos.evidencia.crear'), ('app/api/movimientos_financieros.py', 'ver_evidencia', 'contabilidad.movimientos.evidencia.ver'), ('app/api/ordenes_compra.py', 'aprobar_oc', 'ordenes_compra.aprobar'), ('app/api/ordenes_compra.py', 'consultar_orden_compra', 'ordenes_compra.ver'), ('app/api/ordenes_compra.py', 'crear_nueva_version_oc', 'ordenes_compra.nueva_version'), ('app/api/ordenes_compra.py', 'crear_orden_compra', 'cotizaciones.orden_compra.crear'), ('app/api/ordenes_compra.py', 'descargar_pdf_orden_compra', 'ordenes_compra.pdf.ver'), ('app/api/ordenes_compra.py', 'enviar_oc_aprobacion', 'ordenes_compra.enviar_aprobacion'), ('app/api/ordenes_compra.py', 'enviar_oc_proveedor', 'ordenes_compra.enviar_proveedor'), ('app/api/ordenes_compra.py', 'listar_ordenes_compra', 'cotizaciones.ordenes_compra.ver'), ('app/api/pagos_orden_compra.py', 'consultar_pagos_orden_compra', 'ordenes_compra.pagos.ver'), ('app/api/pagos_orden_compra.py', 'pagar_orden_compra', 'ordenes_compra.pagos.crear'), ('app/api/personal_matriz_epp.py', 'consultar_cargos', 'cargos.ver'), ('app/api/personal_matriz_epp.py', 'consultar_matrices', 'matrices.ver'), ('app/api/personal_matriz_epp.py', 'consultar_trabajadores', 'trabajadores.ver'), ('app/api/personal_matriz_epp.py', 'modificar_cargo', 'cargos.editar'), ('app/api/personal_matriz_epp.py', 'modificar_detalle_matriz', 'matrices.detalles.editar'), ('app/api/personal_matriz_epp.py', 'modificar_matriz', 'matrices.editar'), ('app/api/personal_matriz_epp.py', 'modificar_trabajador', 'trabajadores.editar'), ('app/api/personal_matriz_epp.py', 'registrar_cargo', 'cargos.crear'), ('app/api/personal_matriz_epp.py', 'registrar_detalle_matriz', 'matrices.detalles.crear'), ('app/api/personal_matriz_epp.py', 'registrar_matriz', 'matrices.crear'), ('app/api/personal_matriz_epp.py', 'registrar_trabajador', 'trabajadores.crear'), ('app/api/proyectos.py', 'actualizar_estado_proyecto', 'proyectos.estado.editar'), ('app/api/proyectos.py', 'editar_nombre_proyecto', 'proyectos.editar'), ('app/api/proyectos.py', 'registrar_proyecto', 'proyectos.crear'), ('app/api/reportes.py', 'obtener_catalogos_reporte', 'inventario.catalogos.ver'), ('app/api/reportes.py', 'obtener_reporte_inventario', 'inventario.ver'), ('app/api/reposiciones_hse.py', 'consultar_estado_reposicion', 'detalles.ver'), ('app/api/reposiciones_hse.py', 'crear_reposicion_hse', 'reposiciones.crear'), ('app/api/requerimientos.py', 'consultar_catalogos', 'catalogos.ver'), ('app/api/requerimientos.py', 'consultar_productos_catalogo', 'catalogos.productos.ver'), ('app/api/requerimientos.py', 'consultar_requerimiento', 'requerimientos.ver'), ('app/api/requerimientos.py', 'consultar_requerimientos', 'requerimientos.ver'), ('app/api/requerimientos.py', 'enviar', 'requerimientos.enviar'), ('app/api/requerimientos.py', 'registrar_requerimiento', 'requerimientos.crear'), ('app/api/stock.py', 'actualizar_stock_minimo', 'stock.minimo.editar'), ('app/api/usuarios.py', 'cambiar_estado_usuario', 'usuarios.estado.editar'), ('app/api/usuarios.py', 'listar_usuarios', 'usuarios.ver'), ('app/api/usuarios.py', 'registrar_usuario', 'usuarios.crear')}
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




























































































































































































































































































































def test_scoped_target_v120():
    tree=ast.parse(
        Path(
            'app/api/usuarios.py'
        ).read_text(
            encoding='utf-8-sig'
        )
    )

    fn=next(
        node
        for node in tree.body
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        )
        and node.name==
            'listar_usuarios'
    )

    routes=[
        node
        for node in fn.decorator_list
        if isinstance(
            node,
            ast.Call,
        )
        and isinstance(
            node.func,
            ast.Attribute,
        )
        and node.func.attr==
            'get'
    ]

    assert len(routes)==1

    assert (
        ast.literal_eval(
            routes[0].args[0]
        )
        ==
        ''
    )

    guards=[
        node
        for node in ast.walk(
            fn.args
        )
        if isinstance(
            node,
            ast.Call,
        )
        and call_name(node)
            =='requerir_permiso'
    ]

    assert len(guards)==1

    assert (
        ast.literal_eval(
            guards[0].args[0]
        )
        ==
        'usuarios.ver'
    )

    assert not any(
        isinstance(
            node,
            ast.Call,
        )
        and call_name(node)
            =='requerir_roles'
        for node in ast.walk(
            fn.args
        )
    )

    attrs=[
        node.attr
        for statement in fn.body
        for node in ast.walk(
            statement
        )
        if isinstance(
            node,
            ast.Attribute,
        )
        and isinstance(
            node.value,
            ast.Name,
        )
        and node.value.id==
            'usuario_actual'
    ]

    assert attrs == []

    services=[
        node
        for statement in fn.body
        for node in ast.walk(
            statement
        )
        if isinstance(
            node,
            ast.Call,
        )
        and call_name(node)==
            'scalars'
    ]

    assert len(services)==1

    assert (
        ast.dump(
            services[0],
            include_attributes=False,
        )
        ==
        "Call(func=Attribute(value=Name(id='db', ctx=Load()), attr='scalars', ctx=Load()), args=[Call(func=Attribute(value=Call(func=Attribute(value=Call(func=Name(id='select', ctx=Load()), args=[Name(id='Usuario', ctx=Load())]), attr='where', ctx=Load()), args=[Compare(left=Attribute(value=Name(id='Usuario', ctx=Load()), attr='tenant_id', ctx=Load()), ops=[Eq()], comparators=[Name(id='tenant_id', ctx=Load())])]), attr='order_by', ctx=Load()), args=[Attribute(value=Name(id='Usuario', ctx=Load()), attr='nombre', ctx=Load()), Attribute(value=Name(id='Usuario', ctx=Load()), attr='id', ctx=Load())])])"
    )
