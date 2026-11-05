from __future__ import annotations

import inspect
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.dependencies import (
    requerir_roles,
    requerir_usuario_proveedor,
)
from app.database.connection import engine
from app.models.usuario import Usuario
from app.services.permission import evaluar_permiso


@pytest.fixture()
def db():
    connection = engine.connect()
    outer_transaction = connection.begin()

    session = Session(
        bind=connection,
        expire_on_commit=False,
    )

    try:
        yield session

    finally:
        session.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


@pytest.fixture()
def admin(
    db: Session,
) -> Usuario:
    return db.scalar(
        select(
            Usuario
        ).where(
            Usuario.username
            == "admin"
        )
    )


@pytest.fixture()
def provider(
    db: Session,
) -> Usuario:
    return db.scalar(
        select(
            Usuario
        ).where(
            Usuario.username
            == "alfaco_test"
        )
    )


def _stock_permission_id(
    db: Session,
) -> int:
    return int(
        db.execute(
            text(
                """
                SELECT id
                FROM public.permisos
                WHERE codigo = 'stock.ver'
                """
            )
        ).scalar_one()
    )


def _insert_permission(
    db: Session,
    *,
    active: bool = True,
) -> tuple[int, str]:
    code = (
        "shadow.test."
        + uuid.uuid4().hex
    )

    permission_id = int(
        db.execute(
            text(
                """
                INSERT INTO public.permisos (
                    codigo,
                    descripcion,
                    origen,
                    activo
                )
                VALUES (
                    :code,
                    'Shadow resolver transactional test',
                    'SYSTEM_DEFINED',
                    :active
                )
                RETURNING id
                """
            ),
            {
                "code":
                    code,
                "active":
                    active,
            },
        ).scalar_one()
    )

    return (
        permission_id,
        code,
    )


def _insert_user_assignment(
    db: Session,
    *,
    permission_id: int,
    user_id: int,
    scope_mode: str,
    active: bool = True,
) -> int:
    return int(
        db.execute(
            text(
                """
                INSERT INTO public.asignaciones_permiso (
                    permiso_id,
                    usuario_id,
                    activo,
                    scope_mode
                )
                VALUES (
                    :permission_id,
                    :user_id,
                    :active,
                    :scope_mode
                )
                RETURNING id
                """
            ),
            {
                "permission_id":
                    permission_id,
                "user_id":
                    user_id,
                "active":
                    active,
                "scope_mode":
                    scope_mode,
            },
        ).scalar_one()
    )


def _insert_scope(
    db: Session,
    *,
    assignment_id: int,
    permission_id: int,
    resource_type: str,
    resource_key: str,
) -> None:
    db.execute(
        text(
            """
            INSERT INTO public.alcances_permiso (
                asignacion_permiso_id,
                permiso_id,
                tipo_recurso,
                recurso_clave
            )
            VALUES (
                :assignment_id,
                :permission_id,
                :resource_type,
                :resource_key
            )
            """
        ),
        {
            "assignment_id":
                assignment_id,
            "permission_id":
                permission_id,
            "resource_type":
                resource_type,
            "resource_key":
                resource_key,
        },
    )


def _role_global_permission(
    db: Session,
    user: Usuario,
) -> str:
    return str(
        db.execute(
            text(
                """
                SELECT p.codigo
                FROM public.permisos p
                JOIN public.asignaciones_permiso ap
                  ON ap.permiso_id = p.id
                WHERE ap.rol_id = :role_id
                  AND ap.usuario_id IS NULL
                  AND ap.activo = true
                  AND ap.scope_mode = 'GLOBAL'
                  AND p.activo = true
                  AND p.codigo <> 'stock.ver'
                ORDER BY p.codigo
                LIMIT 1
                """
            ),
            {
                "role_id":
                    user.rol_id,
            },
        ).scalar_one()
    )


def _tenant_resolver(
    tenant_id: int,
):
    def resolver(
        db: Session,
        resource_type: str,
        resource_key: str,
    ) -> int:
        del db
        del resource_type
        del resource_key

        return tenant_id

    return resolver


def test_prt_001_role_global_allow(
    db: Session,
    admin: Usuario,
):
    code = _role_global_permission(
        db,
        admin,
    )

    decision = evaluar_permiso(
        db,
        admin,
        code,
    )

    assert decision.permitido is True
    assert decision.fuente == "ROLE"
    assert decision.scope_mode == "GLOBAL"
    assert decision.razon == "ALLOW_GLOBAL"


def test_prt_002_missing_assignment_deny(
    db: Session,
    admin: Usuario,
):
    _, code = _insert_permission(
        db,
        active=True,
    )

    decision = evaluar_permiso(
        db,
        admin,
        code,
    )

    assert decision.permitido is False
    assert decision.razon == "NO_ASSIGNMENT"


