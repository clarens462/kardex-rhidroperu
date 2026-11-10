"""UAT-008: migración b9d0e1f2a3b4 sobre una base CON HISTÓRICOS de UAT-007. Copia (pg_dump, solo lectura) la base de esta instancia desechable mientras
está en b8c9d0e1f2a3 con GRE simuladas H1..H5 (historico_uat007.py con el código de UAT-007), proyectos con y sin código de establecimiento, compras,
entregas y auditoría; la restaura en ESTE clúster como kardex_historico_uat008, aplica upgrade con el código de UAT-008 y verifica: ninguna fila existente
cambia, las columnas nuevas quedan nulas (ninguna obra se clasifica sola), la base rechaza un código en un lugar no propio, y downgrade/upgrade. Borra la copia.
Nunca toca 5230, 5260, 5270 ni otra instancia. Resultado: resultados/MIGRACION_HISTORICA_UAT008.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

COPIA = 'kardex_historico_uat008'; DUMP = RAIZ / 'run' / 'historico_uat008.dump'; R = {}
NUEVAS = ('clasificacion_ubicacion', 'punto_recepcion')
TABLAS = ('productos', 'proyectos', 'almacenes', 'gre_simuladas', 'gre_simulada_respuestas', 'gre_externas', 'entrega_operaciones', 'movimientos',
          'movimiento_detalles', 'lotes', 'consumos_fifo', 'stock_almacen', 'auditoria', 'usuarios', 'permisos', 'asignaciones_permiso', 'politicas_aprobacion_entrega')
PREVIA, CABEZA = 'b8c9d0e1f2a3', 'b9d0e1f2a3b4'


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:300], flush=True)


def huella(db):
    fila = "(to_jsonb(t)" + ''.join(f" - '{c}'" for c in NUEVAS) + ")::text"
    return {t: psql(f"SELECT count(*)||':'||coalesce(md5(string_agg({fila}, '|' ORDER BY {fila})),'') FROM {t} t", db) for t in TABLAS}


def alembic(accion, objetivo):
    codigo = ('from alembic.config import Config; from alembic import command; import os\nfrom sqlalchemy import create_engine\n'
              'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\ne = create_engine(os.environ["URL_MIGRACION"])\n'
              f'with e.begin() as cx:\n    c.attributes["connection"] = cx\n    command.{accion}(c, "{objetivo}")\n')
    r = subprocess.run([PY, '-c', codigo], cwd=str(BACK), env=env_api(COPIA) | dict(URL_MIGRACION=url_su(COPIA)), capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=600, stdin=subprocess.DEVNULL)
    return r.returncode, ocultar((r.stdout + r.stderr)[-400:])


def rechaza(sql, texto=None):
    try:
        psql(sql, COPIA); return False
    except SystemExit as e:
        return texto is None or texto in str(e)


assert not FASE_BASE, 'EJECUTAR_CON_EL_CODIGO_DE_UAT008'
codigo_certificado(); iniciar_pg(); verificar_identidad(); DUMP.parent.mkdir(exist_ok=True)
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(DUMP), DB], env=env_su(), capture_output=True, text=True)
caso('copia_solo_lectura_origen', d.returncode == 0, error=d.stderr[-200:])
try:
    psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); psql(f'CREATE DATABASE {COPIA} OWNER kardex_app', 'postgres')
    r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', COPIA, '--exit-on-error', str(DUMP)], env=env_su(), capture_output=True, text=True)
    cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('historico_en_b8c9', cabeza == PREVIA and r.returncode == 0, cabeza=cabeza, error=r.stderr[-200:])
    previo = huella(COPIA)
    caso('historico_con_datos', int(previo['gre_simuladas'].split(':')[0]) == 5 and psql('SELECT count(*) FROM proyectos WHERE codigo_establecimiento_sunat IS NOT NULL', COPIA) != '0',
         gre=previo['gre_simuladas'].split(':')[0])
    gre_previa = psql("SELECT string_agg(md5(to_jsonb(g)::text), ',' ORDER BY id) FROM gre_simuladas g", COPIA)
    rc, log = alembic('upgrade', 'head'); caso('upgrade_historico', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == CABEZA, log=log)
    caso('upgrade_no_altera_filas', huella(COPIA) == previo, cambios=[t for t, v in huella(COPIA).items() if v != previo[t]])
    caso('gre_simuladas_identicas', psql("SELECT string_agg(md5(to_jsonb(g)::text), ',' ORDER BY id) FROM gre_simuladas g", COPIA) == gre_previa)
    caso('ninguna_obra_clasificada_sola', psql('SELECT count(*) FROM proyectos WHERE clasificacion_ubicacion IS NOT NULL OR punto_recepcion IS NOT NULL', COPIA) == '0')
    caso('codigos_existentes_conservados', psql('SELECT count(*) FROM proyectos WHERE codigo_establecimiento_sunat IS NOT NULL', COPIA) == psql('SELECT count(*) FROM proyectos WHERE codigo_establecimiento_sunat IS NOT NULL', DB))
    caso('sin_permisos_nuevos', psql('SELECT count(DISTINCT codigo) FROM permisos', COPIA) == '139')
    con_codigo = psql('SELECT min(id) FROM proyectos WHERE codigo_establecimiento_sunat IS NOT NULL', COPIA)
    caso('rechaza_codigo_en_obra_de_cliente', rechaza(f"UPDATE proyectos SET clasificacion_ubicacion='OBRA_CLIENTE' WHERE id={con_codigo}", 'ck_proyectos_establecimiento_solo_propio'))
    caso('rechaza_clasificacion_inexistente', rechaza(f"UPDATE proyectos SET clasificacion_ubicacion='ANEXO' WHERE id={con_codigo}", 'ck_proyectos_clasificacion_ubicacion'))
    caso('rechaza_punto_vacio', rechaza(f"UPDATE proyectos SET punto_recepcion='   ' WHERE id={con_codigo}", 'ck_proyectos_punto_recepcion'))
    psql(f"UPDATE proyectos SET clasificacion_ubicacion='ESTABLECIMIENTO_PROPIO', punto_recepcion='Almacén de obra' WHERE id={con_codigo}", COPIA)
    caso('acepta_propio_con_codigo', psql(f'SELECT clasificacion_ubicacion FROM proyectos WHERE id={con_codigo}', COPIA) == 'ESTABLECIMIENTO_PROPIO')
    psql(f"UPDATE proyectos SET clasificacion_ubicacion=NULL, punto_recepcion=NULL WHERE id={con_codigo}", COPIA)
    caso('gre_simulada_sigue_inmutable', rechaza("UPDATE gre_simuladas SET traslado = traslado || '{\"x\":1}' WHERE id=(SELECT min(id) FROM gre_simuladas)", 'GRE_SIMULADA_REGISTRO_INMUTABLE'))
    caso('politicas_uat007_intactas', psql("SELECT count(*) FROM pg_trigger WHERE tgname IN ('trg_politica_aprobacion_guard','trg_gre_simulada_politica_guard','trg_entrega_operacion_politica_guard')", COPIA) == '3')
    rc, log = alembic('downgrade', PREVIA)
    caso('downgrade', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == PREVIA and huella(COPIA) == previo
         and psql("SELECT count(*) FROM information_schema.columns WHERE table_name='proyectos' AND column_name IN ('clasificacion_ubicacion','punto_recepcion')", COPIA) == '0', log=log)
    rc, log = alembic('upgrade', 'head')
    caso('reupgrade', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == CABEZA and huella(COPIA) == previo, log=log)
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{COPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); DUMP.unlink(missing_ok=True)
    caso('copia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{COPIA}'", 'postgres') == '0' and not DUMP.exists())
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'MIGRACION_HISTORICA_UAT008.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
