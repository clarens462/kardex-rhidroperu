"""Manual project hierarchy, same tenant and managed company.

Revision ID: 952bf1e6a704
Revises: 748e51230ba3
"""
from alembic import op
import sqlalchemy as sa

revision = '952bf1e6a704'
down_revision = '748e51230ba3'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('proyectos', sa.Column('tipo', sa.String(20), nullable=False, server_default='PROYECTO'))
    op.add_column('proyectos', sa.Column('padre_id', sa.Integer(), nullable=True))
    op.add_column('proyectos', sa.Column('revision_jerarquia', sa.BigInteger(), nullable=False, server_default='0'))
    op.create_unique_constraint('uq_proyectos_id_tenant_empresa', 'proyectos', ['id', 'tenant_id', 'empresa_id'])
    op.create_foreign_key('fk_proyectos_padre_tenant_empresa', 'proyectos', 'proyectos', ['padre_id', 'tenant_id', 'empresa_id'], ['id', 'tenant_id', 'empresa_id'], ondelete='RESTRICT', onupdate='RESTRICT')
    op.create_check_constraint('ck_proyectos_jerarquia', 'proyectos', "(tipo = 'PROYECTO' AND padre_id IS NULL) OR (tipo IN ('TORRE','FRENTE','ETAPA') AND padre_id IS NOT NULL AND empresa_id IS NOT NULL AND padre_id <> id)")
    op.create_index('ix_proyectos_tenant_padre', 'proyectos', ['tenant_id', 'padre_id'])
    # Only principals can be parents in V1. This enforces an acyclic two-level
    # graph. A real parent revision write, not just a row lock, also prevents
    # stale-snapshot write skew under REPEATABLE READ. No business metadata or
    # permissions are changed by this internal concurrency counter.
    op.execute("""
    CREATE FUNCTION validar_jerarquia_proyecto() RETURNS trigger
    LANGUAGE plpgsql AS $$
    DECLARE padre proyectos%ROWTYPE;
    BEGIN
      IF NEW.padre_id IS NOT NULL THEN
        IF NEW.padre_id = NEW.id THEN
          RAISE EXCEPTION 'Un proyecto no puede ser su propio padre.' USING ERRCODE='23514', CONSTRAINT='ck_proyectos_jerarquia';
        END IF;
        UPDATE proyectos SET revision_jerarquia=revision_jerarquia+1
          WHERE id=NEW.padre_id RETURNING * INTO padre;
        IF NOT FOUND OR padre.tenant_id <> NEW.tenant_id OR padre.empresa_id IS DISTINCT FROM NEW.empresa_id THEN
          RAISE EXCEPTION 'Proyecto principal no válido para el tenant y empresa.' USING ERRCODE='23514', CONSTRAINT='ck_proyectos_jerarquia';
        END IF;
        IF padre.tipo <> 'PROYECTO' OR padre.padre_id IS NOT NULL THEN
          RAISE EXCEPTION 'Selecciona un proyecto principal; no se admiten ciclos ni niveles adicionales.' USING ERRCODE='23514', CONSTRAINT='ck_proyectos_jerarquia';
        END IF;
        IF NEW.estado='ACTIVO' AND padre.estado <> 'ACTIVO' THEN
          RAISE EXCEPTION 'El proyecto principal debe estar activo.' USING ERRCODE='23514', CONSTRAINT='ck_proyectos_jerarquia';
        END IF;
      END IF;
      IF TG_OP='UPDATE' THEN
        IF (NEW.tipo <> 'PROYECTO' OR NEW.empresa_id IS DISTINCT FROM OLD.empresa_id OR NEW.tenant_id <> OLD.tenant_id)
           AND EXISTS(SELECT 1 FROM proyectos WHERE padre_id=OLD.id) THEN
          RAISE EXCEPTION 'Reorganiza los hijos antes de cambiar el tipo o empresa del principal.' USING ERRCODE='23514', CONSTRAINT='ck_proyectos_jerarquia';
        END IF;
        IF NEW.estado <> 'ACTIVO' AND EXISTS(SELECT 1 FROM proyectos WHERE padre_id=OLD.id AND estado='ACTIVO') THEN
          RAISE EXCEPTION 'No se puede inactivar un principal con subproyectos activos.' USING ERRCODE='23514', CONSTRAINT='ck_proyectos_jerarquia';
        END IF;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER proyectos_jerarquia_guard
    BEFORE INSERT OR UPDATE OF tipo,padre_id,empresa_id,tenant_id,estado ON proyectos
    FOR EACH ROW EXECUTE FUNCTION validar_jerarquia_proyecto();
    """)


def downgrade():
    # Deployment recovery uses the verified backup. Never silently flatten a
    # hierarchy that has already been organized by its owner.
    op.execute("DO $$ BEGIN IF EXISTS(SELECT 1 FROM proyectos WHERE padre_id IS NOT NULL) THEN RAISE EXCEPTION 'Hay jerarquías: downgrade bloqueado para conservar relaciones.'; END IF; END $$")
    op.execute('DROP TRIGGER proyectos_jerarquia_guard ON proyectos')
    op.execute('DROP FUNCTION validar_jerarquia_proyecto()')
    op.drop_index('ix_proyectos_tenant_padre', table_name='proyectos')
    op.drop_constraint('ck_proyectos_jerarquia', 'proyectos', type_='check')
    op.drop_constraint('fk_proyectos_padre_tenant_empresa', 'proyectos', type_='foreignkey')
    op.drop_constraint('uq_proyectos_id_tenant_empresa', 'proyectos', type_='unique')
    op.drop_column('proyectos', 'padre_id')
    op.drop_column('proyectos', 'revision_jerarquia')
    op.drop_column('proyectos', 'tipo')
