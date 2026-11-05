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
    [
        ("activos.ver", "ADMIN", True),
        ("activos.ver", "ALMACEN", False),
        ("activos.ver", "CONSULTA", False),
        ("activos.ver", "CONTABILIDAD", False),
        ("activos.ver", "HSE", True),
        ("activos.ver", "PROVEEDOR", False),
    ],
)
def test_batch_v12_permission_matrix(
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


def test_batch_v12_permission_route_preserved():

    path = Path("app/api/activos_hse.py")

    tree = ast.parse(
        path.read_text(
            encoding="utf-8-sig"
        ),
        filename=str(path),
    )

    matches = [
        function
        for function in tree.body
        if isinstance(
            function,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
            ),
        )
        and function.name == "consultar_activos_hse"
    ]

    assert len(matches) == 1

    guards = [
        node
        for node in ast.walk(matches[0].args)
        if (
            isinstance(node, ast.Call)
            and call_name(node)
            in {
                "requerir_roles",
                "requerir_permiso",
            }
        )
    ]

    assert len(guards) == 1
    assert call_name(guards[0]) == "requerir_permiso"
    assert len(guards[0].args) == 1
    assert isinstance(
        guards[0].args[0],
        ast.Constant,
    )
    assert (
        guards[0].args[0].value
        == "activos.ver"
    )



def test_batch_v1_v2_v3_v4_v5_v6_v7_v8_v9_v10_v11_v12_permission_inventory_preserved():

    expected = {
        ("app/api/activos_hse.py", "consultar_activos_hse", "activos.ver"),
        (
            "app/api/control_documentario.py",
            "consultar_control_documentario",
            "movimientos.documentos.ver",
        ),
        (
            "app/api/checklists_hse.py",
            "consultar_checklists",
            "checklists.ver",
        ),
        (
            "app/api/compras.py",
            "listar_almacenes_compra",
            "catalogos.almacenes.ver",
        ),
        (
            "app/api/compras.py",
            "listar_historial_compras",
            "historial.ver",
        ),
        (
            "app/api/compras.py",
            "listar_unidades_compra",
            "catalogos.unidades.ver",
        ),
        (
            "app/api/cotizaciones.py",
            "listar_proveedores",
            "cotizaciones.catalogos.proveedores.ver",
        ),
        (
            "app/api/inventarios_fisicos.py",
            "listar_inventarios",
            "inventarios_fisicos.ver",
        ),
        (
            "app/api/maestros_epp.py",
            "consultar_productos_epp",
            "productos.ver",
        ),
        (
            "app/api/maestros_epp.py",
            "consultar_tipos_epp",
            "tipos.ver",
        ),
        (
            "app/api/movimientos.py",
            "listar_movimientos",
            "movimientos.ver",
        ),
        (
            "app/api/movimientos_financieros.py",
            "consultar_saldos",
            "contabilidad.movimientos.saldos.ver",
        ),
        (
            "app/api/movimientos_financieros.py",
            "listar_movimientos",
            "contabilidad.movimientos.ver",
        ),
        (
            "app/api/personal_matriz_epp.py",
            "consultar_cargos",
            "cargos.ver",
        ),
        (
            "app/api/personal_matriz_epp.py",
            "consultar_matrices",
            "matrices.ver",
        ),
        (
            "app/api/personal_matriz_epp.py",
            "consultar_trabajadores",
            "trabajadores.ver",
        ),
        (
            "app/api/reportes.py",
            "obtener_catalogos_reporte",
            "inventario.catalogos.ver",
        ),
        (
            "app/api/reportes.py",
            "obtener_reporte_inventario",
            "inventario.ver",
        ),
        (
            "app/api/requerimientos.py",
            "consultar_catalogos",
            "catalogos.ver",
        ),
        (
            "app/api/requerimientos.py",
            "consultar_productos_catalogo",
            "catalogos.productos.ver",
        ),
        (
            "app/api/requerimientos.py",
            "consultar_requerimientos",
            "requerimientos.ver",
        ),
        (
            "app/api/maar.py",
            "consultar_maars",
            "maar.ver",
        ),
    }

    actual = set()

    for path in Path("app/api").rglob("*.py"):

        tree = ast.parse(
            path.read_text(
                encoding="utf-8-sig"
            ),
            filename=str(path),
        )

        relative = path.as_posix()

        for function in tree.body:

            if not isinstance(
                function,
                (
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                ),
            ):
                continue

            for node in ast.walk(
                function.args
            ):

                if not (
                    isinstance(
                        node,
                        ast.Call,
                    )
                    and call_name(node)
                    == "requerir_permiso"
                ):
                    continue

                assert len(node.args) == 1
                assert isinstance(
                    node.args[0],
                    ast.Constant,
                )

                actual.add(
                    (
                        relative,
                        function.name,
                        node.args[0].value,
                    )
                )

    assert expected.issubset(actual)