def test_prt_003_missing_permission_deny(
    db: Session,
    admin: Usuario,
):
    decision = evaluar_permiso(
        db,
        admin,
        "shadow.missing."
        + uuid.uuid4().hex,
    )

    assert decision.permitido is False
    assert decision.razon == "PERMISSION_MISSING"


def test_prt_004_inactive_permission_deny(
    db: Session,
    admin: Usuario,
):
    _, code = _insert_permission(
        db,
        active=False,
    )

    decision = evaluar_permiso(
        db,
        admin,
        code,
    )

    assert decision.permitido is False
    assert decision.razon == "PERMISSION_INACTIVE"


def test_prt_005_inactive_assignment_deny(
    db: Session,
    admin: Usuario,
):
    permission_id, code = _insert_permission(
        db,
        active=True,
    )

    _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="GLOBAL",
        active=False,
    )

    decision = evaluar_permiso(
        db,
        admin,
        code,
    )

    assert decision.permitido is False
    assert decision.razon == "NO_ASSIGNMENT"


def test_prt_006_direct_user_global_allow(
    db: Session,
    admin: Usuario,
):
    permission_id = _stock_permission_id(
        db
    )

    _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="GLOBAL",
    )

    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
    )

    assert decision.permitido is True
    assert decision.fuente == "USER"
    assert decision.scope_mode == "GLOBAL"


def test_prt_007_role_plus_user_union_allow(
    db: Session,
    admin: Usuario,
):
    code = _role_global_permission(
        db,
        admin,
    )

    permission_id = int(
        db.execute(
            text(
                """
                SELECT id
                FROM public.permisos
                WHERE codigo = :code
                """
            ),
            {
                "code":
                    code,
            },
        ).scalar_one()
    )

    _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="GLOBAL",
    )

    decision = evaluar_permiso(
        db,
        admin,
        code,
    )

    assert decision.permitido is True
    assert decision.fuente in {
        "USER",
        "ROLE",
    }


def test_prt_008_global_with_scope_rows_fail_closed(
    db: Session,
    admin: Usuario,
):
    permission_id = _stock_permission_id(
        db
    )

    assignment_id = _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="GLOBAL",
    )

    _insert_scope(
        db,
        assignment_id=assignment_id,
        permission_id=permission_id,
        resource_type="almacen",
        resource_key="1",
    )

    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
    )

    assert decision.permitido is False
    assert (
        decision.razon
        == "GLOBAL_SCOPE_ROWS_INCONSISTENT"
    )


def test_prt_009_restricted_without_resource_context_deny(
    db: Session,
    admin: Usuario,
):
    permission_id = _stock_permission_id(
        db
    )

    _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="RESTRICTED",
    )

    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
    )

    assert decision.permitido is False
    assert decision.razon == "RESOURCE_CONTEXT_REQUIRED"


def test_prt_010_restricted_zero_scopes_deny(
    db: Session,
    admin: Usuario,
):
    permission_id = _stock_permission_id(
        db
    )

    _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="RESTRICTED",
    )

    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
        recurso_tipo="almacen",
        recurso_clave="1",
        resolver_tenant_recurso=_tenant_resolver(
            admin.tenant_id
        ),
    )

    assert decision.permitido is False
    assert decision.razon == "RESTRICTED_SCOPE_MISSING"


def test_prt_011_undeclared_resource_type_deny(
    db: Session,
    admin: Usuario,
):
    permission_id = _stock_permission_id(
        db
    )

    _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="RESTRICTED",
    )

    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
        recurso_tipo="proyecto",
        recurso_clave="1",
        resolver_tenant_recurso=_tenant_resolver(
            admin.tenant_id
        ),
    )

    assert decision.permitido is False
    assert decision.razon == "RESOURCE_TYPE_UNDECLARED"


def test_prt_012_restricted_exact_scope_allow(
    db: Session,
    admin: Usuario,
):
    permission_id = _stock_permission_id(
        db
    )

    assignment_id = _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="RESTRICTED",
    )

    _insert_scope(
        db,
        assignment_id=assignment_id,
        permission_id=permission_id,
        resource_type="almacen",
        resource_key="1",
    )

    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
        recurso_tipo="almacen",
        recurso_clave="1",
        resolver_tenant_recurso=_tenant_resolver(
            admin.tenant_id
        ),
    )

    assert decision.permitido is True
    assert decision.fuente == "USER"
    assert decision.scope_mode == "RESTRICTED"
    assert decision.razon == "ALLOW_RESTRICTED"


