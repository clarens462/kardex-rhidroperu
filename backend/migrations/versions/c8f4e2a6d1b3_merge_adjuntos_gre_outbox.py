"""Merge: operational attachments branch and held GRE outbox chain. History only, no SQL.

Revision ID: c8f4e2a6d1b3
Revises: a1d5e7f90b32, b9c4d2e5f6a7

Both branches descend from d4a8e2f6b019 and share no database objects. The GRE chain keeps its own procedure
(e5c1/f6b2 as kardex_app, a7b3/b9c4 as a superuser operator with ROLES_PRESTEP.sql applied beforehand); this
revision adds no privilege, role, policy or DDL and therefore cannot bypass that procedure.
"""

revision = 'c8f4e2a6d1b3'
down_revision = ('a1d5e7f90b32', 'b9c4d2e5f6a7')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
