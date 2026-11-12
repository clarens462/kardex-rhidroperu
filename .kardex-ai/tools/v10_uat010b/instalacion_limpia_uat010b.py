"""UAT-010B: instalación LIMPIA con el instalador normal de la rama (scripts/instalar_cliente.py) sobre una base vacía nueva de este clúster
desechable. Comprueba cabeza d1e2f3a4b5c6 y 142 permisos; que requerimientos.crear_otras_areas existe con alcances area/tenant y SIN
concesiones; que la política queda apagada en todas las configuraciones y su CHECK presente; que la matriz de roles y las concesiones del
administrador inicial no cambian respecto de UAT-010. Borra la base. Resultado: resultados/INSTALACION_LIMPIA_UAT010B.json."""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

LIMPIA = 'kardex_limpia_uat010b'; R = {}; PERMISO = 'requerimientos.crear_otras_areas'


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:300], flush=True)


def q(sql): return psql(sql, LIMPIA)


assert not FASE_BASE; codigo_certificado(); iniciar_pg(); verificar_identidad()
psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{LIMPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {LIMPIA}', 'postgres')
try:
    secretos = RUN / 'secretos_instalacion_limpia'; shutil.rmtree(secretos, ignore_errors=True); secretos.mkdir(parents=True)
    psql(f'CREATE DATABASE {LIMPIA} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {LIMPIA} FROM PUBLIC', 'postgres')
    adm = SEC / 'adm_limpia.tmp'; adm.write_text(leer('admin.uat'))
    try:
        r = subprocess.run([PY, 'scripts/instalar_cliente.py', '--config', str(HERR / 'cliente_uat.json'), '--expected-db', LIMPIA, '--expected-host', '127.0.0.1', '--expected-port', str(PG),
                            '--expected-server', psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres'), '--clave-archivo', str(adm), '--secretos-dir', str(secretos)],
                           cwd=str(BACK), env=env_api(LIMPIA) | dict(KARDEX_INSTALL_DATABASE_URL=url_su(LIMPIA)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=1800)
    finally:
        adm.unlink(missing_ok=True); shutil.rmtree(secretos, ignore_errors=True)
    caso('instalador_normal', r.returncode == 0, salida=ocultar((r.stdout + r.stderr)[-300:]))
    caso('cabeza_uat010b', q('SELECT version_num FROM alembic_version') == 'd1e2f3a4b5c6')
    caso('permisos_142', q('SELECT count(DISTINCT codigo) FROM permisos') == '142' and q(f"SELECT origen||':'||activo FROM permisos WHERE codigo='{PERMISO}'") == 'SYSTEM_DEFINED:true'
         and q(f"SELECT string_agg(t.tipo_recurso, ',' ORDER BY t.tipo_recurso) FROM permiso_tipos_alcance t JOIN permisos p ON p.id=t.permiso_id WHERE p.codigo='{PERMISO}'") == 'area,tenant')
    caso('excepcion_sin_concesiones', q(f"SELECT count(*) FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='{PERMISO}'") == '0')
    caso('politica_apagada_y_guardada', q('SELECT count(*) FROM areas_requerimiento') != '0' and q('SELECT count(*) FROM areas_requerimiento WHERE solo_usuarios_area') == '0'
         and q("SELECT count(*) FROM pg_constraint WHERE conname='ck_areas_req_solo_area_vinculada'") == '1')
    caso('matriz_de_roles_igual_que_uat010', q("SELECT string_agg(r.codigo||':'||n, ',' ORDER BY r.codigo) FROM (SELECT rol_id, count(*) n FROM asignaciones_permiso WHERE rol_id IS NOT NULL GROUP BY rol_id) x JOIN roles r ON r.id=x.rol_id")
         == 'ADMIN:121,ALMACEN:58,CONSULTA:18,CONTABILIDAD:26,HSE:84')
    caso('concesiones_admin_inicial_igual_que_uat010', q("SELECT count(*) FROM asignaciones_permiso a JOIN usuarios u ON u.id=a.usuario_id WHERE u.username='admin.uat'") == '18')
    caso('solo_areas_del_sistema', q("SELECT string_agg(codigo, ',' ORDER BY codigo) FROM areas_organizacionales") == 'ADMINISTRACION,PROVEEDORES_EXTERNOS')
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{LIMPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {LIMPIA}', 'postgres')
    caso('base_limpia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{LIMPIA}'", 'postgres') == '0')
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'INSTALACION_LIMPIA_UAT010B.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R) - len(fallos), '/', len(R), 'FALLOS', fallos)
