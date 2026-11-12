"""UAT-010B: migración d1e2f3a4b5c6 sobre una base CON HISTÓRICOS (los datos aprobados de UAT-010 en c0d1e2f3a4b5: semillas demo, UAT-009,
UAT-009B, histórico y escenario de áreas, con requerimientos pendientes y cerrados). Copia (pg_dump, solo lectura) la base de esta instancia,
la restaura como kardex_historico_uat010b, aplica upgrade con el código de la rama y verifica:
- ninguna fila de negocio cambia (huellas por tabla, sin la columna nueva); requerimientos, configuraciones y movimientos idénticos;
- la columna nueva vale false en todas las configuraciones (comportamiento histórico) y la base no la deja encender sin área vinculada;
- permisos efectivos de TODOS los usuarios (motor evaluar_permiso, por organización y por almacén) idénticos antes y después: el permiso
  nuevo existe en el catálogo pero nadie lo recibe;
- la reversión se detiene con una política encendida o una excepción activa, y con todo apagado deja la base como estaba.
Borra la copia al terminar. Resultado: resultados/MIGRACION_HISTORICA_UAT010B.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

COPIA = 'kardex_historico_uat010b'; DUMP = RAIZ / 'run' / 'historico_uat010b.dump'; R = {}
PREVIA, CABEZA, PERMISO = 'c0d1e2f3a4b5', 'd1e2f3a4b5c6', 'requerimientos.crear_otras_areas'
TABLAS = ('productos', 'proyectos', 'almacenes', 'trabajadores', 'cargos', 'usuarios', 'areas_organizacionales', 'areas_requerimiento', 'areas_requerimiento_almacenes',
          'catalogo_requerimiento_productos', 'requerimientos', 'requerimiento_detalles', 'requerimiento_eventos', 'movimientos', 'movimiento_detalles', 'lotes',
          'stock_almacen', 'ordenes_compra', 'roles', 'usuarios_proyectos', 'asignaciones_permiso', 'alcances_permiso', 'auditoria')
# Permisos efectivos de cada usuario con el motor real, por organización y por almacén (el mismo código que la migración de UAT-010).
FOTO = '''import json, os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.models.usuario import Usuario
from app.services.permission import evaluar_permiso
from app.services.onboarding_autorizacion import resolver_tenant
e = create_engine(os.environ["URL_MIGRACION"]); salida = {}
with Session(e) as db:
    codigos = db.execute(text("SELECT codigo FROM permisos WHERE activo ORDER BY codigo")).scalars().all()
    almacenes = db.execute(text("SELECT id, codigo FROM almacenes ORDER BY id")).all()
    for u in db.query(Usuario).order_by(Usuario.username).all():
        p = []
        for c in codigos:
            if evaluar_permiso(db, u, c, recurso_tipo="tenant", recurso_clave=u.tenant_id, resolver_tenant_recurso=resolver_tenant).permitido: p.append(c)
            for a, cod in almacenes:
                if evaluar_permiso(db, u, c, recurso_tipo="almacen", recurso_clave=a, resolver_tenant_recurso=resolver_tenant).permitido: p.append(c + "@" + cod)
        salida[u.username] = sorted(set(p))
print("FOTO=" + json.dumps(salida))
'''
CODIGO_UAT010 = Path('D:/KardexFixUAT010/backend')


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:400], flush=True)


def q(sql): return psql(sql, COPIA)


def huella():
    fila = "(to_jsonb(t) - 'solo_usuarios_area')::text"
    return {t: q(f"SELECT count(*)||':'||coalesce(md5(string_agg({fila}, '|' ORDER BY {fila})),'') FROM {t} t") for t in TABLAS}


def correr(codigo, back=None):
    r = subprocess.run([PY, '-c', codigo], cwd=str(back or BACK), env=env_api(COPIA) | dict(URL_MIGRACION=url_su(COPIA)), capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=900, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, ocultar((r.stdout + r.stderr)[-600:])


def alembic(accion, objetivo):
    rc, _, log = correr('from alembic.config import Config; from alembic import command; import os\nfrom sqlalchemy import create_engine\n'
                        'c = Config("alembic.ini"); c.set_main_option("script_location", "migrations")\ne = create_engine(os.environ["URL_MIGRACION"])\n'
                        f'with e.begin() as cx:\n    c.attributes["connection"] = cx\n    command.{accion}(c, "{objetivo}")\n')
    return rc, log


def foto(back=None):
    rc, out, log = correr(FOTO, back)
    linea = next((l for l in out.splitlines() if l.startswith('FOTO=')), None)
    if rc or linea is None: raise SystemExit('FOTO_FALLO: ' + log)
    return json.loads(linea[5:])


def rechaza(sql, texto=None):
    try:
        q(sql); return False
    except SystemExit as e:
        return texto is None or texto in str(e)


assert not FASE_BASE, 'EJECUTAR_CON_EL_CODIGO_DE_UAT010B'
codigo_certificado(); iniciar_pg(); verificar_identidad(); DUMP.parent.mkdir(exist_ok=True)
assert psql('SELECT version_num FROM alembic_version') == PREVIA, 'LA_INSTANCIA_YA_NO_ESTA_EN_LA_BASE_DE_UAT010'
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(DUMP), DB], env=env_su(), capture_output=True, text=True)
caso('copia_solo_lectura_origen', d.returncode == 0, error=d.stderr[-200:])
try:
    psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); psql(f'CREATE DATABASE {COPIA} OWNER kardex_app', 'postgres')
    r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', COPIA, '--exit-on-error', str(DUMP)], env=env_su(), capture_output=True, text=True)
    caso('historico_en_c0d1', q('SELECT version_num FROM alembic_version') == PREVIA and r.returncode == 0, error=r.stderr[-200:])
    caso('historico_con_datos', all(int(q(f'SELECT count(*) FROM {t}')) > 0 for t in ('requerimientos', 'movimientos', 'trabajadores', 'areas_requerimiento'))
         and q('SELECT count(*) FROM areas_requerimiento WHERE area_organizacional_id IS NOT NULL') != '0',
         requerimientos=q('SELECT count(*) FROM requerimientos'), estados=q("SELECT string_agg(estado_actual, ',' ORDER BY id) FROM requerimientos"),
         vinculadas=q('SELECT count(*) FROM areas_requerimiento WHERE area_organizacional_id IS NOT NULL'))
    previo = huella(); antes = foto(CODIGO_UAT010)  # permisos efectivos con el código certificado de UAT-010
    rc, log = alembic('upgrade', 'head'); caso('upgrade_historico', rc == 0 and q('SELECT version_num FROM alembic_version') == CABEZA, log=log)
    caso('upgrade_no_altera_filas', huella() == previo, cambios=[t for t, v in huella().items() if v != previo[t]])
    caso('politica_apagada_en_todas', q('SELECT count(*) FROM areas_requerimiento WHERE solo_usuarios_area') == '0'
         and q("SELECT is_nullable||':'||column_default FROM information_schema.columns WHERE table_name='areas_requerimiento' AND column_name='solo_usuarios_area'") == 'NO:false')
    caso('catalogo_142', q('SELECT count(DISTINCT codigo) FROM permisos') == '142'
         and q(f"SELECT origen||':'||activo FROM permisos WHERE codigo='{PERMISO}'") == 'SYSTEM_DEFINED:true'
         and q(f"SELECT string_agg(t.tipo_recurso, ',' ORDER BY t.tipo_recurso) FROM permiso_tipos_alcance t JOIN permisos p ON p.id=t.permiso_id WHERE p.codigo='{PERMISO}'") == 'area,tenant')
    caso('permiso_nuevo_sin_concesiones', q(f"SELECT count(*) FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='{PERMISO}'") == '0')
    despues = foto()
    caso('permisos_efectivos_identicos', despues == antes, diferencias={u: sorted(set(despues.get(u, [])) ^ set(antes.get(u, []))) for u in set(antes) | set(despues)
                                                                       if set(despues.get(u, [])) != set(antes.get(u, []))})
    caso('bd_rechaza_politica_sin_area', rechaza("UPDATE areas_requerimiento SET solo_usuarios_area=true WHERE area_organizacional_id IS NULL", 'ck_areas_req_solo_area_vinculada'))
    vinculada = q('SELECT min(id) FROM areas_requerimiento WHERE area_organizacional_id IS NOT NULL')
    previo_dg = huella()
    # La reversión no amplía el acceso en silencio: con la política encendida o una excepción activa, se detiene y no cambia nada.
    q(f'UPDATE areas_requerimiento SET solo_usuarios_area=true WHERE id={vinculada}')
    rc, log = alembic('downgrade', PREVIA)
    caso('downgrade_se_detiene_con_politica_encendida', rc != 0 and 'reversión detenida' in log and q('SELECT version_num FROM alembic_version') == CABEZA
         and q(f'SELECT solo_usuarios_area FROM areas_requerimiento WHERE id={vinculada}') == 't', log=log[-200:])
    q(f'UPDATE areas_requerimiento SET solo_usuarios_area=false WHERE id={vinculada}')
    u = q("SELECT id FROM usuarios WHERE username='consulta.uat'"); t = q("SELECT tenant_id FROM usuarios WHERE username='consulta.uat'")
    g = q(f"INSERT INTO asignaciones_permiso(permiso_id,usuario_id,scope_mode,activo) SELECT id,{u},'RESTRICTED',true FROM permisos WHERE codigo='{PERMISO}' RETURNING id").splitlines()[0]
    q(f"INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave) SELECT {g},id,'tenant','{t}' FROM permisos WHERE codigo='{PERMISO}'")
    rc, log = alembic('downgrade', PREVIA)
    caso('downgrade_se_detiene_con_excepcion_activa', rc != 0 and 'excepciones activas=1' in log and q('SELECT version_num FROM alembic_version') == CABEZA, log=log[-200:])
    # Revocada como lo hace la aplicación: sin alcances y la concesión inactiva.
    q(f'DELETE FROM alcances_permiso WHERE asignacion_permiso_id={g}'); q(f'UPDATE asignaciones_permiso SET activo=false WHERE id={g}')
    rc, log = alembic('downgrade', PREVIA)
    caso('downgrade', rc == 0 and q('SELECT version_num FROM alembic_version') == PREVIA and huella() == previo
         and q(f"SELECT count(*) FROM permisos WHERE codigo='{PERMISO}'") == '0'
         and q("SELECT count(*) FROM information_schema.columns WHERE table_name='areas_requerimiento' AND column_name='solo_usuarios_area'") == '0'
         and foto(CODIGO_UAT010) == antes, log=log)
    rc, log = alembic('upgrade', 'head')
    caso('reupgrade', rc == 0 and q('SELECT version_num FROM alembic_version') == CABEZA and huella() == previo_dg and foto() == despues, log=log)
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{COPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); DUMP.unlink(missing_ok=True)
    caso('copia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{COPIA}'", 'postgres') == '0' and not DUMP.exists())
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'MIGRACION_HISTORICA_UAT010B.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
print('TOTAL', sum(v['ok'] for v in R.values()), '/', len(R))
