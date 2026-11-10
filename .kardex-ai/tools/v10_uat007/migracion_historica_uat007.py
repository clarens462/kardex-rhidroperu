"""UAT-007: migración b8c9d0e1f2a3 sobre una base CON HISTÓRICOS de UAT-005. Copia (pg_dump, solo lectura) la base de esta instancia desechable
mientras está en b6c7d8e9f0a1 con GRE simuladas en todas las etapas (historico_uat007.py), compras, entregas, GRE externas y auditoría; la
restaura en ESTE clúster como kardex_historico_uat007, aplica upgrade con el código de UAT-007 y verifica: ninguna fila existente cambia, las
instantáneas nuevas quedan nulas, no se inventa ninguna política, la base rechaza datos inválidos y cambios del historial; prueba downgrade y
upgrade de nuevo y borra la copia. Nunca toca 5230, 5260 ni otra instancia. Resultado: resultados/MIGRACION_HISTORICA_UAT007.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

COPIA = 'kardex_historico_uat007'; DUMP = RAIZ / 'run' / 'historico_uat007.dump'; R = {}
NUEVAS = ('politica_aprobacion', 'politica_version')
TABLAS = ('productos', 'proyectos', 'almacenes', 'gre_simuladas', 'gre_simulada_respuestas', 'gre_externas', 'entrega_operaciones', 'movimientos',
          'movimiento_detalles', 'lotes', 'consumos_fifo', 'stock_almacen', 'auditoria', 'usuarios', 'permisos', 'asignaciones_permiso', 'tenants')
PREVIA, CABEZA = 'b6c7d8e9f0a1', 'b8c9d0e1f2a3'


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


def rechaza(sql, db=COPIA, texto=None):
    try:
        psql(sql, db); return False
    except SystemExit as e:
        return texto is None or texto in str(e)


assert not FASE_BASE, 'EJECUTAR_CON_EL_CODIGO_DE_UAT007'
codigo_certificado(); iniciar_pg(); verificar_identidad(); DUMP.parent.mkdir(exist_ok=True)
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(DUMP), DB], env=env_su(), capture_output=True, text=True)
caso('copia_solo_lectura_origen', d.returncode == 0, error=d.stderr[-200:])
try:
    psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); psql(f'CREATE DATABASE {COPIA} OWNER kardex_app', 'postgres')
    r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', COPIA, '--exit-on-error', str(DUMP)], env=env_su(), capture_output=True, text=True)
    cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('historico_en_b6c7', cabeza == PREVIA and r.returncode == 0, cabeza=cabeza, restore=r.returncode, error=r.stderr[-200:])
    previo = huella(COPIA); filas = {t: v.split(':')[0] for t, v in previo.items()}
    caso('historico_con_datos', all(int(filas[t]) > 0 for t in ('gre_simuladas', 'gre_externas', 'entrega_operaciones', 'movimientos', 'auditoria'))
         and psql("SELECT count(*) FROM gre_simuladas WHERE aprobada_por_id IS NOT NULL", COPIA) == '2', filas=filas)
    gre_previa = psql("SELECT string_agg(md5(to_jsonb(g)::text), ',' ORDER BY id) FROM gre_simuladas g", COPIA)
    rc, log = alembic('upgrade', 'head'); cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('upgrade_historico', rc == 0 and cabeza == CABEZA, cabeza=cabeza, log=log)
    caso('upgrade_no_altera_filas', huella(COPIA) == previo, cambios=[t for t, v in huella(COPIA).items() if v != previo[t]])
    caso('upgrade_gre_simuladas_identicas', psql("SELECT string_agg(md5((to_jsonb(g) - 'politica_aprobacion' - 'politica_version')::text), ',' ORDER BY id) FROM gre_simuladas g", COPIA) == gre_previa)
    caso('instantaneas_historicas_nulas', psql('SELECT count(*) FROM gre_simuladas WHERE politica_aprobacion IS NOT NULL OR politica_version IS NOT NULL', COPIA) == '0'
         and psql('SELECT count(*) FROM entrega_operaciones WHERE politica_aprobacion IS NOT NULL OR politica_version IS NOT NULL', COPIA) == '0')
    caso('sin_politica_inventada', psql('SELECT count(*) FROM politicas_aprobacion_entrega', COPIA) == '0')
    caso('aprobaciones_historicas_intactas', psql("SELECT string_agg(id||':'||coalesce(aprobada_por_id::text,'-'), ',' ORDER BY id) FROM gre_simuladas", COPIA)
         == psql("SELECT string_agg(id||':'||coalesce(aprobada_por_id::text,'-'), ',' ORDER BY id) FROM gre_simuladas", DB))
    caso('sin_permisos_nuevos', psql('SELECT count(DISTINCT codigo) FROM permisos', COPIA) == '139' and huella(COPIA)['asignaciones_permiso'] == previo['asignaciones_permiso'])
    caso('restricciones_y_disparadores', psql("SELECT count(*) FROM pg_constraint WHERE conname IN ('ck_politicas_aprobacion_politica','ck_politicas_aprobacion_anterior','ck_politicas_aprobacion_ambito','ck_politicas_aprobacion_motivo','uq_politicas_aprobacion_version','uq_politicas_aprobacion_clave','ck_gre_simuladas_politica','ck_entrega_operaciones_politica')", COPIA) == '8'
         and psql("SELECT count(*) FROM pg_trigger WHERE tgname IN ('trg_politica_aprobacion_guard','trg_gre_simulada_politica_guard','trg_entrega_operacion_politica_guard')", COPIA) == '3')
    t, u = psql('SELECT min(id) FROM tenants', COPIA), psql('SELECT min(id) FROM usuarios', COPIA)
    fila = lambda v, pol, ant, amb='GENERAL', mot="'Motivo de ensayo válido'", usuario=u, k=None: (
        f"INSERT INTO politicas_aprobacion_entrega(tenant_id,version,politica,politica_anterior,ambito,motivo,establecida_por_id,responsable_id,clave_idempotencia) "
        f"VALUES ({t},{v},'{pol}','{ant}','{amb}',{mot},{usuario},{usuario},'{k or f'clave-prueba-{v}-{pol}-{amb}'}')")
    caso('rechaza_politica_inexistente', rechaza(fila(1, 'APROBACION_AUTOMATICA', 'APROBACION_OBLIGATORIA')))
    caso('rechaza_sin_aprobacion_fuera_de_ensayo', rechaza(fila(1, 'SIN_APROBACION_ADICIONAL', 'APROBACION_OBLIGATORIA', 'GENERAL'), texto='ck_politicas_aprobacion_ambito'))
    caso('rechaza_motivo_vacio', rechaza(fila(1, 'SIN_APROBACION_ADICIONAL', 'APROBACION_OBLIGATORIA', 'ENSAYO_SINTETICO', "'   corto '"), texto='ck_politicas_aprobacion_motivo'))
    caso('rechaza_version_fuera_de_orden', rechaza(fila(2, 'SIN_APROBACION_ADICIONAL', 'APROBACION_OBLIGATORIA', 'ENSAYO_SINTETICO'), texto='VERSION_FUERA_DE_ORDEN'))
    caso('rechaza_anterior_falsa', rechaza(fila(1, 'APROBACION_OBLIGATORIA', 'SIN_APROBACION_ADICIONAL'), texto='ANTERIOR_NO_ES_LA_VIGENTE'))
    psql(f"INSERT INTO tenants(codigo,nombre,activo) VALUES ('ORG_AJENA_PRUEBA','Organización ajena de prueba',true)", COPIA)
    otro = psql("SELECT id FROM tenants WHERE codigo='ORG_AJENA_PRUEBA'", COPIA)
    caso('rechaza_usuario_de_otra_organizacion', rechaza(fila(1, 'SIN_APROBACION_ADICIONAL', 'APROBACION_OBLIGATORIA', 'ENSAYO_SINTETICO').replace(f'VALUES ({t},', f'VALUES ({otro},'), texto='USUARIO_CRUZADO'))
    psql(fila(1, 'SIN_APROBACION_ADICIONAL', 'APROBACION_OBLIGATORIA', 'ENSAYO_SINTETICO'), COPIA)
    caso('acepta_version_valida', psql('SELECT count(*) FROM politicas_aprobacion_entrega', COPIA) == '1')
    caso('rechaza_clave_repetida', rechaza(fila(2, 'APROBACION_OBLIGATORIA', 'SIN_APROBACION_ADICIONAL', k='clave-prueba-1-SIN_APROBACION_ADICIONAL-ENSAYO_SINTETICO'), texto='uq_politicas_aprobacion_clave'))
    caso('historial_no_se_edita', rechaza("UPDATE politicas_aprobacion_entrega SET motivo='Motivo cambiado después' WHERE version=1", texto='HISTORIAL_INMUTABLE'))
    caso('historial_no_se_borra', rechaza('DELETE FROM politicas_aprobacion_entrega', texto='HISTORIAL_INMUTABLE'))
    caso('politica_por_organizacion', psql(f'SELECT count(*) FROM politicas_aprobacion_entrega WHERE tenant_id={otro}', COPIA) == '0')
    caso('instantanea_gre_inmutable', rechaza("UPDATE gre_simuladas SET politica_aprobacion='SIN_APROBACION_ADICIONAL', politica_version=1 WHERE id=(SELECT min(id) FROM gre_simuladas)", texto='INSTANTANEA_INMUTABLE'))
    caso('instantanea_salida_inmutable', rechaza("UPDATE entrega_operaciones SET politica_aprobacion='SIN_APROBACION_ADICIONAL', politica_version=1 WHERE id=(SELECT min(id) FROM entrega_operaciones WHERE gre_simulada_id IS NOT NULL)", texto='INSTANTANEA_INMUTABLE'))
    caso('aprobacion_historica_sigue_inmutable', rechaza("UPDATE gre_simuladas SET aprobada_por_id=NULL, aprobada_en=NULL WHERE aprobada_por_id IS NOT NULL", texto='GRE_SIMULADA_APROBACION_INMUTABLE'))
    caso('politica_solo_en_salida_simulada', rechaza("INSERT INTO entrega_operaciones(tenant_id,clave_idempotencia,hash_operacion,modo_documental,excepcion_codigo,excepcion_motivo,respuesta,usuario_id,politica_aprobacion,politica_version) "
                                                    f"VALUES ({t},'clave-politica-excepcion','x','EXCEPCION_ENSAYO','OTRA','Motivo de prueba','{{}}',{u},'SIN_APROBACION_ADICIONAL',1)", texto='ck_entrega_operaciones_politica'))
    psql(f"DELETE FROM tenants WHERE id={otro}", COPIA)
    # Downgrade sobre la copia: con historial de políticas se pierde (documentado: revertir con datos es restaurar copia). Se comprueba el esquema y las filas previas.
    rc, log = alembic('downgrade', PREVIA); cabeza = psql('SELECT version_num FROM alembic_version', COPIA)
    caso('downgrade', rc == 0 and cabeza == PREVIA and huella(COPIA) == previo
         and psql("SELECT count(*) FROM information_schema.columns WHERE table_name IN ('gre_simuladas','entrega_operaciones') AND column_name IN ('politica_aprobacion','politica_version')", COPIA) == '0'
         and psql("SELECT count(*) FROM pg_tables WHERE tablename='politicas_aprobacion_entrega'", COPIA) == '0', cabeza=cabeza, log=log)
    rc, log = alembic('upgrade', 'head')
    caso('reupgrade', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == CABEZA and huella(COPIA) == previo, log=log)
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{COPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); DUMP.unlink(missing_ok=True)
    caso('copia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{COPIA}'", 'postgres') == '0' and not DUMP.exists())
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'MIGRACION_HISTORICA_UAT007.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