def test_prt_013_restricted_resource_key_mismatch_deny(
    db: Session,
    admin: Usuario,
):
    permission_id = _stock_permission_id(
        db
    )

    assignment_id = _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="RESTRICTED",
    )

    _insert_scope(
        db,
        assignment_id=assignment_id,
        permission_id=permission_id,
        resource_type="almacen",
        resource_key="1",
    )

    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
        recurso_tipo="almacen",
        recurso_clave="999999",
        resolver_tenant_recurso=_tenant_resolver(
            admin.tenant_id
        ),
    )

    assert decision.permitido is False
    assert decision.razon == "RESOURCE_SCOPE_MISMATCH"


def test_prt_014_resource_without_tenant_resolver_deny(
    db: Session,
    admin: Usuario,
):
    permission_id = _stock_permission_id(
        db
    )

    assignment_id = _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="RESTRICTED",
    )

    _insert_scope(
        db,
        assignment_id=assignment_id,
        permission_id=permission_id,
        resource_type="almacen",
        resource_key="1",
    )

    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
        recurso_tipo="almacen",
        recurso_clave="1",
    )

    assert decision.permitido is False
    assert decision.razon == "RESOURCE_RESOLVER_MISSING"


def test_prt_015_inactive_current_user_deny(
    db: Session,
    admin: Usuario,
):
    admin.activo = False

    decision = evaluar_permiso(
        db,
        admin,
        _role_global_permission(
            db,
            admin,
        ),
    )

    assert decision.permitido is False
    assert decision.razon == "USER_INACTIVE"


def test_prt_016_inactive_membership_targets_fail_closed(
    db: Session,
    admin: Usuario,
):
    cases = (
        (
            "tenants",
            admin.tenant_id,
            "TENANT_INACTIVE_OR_MISSING",
        ),
        (
            "areas_organizacionales",
            admin.area_organizacional_id,
            "AREA_INACTIVE_OR_MISSING",
        ),
        (
            "roles",
            admin.rol_id,
            "ROLE_INACTIVE_OR_MISSING",
        ),
    )

    code = _role_global_permission(
        db,
        admin,
    )

    user_id = admin.id

    for (
        table_name,
        row_id,
        expected_reason,
    ) in cases:

        savepoint = db.begin_nested()

        try:
            db.execute(
                text(
                    f"""
                    UPDATE public.{table_name}
                    SET activo = false
                    WHERE id = :row_id
                    """
                ),
                {
                    "row_id":
                        row_id,
                },
            )

            db.flush()
            db.expire_all()

            current_user = db.get(
                Usuario,
                user_id,
            )

            decision = evaluar_permiso(
                db,
                current_user,
                code,
            )

            assert decision.permitido is False
            assert decision.razon == expected_reason

        finally:
            savepoint.rollback()
            db.expire_all()


def test_prt_017_stock_ver_current_baseline_deny(
    db: Session,
    admin: Usuario,
):
    decision = evaluar_permiso(
        db,
        admin,
        "stock.ver",
    )

    assert decision.permitido is False
    assert decision.razon == "NO_ASSIGNMENT"


def test_prt_018_proveedor_receives_no_inferred_grants(
    db: Session,
    provider: Usuario,
):
    admin_user = db.scalar(
        select(
            Usuario
        ).where(
            Usuario.username
            == "admin"
        )
    )

    code = _role_global_permission(
        db,
        admin_user,
    )

    decision = evaluar_permiso(
        db,
        provider,
        code,
    )

    assert decision.permitido is False
    assert decision.razon == "NO_ASSIGNMENT"

    provider_source = inspect.getsource(
        requerir_usuario_proveedor
    )

    assert "requerir_roles" in provider_source
    assert "PROVEEDOR" in provider_source


def test_prt_019_legacy_role_guard_checks_canonical_authority(
    db: Session,
    admin: Usuario,
):
    source = inspect.getsource(
        requerir_roles
    )

    # Owner decision D (2026-10-13): rol_id is authoritative, rol checked
    # compatibility. Preserve the guard contract with a stronger negative test.
    assert "resolver_rol_efectivo" in source
    assert "roles" in source
    guard = requerir_roles("ADMIN")
    assert guard(db=db, usuario=admin) is admin
    original = admin.rol
    try:
        admin.rol = "PROVEEDOR"
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as error:
            guard(db=db, usuario=admin)
        assert error.value.status_code == 403
    finally:
        admin.rol = original


def test_prt_020_current_db_grant_change_visible_without_new_jwt(
    db: Session,
    admin: Usuario,
):
    before = evaluar_permiso(
        db,
        admin,
        "stock.ver",
    )

    assert before.permitido is False

    permission_id = _stock_permission_id(
        db
    )

    _insert_user_assignment(
        db,
        permission_id=permission_id,
        user_id=admin.id,
        scope_mode="GLOBAL",
    )

    db.flush()

    after = evaluar_permiso(
        db,
        admin,
        "stock.ver",
    )

    assert after.permitido is True
    assert after.fuente == "USER"
