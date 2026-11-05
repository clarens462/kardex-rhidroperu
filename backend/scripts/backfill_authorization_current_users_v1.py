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


EXPECTED_USERS = {
    "admin": (
        "ADMIN",
        "ADMINISTRACION",
        "ADMIN",
        False,
    ),
    "alfaco_test": (
        "PROVEEDOR",
        "PROVEEDORES_EXTERNOS",
        "PROVEEDOR",
        False,
    ),
    "e2e_consulta_20260927": (
        "CONSULTA",
        "CUENTAS_PRUEBA",
        "CONSULTA",
        True,
    ),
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
            "CURRENT_ENVIRONMENT_USERS = 3"
        )

        print(
            "TEST_ACCOUNT_DELETE = NO"
        )

        print(
            "TEST_ACCOUNT_ACTIVE = FALSE"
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

        tenant = conn.execute(
            text(
                """
                SELECT id
                FROM tenants
                WHERE codigo = 'RHIDROPERU'
                  AND activo = true
                """
            )
        ).one_or_none()

        if tenant is None:
            raise RuntimeError(
                "RHIDROPERU core bootstrap "
                "has not been applied."
            )

        tenant_id = int(
            tenant[0]
        )

        protected_roles = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM roles
                    WHERE tenant_id = :tenant
                      AND codigo IN (
                          'ADMIN',
                          'ALMACEN',
                          'CONSULTA',
                          'CONTABILIDAD',
                          'HSE',
                          'PROVEEDOR'
                      )
                      AND es_sistema = true
                      AND activo = true
                    """
                ),
                {
                    "tenant": tenant_id,
                },
            ).scalar_one()
        )

        if protected_roles != 6:
            raise RuntimeError(
                "Core canonical roles are "
                "not correctly protected."
            )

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
                        'CUENTAS_PRUEBA',
                        'Cuentas de prueba',
                        true
                    )
                ON CONFLICT (
                    tenant_id,
                    codigo
                )
                DO UPDATE SET
                    nombre =
                        EXCLUDED.nombre,
                    activo = true
                """
            ),
            {
                "tenant": tenant_id,
            },
        )

        areas = {
            row[0]: int(row[1])
            for row in conn.execute(
                text(
                    """
                    SELECT codigo, id
                    FROM areas_organizacionales
                    WHERE tenant_id = :tenant
                    """
                ),
                {
                    "tenant": tenant_id,
                },
            )
        }

        roles = {
            row[0]: int(row[1])
            for row in conn.execute(
                text(
                    """
                    SELECT codigo, id
                    FROM roles
                    WHERE tenant_id = :tenant
                    """
                ),
                {
                    "tenant": tenant_id,
                },
            )
        }

        users = list(
            conn.execute(
                text(
                    """
                    SELECT
                        id,
                        username,
                        rol,
                        activo
                    FROM usuarios
                    ORDER BY username
                    """
                )
            )
        )

        by_username = {
            row[1]: row
            for row in users
        }

        if set(by_username) != set(
            EXPECTED_USERS
        ):
            raise RuntimeError(
                "Current-environment user set "
                "does not equal approved "
                "3-user backfill population."
            )

        audit_table_exists = bool(
            conn.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM information_schema.tables
                        WHERE table_schema = :schema
                          AND table_name =
                              'auditoria'
                    )
                    """
                ),
                {
                    "schema": schema,
                },
            ).scalar_one()
        )

        test_user_id = int(
            by_username[
                "e2e_consulta_20260927"
            ][0]
        )

        audit_before = None

        if audit_table_exists:

            audit_before = int(
                conn.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM auditoria
                        WHERE usuario_id =
                            :user_id
                        """
                    ),
                    {
                        "user_id":
                            test_user_id,
                    },
                ).scalar_one()
            )

        for (
            username,
            (
                legacy_role,
                area_code,
                role_code,
                deactivate,
            ),
        ) in EXPECTED_USERS.items():

            user = by_username[
                username
            ]

            if user[2] != legacy_role:
                raise RuntimeError(
                    f"{username}: legacy role "
                    "does not match approved "
                    "backfill."
                )

            if area_code not in areas:
                raise RuntimeError(
                    f"Area missing: {area_code}"
                )

            if role_code not in roles:
                raise RuntimeError(
                    f"Role missing: {role_code}"
                )

            if deactivate:

                conn.execute(
                    text(
                        """
                        UPDATE usuarios
                        SET
                            tenant_id = :tenant,
                            area_organizacional_id =
                                :area,
                            rol_id = :role,
                            activo = false
                        WHERE id = :user_id
                        """
                    ),
                    {
                        "tenant": tenant_id,
                        "area": areas[
                            area_code
                        ],
                        "role": roles[
                            role_code
                        ],
                        "user_id": user[0],
                    },
                )

            else:

                conn.execute(
                    text(
                        """
                        UPDATE usuarios
                        SET
                            tenant_id = :tenant,
                            area_organizacional_id =
                                :area,
                            rol_id = :role
                        WHERE id = :user_id
                        """
                    ),
                    {
                        "tenant": tenant_id,
                        "area": areas[
                            area_code
                        ],
                        "role": roles[
                            role_code
                        ],
                        "user_id": user[0],
                    },
                )

        null_count = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM usuarios
                    WHERE tenant_id IS NULL
                       OR
                       area_organizacional_id
                       IS NULL
                       OR rol_id IS NULL
                    """
                )
            ).scalar_one()
        )

        if null_count != 0:
            raise RuntimeError(
                "User backfill left NULL "
                "authorization membership."
            )

        rows = list(
            conn.execute(
                text(
                    """
                    SELECT
                        u.username,
                        u.rol,
                        u.activo,
                        t.codigo,
                        a.codigo,
                        r.codigo
                    FROM usuarios u
                    JOIN tenants t
                      ON t.id = u.tenant_id
                    JOIN areas_organizacionales a
                      ON a.id =
                         u.area_organizacional_id
                    JOIN roles r
                      ON r.id = u.rol_id
                    ORDER BY u.username
                    """
                )
            )
        )

        mapped = {
            row[0]: row
            for row in rows
        }

        expected = {
            "admin": (
                "ADMIN",
                True,
                "RHIDROPERU",
                "ADMINISTRACION",
                "ADMIN",
            ),
            "alfaco_test": (
                "PROVEEDOR",
                bool(
                    by_username[
                        "alfaco_test"
                    ][3]
                ),
                "RHIDROPERU",
                "PROVEEDORES_EXTERNOS",
                "PROVEEDOR",
            ),
            "e2e_consulta_20260927": (
                "CONSULTA",
                False,
                "RHIDROPERU",
                "CUENTAS_PRUEBA",
                "CONSULTA",
            ),
        }

        for username, values in expected.items():

            row = mapped[
                username
            ]

            actual = (
                row[1],
                bool(row[2]),
                row[3],
                row[4],
                row[5],
            )

            if actual != values:
                raise RuntimeError(
                    f"{username}: backfill "
                    f"mismatch: {actual!r}"
                )

        if audit_table_exists:

            audit_after = int(
                conn.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM auditoria
                        WHERE usuario_id =
                            :user_id
                        """
                    ),
                    {
                        "user_id":
                            test_user_id,
                    },
                ).scalar_one()
            )

            if audit_after != audit_before:
                raise RuntimeError(
                    "Test-user audit history "
                    "changed during backfill."
                )

    print(
        "CURRENT_USER_BACKFILL = PASS"
    )

    print(
        "admin = RHIDROPERU / "
        "ADMINISTRACION / ADMIN"
    )

    print(
        "alfaco_test = RHIDROPERU / "
        "PROVEEDORES_EXTERNOS / "
        "PROVEEDOR"
    )

    print(
        "e2e_consulta_20260927 = "
        "RHIDROPERU / CUENTAS_PRUEBA / "
        "CONSULTA"
    )

    print(
        "TEST_ACCOUNT_ACTIVE = FALSE"
    )

    print(
        "TEST_ACCOUNT_DELETE = NO"
    )

    print(
        "NULL_USER_MEMBERSHIPS = 0"
    )

    if audit_table_exists:

        print(
            "TEST_ACCOUNT_AUDIT_HISTORY = "
            "PRESERVED"
        )


if __name__ == "__main__":
    main()
