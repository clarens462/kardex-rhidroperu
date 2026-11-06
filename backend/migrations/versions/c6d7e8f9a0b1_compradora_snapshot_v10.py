"""Explicit purchaser and immutable fiscal snapshot; no historical backfill."""
from alembic import op
import sqlalchemy as sa
revision='c6d7e8f9a0b1'
down_revision='b4c5d6e7f8a9'
branch_labels=None
depends_on=None
COLUMNS={'empresa_compradora_id':sa.Integer(),'comprador_razon_social_snapshot':sa.String(250),'comprador_ruc_snapshot':sa.String(11),'comprador_domicilio_snapshot':sa.String(300),'comprador_direccion_documentos_snapshot':sa.String(300)}
def upgrade():
    for name,kind in COLUMNS.items():op.add_column('ordenes_compra',sa.Column(name,kind,nullable=True))
    op.create_foreign_key('fk_oc_compradora_tenant','ordenes_compra','empresas_gestionadas',['empresa_compradora_id','tenant_id'],['id','tenant_id'],ondelete='RESTRICT')
    op.execute("""CREATE FUNCTION kardex_oc_compradora_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF ROW(NEW.empresa_compradora_id,NEW.comprador_razon_social_snapshot,NEW.comprador_ruc_snapshot,NEW.comprador_domicilio_snapshot,NEW.comprador_direccion_documentos_snapshot)
        IS DISTINCT FROM ROW(OLD.empresa_compradora_id,OLD.comprador_razon_social_snapshot,OLD.comprador_ruc_snapshot,OLD.comprador_domicilio_snapshot,OLD.comprador_direccion_documentos_snapshot)
      THEN RAISE EXCEPTION 'La identidad fiscal de una orden emitida es inmutable' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER trg_oc_compradora_inmutable BEFORE UPDATE ON ordenes_compra FOR EACH ROW EXECUTE FUNCTION kardex_oc_compradora_inmutable()')
def downgrade():
    op.execute('DROP TRIGGER trg_oc_compradora_inmutable ON ordenes_compra')
    op.execute('DROP FUNCTION kardex_oc_compradora_inmutable()')
    op.drop_constraint('fk_oc_compradora_tenant','ordenes_compra',type_='foreignkey')
    for name in reversed(COLUMNS):op.drop_column('ordenes_compra',name)
