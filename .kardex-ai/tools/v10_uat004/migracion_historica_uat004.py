"""UAT-004: migración b5c6d7e8f9a0 sobre una base CON HISTÓRICOS. Copia (solo lectura con pg_dump) la base desechable DEV_UAT002, que está en
a0b1c2d3e4f5 con entregas, GRE externas, operaciones de ensayo y auditoría, la restaura en ESTE clúster desechable como kardex_historico_uat004,
aplica upgrade, verifica que las filas existentes no cambian, prueba downgrade y upgrade de nuevo y borra la copia. Nunca toca 5230 ni la
base original de DEV_UAT002. Resultado: resultados/MIGRACION_HISTORICA.json."""
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
import win32crypt

ORIGEN_PG, ORIGEN_DB, ORIGEN_SEC = 55640, 'kardex_dev_uat002', Path('D:/KardexDevUAT002/secrets/postgres_superuser.dpapi')
COPIA = 'kardex_historico_uat004'; DUMP = RAIZ / 'run' / 'historico_uat002.dump'; R = {}
TABLAS = ('entrega_operaciones', 'gre_externas', 'movimientos', 'movimiento_detalles', 'lotes', 'consumos_fifo', 'stock_almacen', 'auditoria', 'usuarios', 'permisos')


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:300], flush=True)


def huella(db):
    # Columnas existentes: se excluye la columna nueva (nula), que cambia la representación de la fila sin cambiar ningún dato.
    fila = "(to_jsonb(t) - 'gre_simulada_id')::text"
    return {t: psql(f"SELECT count(*)||':'||coalesce(md5(string_agg({fila}, '|' ORDER BY {fila})),'') FROM {t} t", db) for t in TABLAS}


def alembic(accion, objetivo):
    codigo = ('from alembic.config import Config; from alembic import command; import os\n'
              'from sqlalchemy import create_engine\n'
              'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\n'
              'e = create_engine(os.environ["URL_MIGRACION"])\n'
              'with e.begin() as cx:\n    c.attributes["connection"] = cx\n'
              f'    command.{accion}(c, "{objetivo}")\n')
    r = subprocess.run([PY, '-c', codigo], cwd=str(BACK), env=env_api(COPIA) | dict(URL_MIGRACION=url_su(COPIA)), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    return r.returncode, ocultar((r.stdout + r.stderr)[-400:])


clave_origen = win32crypt.CryptUnprotectData(ORIGEN_SEC.read_bytes(), None, None, None, 0)[1].decode()
DUMP.parent.mkdir(exist_ok=True)
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(ORIGEN_PG), '-U', 'postgres', '-w', '-Fc', '-f', str(DUMP), ORIGEN_DB],
                   env=base_env(PGPASSWORD=clave_origen), capture_output=True, text=True)
caso('copia_solo_lectura_origen', d.returncode == 0, error=d.stderr[-200:])
try:
    psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); psql(f'CREATE DATABASE {COPIA} OWNER kardex_app', 'postgres')
    r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', COPIA, '--no-owner', '--role=kardex_app', str(DUMP)], env=env_su(), capture_output=True, text=True)
    cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('historico_en_a0', cabeza == 'a0b1c2d3e4f5', cabeza=cabeza, restore=r.returncode)
    previo = huella(COPIA); filas = {t: v.split(':')[0] for t, v in previo.items()}
    caso('historico_con_datos', int(filas['entrega_operaciones']) > 0 and int(filas['gre_externas']) > 0 and int(filas['movimientos']) > 0, filas=filas)
    rc, log = alembic('upgrade', 'head'); cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('upgrade_historico', rc == 0 and cabeza == 'b5c6d7e8f9a0', cabeza=cabeza, log=log)
    caso('upgrade_no_altera_filas', huella(COPIA) == previo, cambios=[t for t, v in huella(COPIA).items() if v != previo[t]])
    caso('upgrade_columna_nula', psql('SELECT count(*) FROM entrega_operaciones WHERE gre_simulada_id IS NOT NULL', COPIA) == '0'
         and psql("SELECT count(*) FROM entrega_operaciones WHERE modo_documental NOT IN ('GRE','GRE_ENSAYO','EXCEPCION','EXCEPCION_ENSAYO','GRE_EXTERNA','GRE_EXTERNA_ENSAYO')", COPIA) == '0')
    caso('upgrade_tablas_dueno', psql("SELECT string_agg(tableowner, ',' ORDER BY tablename) FROM pg_tables WHERE tablename LIKE 'gre_simulada%'", COPIA) == 'kardex_app,kardex_app')
    caso('upgrade_triggers', psql("SELECT count(*) FROM pg_trigger WHERE tgname IN ('trg_gre_simulada_guard','trg_gre_simulada_respuesta_guard')", COPIA) == '2')
    rc, log = alembic('downgrade', 'a0b1c2d3e4f5'); cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('downgrade_antes_de_usar', rc == 0 and cabeza == 'a0b1c2d3e4f5' and huella(COPIA) == previo
         and psql("SELECT count(*) FROM information_schema.tables WHERE table_name LIKE 'gre_simulada%'", COPIA) == '0', cabeza=cabeza, log=log)
    rc, log = alembic('upgrade', 'head')
    caso('reupgrade', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == 'b5c6d7e8f9a0' and huella(COPIA) == previo, log=log)
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{COPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); DUMP.unlink(missing_ok=True)
    caso('copia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{COPIA}'", 'postgres') == '0' and not DUMP.exists())
(RAIZ / 'resultados' / 'MIGRACION_HISTORICA.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
