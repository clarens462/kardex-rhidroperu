"""Fresh per-client database install: owner login, GRE roles pre-step and the staged Alembic sequence, ONE transaction.

Usage (as the PostgreSQL superuser, local socket/loopback only):
  KARDEX_SU_URL=postgresql+psycopg://postgres@/kardex?host=/var/run/postgresql \
  KARDEX_APP_PASSWORD_FILE=/etc/kardex/secrets/kardex_app_db.txt  python migrate_install.py --database kardex
The target database must exist, be empty and be owned by kardex_app (install.sh does this). Any failure rolls back.
Sequence (same as the rehearsed pilot procedure): kardex_app -> f6b2a0c1d2e3; superuser -> b9c4d2e5f6a7; kardex_app -> c8f4e2a6d1b3;
superuser -> d0e5f1a2026 (GRE official persistence, deploy/migrations, superuser-only by design); kardex_app -> heads.
"""
import argparse,os,sys
from pathlib import Path
from sqlalchemy import create_engine
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
ROOT=Path(__file__).resolve().parents[2];BACKEND=ROOT/'backend'
sys.path.insert(0,str(BACKEND))
# Staged sequence and reviewed catalogue size per head: scripts/install_clean.STAGES / CATALOGUE_BY_HEAD.

def statements(sql):
 body='\n'.join(l for l in sql.splitlines() if not l.strip().startswith('--'))
 return [s.strip() for s in body.split(';') if s.strip()]

def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--database',required=True);args=a.parse_args()
 os.environ.setdefault('JWT_SECRET_KEY','install-time-only-'+os.urandom(16).hex());os.environ.setdefault('DATABASE_URL',os.environ['KARDEX_SU_URL'])
 os.chdir(BACKEND)
 cfg=Config(str(BACKEND/'alembic.ini'));head=ScriptDirectory.from_config(cfg).get_current_head()
 e=create_engine(os.environ['KARDEX_SU_URL'])
 try:
  with e.connect() as c:
   tx=c.begin()
   db,su=c.exec_driver_sql('SELECT current_database(),(SELECT rolsuper FROM pg_roles WHERE rolname=current_user)').one()
   if db!=args.database or not su:raise SystemExit('Destino o privilegios incorrectos')
   owner=c.exec_driver_sql('SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()').scalar_one()
   if owner!='kardex_app':raise SystemExit('La base debe pertenecer a kardex_app')
   if c.exec_driver_sql("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'").scalar_one():
    raise SystemExit('La base no está vacía: use los procedimientos de actualización')
   if not c.exec_driver_sql("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='kardex_gre_owner')").scalar_one():
    for s in statements((ROOT/'deploy/sql/ROLES_PRESTEP.sql').read_text(encoding='utf-8')):c.exec_driver_sql(s)
   c.exec_driver_sql('GRANT CREATE ON SCHEMA public TO kardex_app')
   from migrations.installation_mode import database_identity,verified_clean_installation
   from scripts.install_clean import CATALOGUE_BY_HEAD,staged_upgrade
   ident=database_identity(c)
   with verified_clean_installation(c,expected_database=args.database,expected_host=ident[1],expected_port=ident[2],expected_server=ident[3]) as proof:
    cfg.attributes.update(connection=c,verified_empty_installation=proof)
    staged_upgrade(c,cfg)
   v=[r[0] for r in c.exec_driver_sql('SELECT version_num FROM alembic_version')]
   if v!=[head]:raise SystemExit(f'Versión final inesperada {v}')
   for t in ('tenants','usuarios','stock_almacen','movimientos','gre_outbox_5e'):
    if c.exec_driver_sql('SELECT count(*) FROM '+t).scalar_one():raise SystemExit('Semilla comercial inesperada: '+t)
   n=c.exec_driver_sql('SELECT count(DISTINCT codigo) FROM permisos').scalar_one()
   if n!=CATALOGUE_BY_HEAD.get(head):raise SystemExit(f'Catálogo de permisos no revisado para {head}: {n}')
   bad=c.exec_driver_sql("SELECT count(*) FROM pg_roles WHERE rolname LIKE 'kardex%%' AND (rolsuper OR rolbypassrls OR rolcreaterole)").scalar_one()
   if bad:raise SystemExit('Rol kardex con privilegios excesivos')
   tx.commit()
  print('MIGRATE_INSTALL = PASS; head =',head)
 finally:e.dispose()

if __name__=='__main__':main()
