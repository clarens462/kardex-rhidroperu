"""Existing installation: GRE official persistence successor through Alembic, ONE transaction, identity-pinned.

  c8f4e2a6d1b3 --upgrade-->   d0e5f1a2026   (deploy/migrations, listed in backend/alembic.ini version_locations)
  d0e5f1a2026  --downgrade--> c8f4e2a6d1b3  (the migration itself refuses if any official row exists)

Runs the reviewed migration file unchanged with `alembic upgrade/downgrade`, so alembic_version records the result;
no stamp. Superuser only, by the migration's own precondition. Every server fact is checked before Alembic runs and
any failure rolls back. Fresh installs use migrate_install.py instead. Usage (password only in the environment):
  KARDEX_SU_URL=postgresql+psycopg://<superuser>@127.0.0.1:<port>/<db>  python upgrade_gre_official.py upgrade \
      --database <db> --port <port> --system-identifier <id> --data-directory <path>
"""
import argparse, json, os, sys
from pathlib import Path
from sqlalchemy import create_engine
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

ROOT = Path(__file__).resolve().parents[2]; BACKEND = ROOT / 'backend'
PADRE, OFICIAL = 'c8f4e2a6d1b3', 'd0e5f1a2026'
CHECKS_OFFLINE = ('gre_outbox_5e_estado_check', 'gre_outbox_5e_simulado_check',
                  'gre_outbox_5e_aceptacion_sunat_check', 'gre_outbox_5e_cdr_confiable_check')


def estado(c):
    q = lambda sql: c.exec_driver_sql(sql).scalar_one()
    return dict(
        alembic=[r[0] for r in c.exec_driver_sql('SELECT version_num FROM alembic_version')],
        checks=sorted(c.exec_driver_sql("SELECT conname FROM pg_constraint WHERE conrelid='public.gre_outbox_5e'::regclass AND contype='c'").scalars()),
        provenance_trigger=q("SELECT count(*) FROM pg_trigger WHERE tgname='gre5e_provenance_guard'"),
        rls_forced=q("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE oid='public.gre_outbox_5e'::regclass"),
        owner=q("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='public.gre_outbox_5e'::regclass"),
        # Application roles only: the operator and the superuser owning the GRE drop-protection event trigger are excluded.
        kardex_roles_elevated=q("""SELECT count(*) FROM pg_roles WHERE rolname LIKE 'kardex%%' AND rolname<>current_user
            AND oid NOT IN (SELECT evtowner FROM pg_event_trigger) AND (rolsuper OR rolbypassrls OR rolcreaterole)"""),
        filas_oficiales=q('SELECT count(*) FROM gre_outbox_5e WHERE NOT simulado'))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('direction', choices=['upgrade', 'downgrade'])
    for name in ('--database', '--system-identifier', '--data-directory'): a.add_argument(name, required=True)
    a.add_argument('--port', type=int, required=True)
    args = a.parse_args()
    url = os.environ['KARDEX_SU_URL']
    os.environ.setdefault('JWT_SECRET_KEY', 'migration-time-only-' + os.urandom(16).hex()); os.environ['DATABASE_URL'] = url
    os.chdir(BACKEND); sys.path.insert(0, str(BACKEND))
    cfg = Config(str(BACKEND / 'alembic.ini'))
    if ScriptDirectory.from_config(cfg).get_heads() != [OFICIAL]: raise SystemExit('version_locations no incluye deploy/migrations')
    origen, destino = (PADRE, OFICIAL) if args.direction == 'upgrade' else (OFICIAL, PADRE)
    e = create_engine(url)
    try:
        with e.connect() as c:
            tx = c.begin()
            hechos = c.exec_driver_sql("""SELECT current_database(), inet_server_port(), current_setting('data_directory'),
                (SELECT system_identifier::text FROM pg_control_system()), (SELECT rolsuper FROM pg_roles WHERE rolname=current_user)""").one()
            if (hechos[0], hechos[1], hechos[3]) != (args.database, args.port, args.system_identifier) \
                    or Path(hechos[2]).resolve() != Path(args.data_directory).resolve():
                raise SystemExit('Identidad del servidor distinta de la esperada; no se ejecutó nada')
            if not hechos[4]: raise SystemExit('Se requiere superusuario (precondición de la migración)')
            antes = estado(c)
            if antes['alembic'] != [origen]: raise SystemExit(f"Revisión actual {antes['alembic']} != {origen}")
            cfg.attributes.update(connection=c)
            (command.upgrade if args.direction == 'upgrade' else command.downgrade)(cfg, destino)
            despues = estado(c)
            esperado_upgrade = 'gre5e_official_states' in despues['checks'] and not set(CHECKS_OFFLINE) & set(despues['checks']) \
                and despues['provenance_trigger'] == 1
            esperado_downgrade = set(CHECKS_OFFLINE) <= set(despues['checks']) and 'gre5e_official_states' not in despues['checks'] \
                and despues['provenance_trigger'] == 0
            if despues['alembic'] != [destino] or not despues['rls_forced'] or despues['owner'] != 'kardex_gre_owner' \
                    or despues['kardex_roles_elevated'] or not (esperado_upgrade if args.direction == 'upgrade' else esperado_downgrade):
                raise SystemExit('Verificación posterior fallida; transacción revertida: ' + json.dumps(despues))
            tx.commit()
        print(json.dumps(dict(status='PASS', direction=args.direction, database=args.database, port=args.port, antes=antes, despues=despues)))
    finally:
        e.dispose()


if __name__ == '__main__': main()
