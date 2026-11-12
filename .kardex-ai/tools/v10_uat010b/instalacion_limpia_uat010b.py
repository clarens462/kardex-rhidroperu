"""UAT-010B: instalación LIMPIA con el instalador normal de la rama (scripts/instalar_cliente.py) sobre una base vacía nueva de este clúster
desechable. Comprueba cabeza d1e2f3a4b5c6 y 142 permisos; que requerimientos.crear_otras_areas existe con alcances area/tenant y SIN
concesiones; que la política queda apagada en todas las configuraciones y su CHECK presente; que la matriz de roles y las concesiones del
administrador inicial son IDÉNTICAS a las de una instalación con el código certificado 5bd889d (mismo instalador, mismo clúster).
Intento 1 esperaba 18 concesiones personales tomadas de otro fixture (test_commercial_bootstrap): error del ejecutor. Borra las bases. Resultado: resultados/INSTALACION_LIMPIA_UAT010B.json."""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

LIMPIA, LIMPIA_BASE = 'kardex_limpia_uat010b', 'kardex_limpia_uat010b_base'; R = {}; BACK_BASE = Path('D:/KardexFixUAT010/backend'); PERMISO = 'requerimientos.crear_otras_areas'


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:300], flush=True)


def q(sql, db=LIMPIA): return psql(sql, db)


CONCESIONES = """SELECT coalesce(string_agg(x, '|' ORDER BY x), '') FROM (
  SELECT coalesce(r.codigo, 'u:' || u.username) || ':' || p.codigo || ':' || a.scope_mode || ':' || a.activo || ':' ||
         coalesce((SELECT string_agg(s.tipo_recurso || '=' || (s.recurso_clave = coalesce(u.tenant_id, r.tenant_id)::text)::text, ',' ORDER BY s.tipo_recurso)
                   FROM alcances_permiso s WHERE s.asignacion_permiso_id = a.id), '-') AS x
  FROM asignaciones_permiso a JOIN permisos p ON p.id = a.permiso_id LEFT JOIN roles r ON r.id = a.rol_id LEFT JOIN usuarios u ON u.id = a.usuario_id) t"""


def instalar(db, back):
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{db}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {db}', 'postgres')
    secretos = RUN / ('secretos_' + db); shutil.rmtree(secretos, ignore_errors=True); secretos.mkdir(parents=True)
    psql(f'CREATE DATABASE {db} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {db} FROM PUBLIC', 'postgres')
    adm = SEC / ('adm_' + db + '.tmp'); adm.write_text(leer('admin.uat'))
    try:
        return subprocess.run([PY, 'scripts/instalar_cliente.py', '--config', str(HERR / 'cliente_uat.json'), '--expected-db', db, '--expected-host', '127.0.0.1', '--expected-port', str(PG),
                               '--expected-server', psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres'), '--clave-archivo', str(adm), '--secretos-dir', str(secretos)],
                              cwd=str(back), env=env_api(db) | dict(KARDEX_INSTALL_DATABASE_URL=url_su(db)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=1800)
    finally:
        adm.unlink(missing_ok=True); shutil.rmtree(secretos, ignore_errors=True)


assert not FASE_BASE; codigo_certificado(); iniciar_pg(); verificar_identidad()
try:
    r = instalar(LIMPIA, BACK)
    caso('instalador_normal', r.returncode == 0, salida=ocultar((r.stdout + r.stderr)[-300:]))
    caso('cabeza_uat010b', q('SELECT version_num FROM alembic_version') == 'd1e2f3a4b5c6')
    caso('permisos_142', q('SELECT count(DISTINCT codigo) FROM permisos') == '142' and q(f"SELECT origen||':'||activo FROM permisos WHERE codigo='{PERMISO}'") == 'SYSTEM_DEFINED:true'
         and q(f"SELECT string_agg(t.tipo_recurso, ',' ORDER BY t.tipo_recurso) FROM permiso_tipos_alcance t JOIN permisos p ON p.id=t.permiso_id WHERE p.codigo='{PERMISO}'") == 'area,tenant')
    caso('excepcion_sin_concesiones', q(f"SELECT count(*) FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='{PERMISO}'") == '0')
    caso('politica_apagada_y_guardada', q('SELECT count(*) FROM areas_requerimiento') != '0' and q('SELECT count(*) FROM areas_requerimiento WHERE solo_usuarios_area') == '0'
         and q("SELECT count(*) FROM pg_constraint WHERE conname='ck_areas_req_solo_area_vinculada'") == '1')
    caso('matriz_de_roles_igual_que_uat010', q("SELECT string_agg(r.codigo||':'||n, ',' ORDER BY r.codigo) FROM (SELECT rol_id, count(*) n FROM asignaciones_permiso WHERE rol_id IS NOT NULL GROUP BY rol_id) x JOIN roles r ON r.id=x.rol_id")
         == 'ADMIN:121,ALMACEN:58,CONSULTA:18,CONTABILIDAD:26,HSE:84')
    rb = instalar(LIMPIA_BASE, BACK_BASE)
    caso('instalador_5bd889d_misma_configuracion', rb.returncode == 0 and q('SELECT version_num FROM alembic_version', LIMPIA_BASE) == 'c0d1e2f3a4b5', salida=ocultar((rb.stdout + rb.stderr)[-300:]))
    nuevas, base = q(CONCESIONES).split('|'), q(CONCESIONES, LIMPIA_BASE).split('|')
    caso('concesiones_identicas_a_5bd889d', nuevas == base and len(base) > 100, solo_rama=sorted(set(nuevas) - set(base))[:10], solo_base=sorted(set(base) - set(nuevas))[:10], total=len(nuevas))
    caso('catalogo_solo_suma_el_permiso_nuevo', set(q('SELECT codigo FROM permisos').splitlines()) - set(q('SELECT codigo FROM permisos', LIMPIA_BASE).splitlines()) == {PERMISO}
         and not set(q('SELECT codigo FROM permisos', LIMPIA_BASE).splitlines()) - set(q('SELECT codigo FROM permisos').splitlines()))
    caso('solo_areas_del_sistema', q("SELECT string_agg(codigo, ',' ORDER BY codigo) FROM areas_organizacionales") == 'ADMINISTRACION,PROVEEDORES_EXTERNOS')
finally:
    for db in (LIMPIA, LIMPIA_BASE):
        psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{db}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {db}', 'postgres')
    caso('bases_limpias_eliminadas', psql(f"SELECT count(*) FROM pg_database WHERE datname IN ('{LIMPIA}','{LIMPIA_BASE}')", 'postgres') == '0')
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'INSTALACION_LIMPIA_UAT010B.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R) - len(fallos), '/', len(R), 'FALLOS', fallos)
sys.exit(1 if fallos else 0)
