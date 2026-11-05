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


ALLOWED_ROLES = {
    "ADMIN",
    "ALMACEN",
    "CONSULTA",
}


CASES = [
    pytest.param(
        role_code,
        role_code in ALLOWED_ROLES,
        id=(
            "historial.ver-"
            + role_code
        ),
    )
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
            -970000
            - ALL_ROLES.index(
                role_code
            )
        ),
        username=(
            "batchv31_"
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
        "role_code",
        "expected",
    ),
    CASES,
)
def test_batch_v3_historial_permission_matrix(
    db,
    role_code,
    expected,
):

    principal = principal_for_role(
        db,
        role_code,
    )

    dependency = requerir_permiso(
        "historial.ver"
    )

    if expected:

        assert (
            dependency(
                db=db,
                usuario=principal,
            )
            is principal
        )

        return

    with pytest.raises(
        HTTPException
    ) as error:

        dependency(
            db=db,
            usuario=principal,
        )

    assert error.value.status_code == 403


def call_name(
    call,
):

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


def test_batch_v3_permission_route_preserved():

    expected = (
        "app/api/compras.py",
        "listar_historial_compras",
        "historial.ver",
    )

    actual = set()

    for path in Path(
        "app/api"
    ).rglob("*.py"):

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

            role_calls = []
            permission_calls = []

            for node in ast.walk(
                function.args
            ):

                if not isinstance(
                    node,
                    ast.Call,
                ):
                    continue

                name = call_name(
                    node
                )

                if name == "requerir_roles":
                    role_calls.append(
                        node
                    )

                if name == "requerir_permiso":
                    permission_calls.append(
                        node
                    )

            if (
                relative,
                function.name,
            ) == expected[:2]:

                assert len(
                    role_calls
                ) == 0

                assert len(
                    permission_calls
                ) == 1

            for call in permission_calls:

                assert len(
                    call.args
                ) == 1

                assert isinstance(
                    call.args[0],
                    ast.Constant,
                )

                actual.add(
                    (
                        relative,
                        function.name,
                        call.args[0].value,
                    )
                )

    assert expected in actual



def test_batch_v1_v2_v3_permission_inventory_preserved():

    expected = {
        (
            "app/api/compras.py",
            "listar_unidades_compra",
            "catalogos.unidades.ver",
        ),
        (
            "app/api/compras.py",
            "listar_historial_compras",
            "historial.ver",
        ),
        (
            "app/api/maestros_epp.py",
            "consultar_tipos_epp",
            "tipos.ver",
        ),
        (
            "app/api/maestros_epp.py",
            "consultar_productos_epp",
            "productos.ver",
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
    }

    actual = set()

    for path in Path(
        "app/api"
    ).rglob("*.py"):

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
                    and call_name(
                        node
                    )
                    == "requerir_permiso"
                ):
                    continue

                assert len(
                    node.args
                ) == 1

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

    assert expected.issubset(
        actual
    )
