"""enforce authorization user membership not null

Revision ID: d3f7a1c9e6b2
Revises: a4c91e72b603
Create Date: 2026-10-05

This revision is intentionally environment-neutral.

Legacy deployments with existing users must execute:

authorization foundation
-> tenant bootstrap / user backfill
-> this NOT NULL revision

The migration fails closed when membership backfill has not
been completed.

"""

from alembic import op
import sqlalchemy as sa


revision = "d3f7a1c9e6b2"
down_revision = "a4c91e72b603"
branch_labels = None
depends_on = None


def _assert_membership_ready() -> None:
    bind = op.get_bind()

    missing_memberships = int(
        bind.execute(
            sa.text(
                """
                SELECT COUNT(*)
                FROM usuarios
                WHERE tenant_id IS NULL
                   OR area_organizacional_id IS NULL
                   OR rol_id IS NULL
                """
            )
        ).scalar_one()
    )

    if missing_memberships != 0:
        raise RuntimeError(
            "Authorization NOT NULL migration blocked: "
            f"{missing_memberships} usuario(s) still have "
            "incomplete tenant/area/role membership. "
            "Apply tenant bootstrap and current-user backfill "
            "before this revision."
        )

    legacy_role_mismatches = int(
        bind.execute(
            sa.text(
                """
                SELECT COUNT(*)
                FROM usuarios u
                JOIN roles r
                  ON r.id = u.rol_id
                WHERE u.rol <> r.codigo
                """
            )
        ).scalar_one()
    )

    if legacy_role_mismatches != 0:
        raise RuntimeError(
            "Authorization NOT NULL migration blocked: "
            f"{legacy_role_mismatches} usuario(s) have a "
            "legacy rol value inconsistent with rol_id."
        )


def upgrade() -> None:
    _assert_membership_ready()

    op.alter_column(
        "usuarios",
        "tenant_id",
        existing_type=sa.BigInteger(),
        nullable=False,
    )

    op.alter_column(
        "usuarios",
        "area_organizacional_id",
        existing_type=sa.BigInteger(),
        nullable=False,
    )

    op.alter_column(
        "usuarios",
        "rol_id",
        existing_type=sa.BigInteger(),
        nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "usuarios",
        "rol_id",
        existing_type=sa.BigInteger(),
        nullable=True,
    )

    op.alter_column(
        "usuarios",
        "area_organizacional_id",
        existing_type=sa.BigInteger(),
        nullable=True,
    )

    op.alter_column(
        "usuarios",
        "tenant_id",
        existing_type=sa.BigInteger(),
        nullable=True,
    )