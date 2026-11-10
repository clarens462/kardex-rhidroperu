"""UAT-005: migración b6c7d8e9f0a1 sobre una base CON HISTÓRICOS. Copia (pg_dump, solo lectura) la base de esta instancia desechable mientras
está en b5c6d7e8f9a0 con compras, entregas, GRE externas, una GRE simulada emitida y aceptada con UAT-004 y auditoría; la restaura en ESTE
clúster como kardex_historico_uat005, aplica upgrade, verifica que ninguna fila existente cambia y que las columnas nuevas quedan nulas
(sin valores ficticios), prueba downgrade y upgrade de nuevo y borra la copia. Nunca toca 5230 ni otra instancia. Resultado: resultados/MIGRACION_HISTORICA.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

ORIGEN = sys.argv[1] if len(sys.argv) > 1 else DB
COPIA = 'kardex_historico_uat005'; DUMP = RAIZ / 'run' / 'historico_uat005.dump'; R = {}
NUEVAS = ('peso_bruto_unitario', 'unidad_peso_bruto', 'codigo_establecimiento_sunat')
TABLAS = ('productos', 'proyectos', 'almacenes', 'conductores', 'vehiculos', 'gre_simuladas', 'gre_simulada_respuestas', 'gre_externas', 'entrega_operaciones',
          'movimientos', 'movimiento_detalles', 'lotes', 'consumos_fifo', 'stock_almacen', 'auditoria', 'usuarios', 'permisos')
PREVIA, CABEZA = 'b5c6d7e8f9a0', 'b6c7d8e9f0a1'
GRE_FILAS = "SELECT string_agg(md5(to_jsonb(g)::text), ',' ORDER BY id) FROM gre_simuladas g"


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:300], flush=True)


def huella(db):
    # Columnas existentes: se excluyen las nuevas (nulas), que cambian la representación de la fila sin cambiar ningún dato.
    fila = "(to_jsonb(t)" + ''.join(f" - '{c}'" for c in NUEVAS) + ")::text"
    return {t: psql(f"SELECT count(*)||':'||coalesce(md5(string_agg({fila}, '|' ORDER BY {fila})),'') FROM {t} t", db) for t in TABLAS}


def alembic(accion, objetivo):
    codigo = ('from alembic.config import Config; from alembic import command; import os\n'
              'from sqlalchemy import create_engine\n'
              'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\n'
              'e = create_engine(os.environ["URL_MIGRACION"])\n'
              'with e.begin() as cx:\n    c.attributes["connection"] = cx\n'
              f'    command.{accion}(c, "{objetivo}")\n')
    r = subprocess.run([PY, '-c', codigo], cwd=str(BACK), env=env_api(COPIA) | dict(URL_MIGRACION=url_su(COPIA)), capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=600, stdin=subprocess.DEVNULL)
    return r.returncode, ocultar((r.stdout + r.stderr)[-400:])


def rechaza(sql, db):
    try:
        psql(sql, db); return False
    except SystemExit:
        return True


iniciar_pg(); verificar_identidad(); DUMP.parent.mkdir(exist_ok=True)
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(DUMP), ORIGEN], env=env_su(), capture_output=True, text=True)
caso('copia_solo_lectura_origen', d.returncode == 0, error=d.stderr[-200:])
try:
    psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); psql(f'CREATE DATABASE {COPIA} OWNER kardex_app', 'postgres')
    r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', COPIA, '--exit-on-error', str(DUMP)], env=env_su(), capture_output=True, text=True)
    cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('historico_en_b5c6', cabeza == PREVIA and r.returncode == 0, cabeza=cabeza, restore=r.returncode, error=r.stderr[-200:])
    previo = huella(COPIA); filas = {t: v.split(':')[0] for t, v in previo.items()}
    caso('historico_con_datos', all(int(filas[t]) > 0 for t in ('productos', 'proyectos', 'gre_simuladas', 'gre_externas', 'entrega_operaciones', 'movimientos')), filas=filas)
    gre_previa = psql(GRE_FILAS, COPIA)
    rc, log = alembic('upgrade', 'head'); cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('upgrade_historico', rc == 0 and cabeza == CABEZA, cabeza=cabeza, log=log)
    caso('upgrade_no_altera_filas', huella(COPIA) == previo, cambios=[t for t, v in huella(COPIA).items() if v != previo[t]])
    caso('upgrade_gre_simuladas_identicas', psql(GRE_FILAS, COPIA) == gre_previa)
    caso('upgrade_sin_valores_ficticios', psql('SELECT count(*) FROM productos WHERE peso_bruto_unitario IS NOT NULL OR unidad_peso_bruto IS NOT NULL', COPIA) == '0'
         and psql('SELECT count(*) FROM proyectos WHERE codigo_establecimiento_sunat IS NOT NULL', COPIA) == '0')
    caso('upgrade_restricciones', psql("SELECT count(*) FROM pg_constraint WHERE conname IN ('ck_productos_peso_bruto_completo','ck_productos_peso_bruto_valor','ck_proyectos_establecimiento_sunat')", COPIA) == '3')
    rechazos = [rechaza(sql, COPIA) for sql in (
        "UPDATE productos SET peso_bruto_unitario=1 WHERE id=(SELECT min(id) FROM productos)",
        "UPDATE productos SET peso_bruto_unitario=0, unidad_peso_bruto='KGM' WHERE id=(SELECT min(id) FROM productos)",
        "UPDATE productos SET peso_bruto_unitario=1, unidad_peso_bruto='M3' WHERE id=(SELECT min(id) FROM productos)",
        "UPDATE proyectos SET codigo_establecimiento_sunat='ABCD' WHERE id=(SELECT min(id) FROM proyectos)")]
    caso('restricciones_rechazan_datos_invalidos', all(rechazos), rechazos=rechazos)
    caso('gre_simulada_sigue_inmutable', rechaza("UPDATE gre_simuladas SET traslado = traslado || '{\"peso_bruto\":\"1.000\"}' WHERE id=(SELECT min(id) FROM gre_simuladas)", COPIA))
    rc, log = alembic('downgrade', PREVIA); cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('downgrade', rc == 0 and cabeza == PREVIA and huella(COPIA) == previo
         and psql("SELECT count(*) FROM information_schema.columns WHERE table_name IN ('productos','proyectos') AND column_name IN ('peso_bruto_unitario','unidad_peso_bruto','codigo_establecimiento_sunat')", COPIA) == '0', cabeza=cabeza, log=log)
    rc, log = alembic('upgrade', 'head')
    caso('reupgrade', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == CABEZA and huella(COPIA) == previo, log=log)
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{COPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); DUMP.unlink(missing_ok=True)
    caso('copia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{COPIA}'", 'postgres') == '0' and not DUMP.exists())
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'MIGRACION_HISTORICA.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
