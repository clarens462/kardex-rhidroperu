"""UAT-010: instalación LIMPIA con el instalador normal de la rama (scripts/instalar_cliente.py) sobre una base vacía nueva de este clúster
desechable. Comprueba cabeza c0d1e2f3a4b5 y 141 permisos; que no se crean áreas comerciales (solo las 2 técnicas del sistema); que areas.ver
queda solo en el rol ADMIN y areas.gestionar solo como concesión personal del administrador inicial (exactamente un gestor); columnas nulas y
guardas de la base. Borra la base. Resultado: resultados/INSTALACION_LIMPIA_UAT010.json."""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

LIMPIA = 'kardex_limpia_uat010'; R = {}
FOTO = Path(__file__).with_name('migracion_historica_uat010.py').read_text(encoding='utf-8').split("FOTO = '''", 1)[1].split("'''", 1)[0]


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
                           cwd=str(BACK), env=env_api(LIMPIA) | dict(KARDEX_INSTALL_DATABASE_URL=url_su(LIMPIA)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=900)
    finally:
        adm.unlink(missing_ok=True); shutil.rmtree(secretos, ignore_errors=True)
    caso('instalador_normal', r.returncode == 0, salida=ocultar((r.stdout + r.stderr)[-300:]))
    caso('cabeza_uat010', q('SELECT version_num FROM alembic_version') == 'c0d1e2f3a4b5')
    caso('permisos_141', q('SELECT count(DISTINCT codigo) FROM permisos') == '141' and q("SELECT count(*) FROM permisos WHERE codigo IN ('areas.ver','areas.gestionar') AND activo") == '2')
    caso('solo_areas_del_sistema', q("SELECT string_agg(codigo, ',' ORDER BY codigo) FROM areas_organizacionales") == 'ADMINISTRACION,PROVEEDORES_EXTERNOS')
    caso('areas_ver_solo_rol_admin', q("""SELECT string_agg(coalesce(r.codigo,'usuario:'||a.usuario_id)||':'||a.scope_mode, ',') FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id
        LEFT JOIN roles r ON r.id=a.rol_id WHERE p.codigo='areas.ver'""") == 'ADMIN:GLOBAL')
    gestores = q("""SELECT string_agg(u.username||':'||a.scope_mode||':'||s.tipo_recurso||':'||(s.recurso_clave=u.tenant_id::text)::text, ',') FROM asignaciones_permiso a
        JOIN permisos p ON p.id=a.permiso_id JOIN usuarios u ON u.id=a.usuario_id JOIN alcances_permiso s ON s.asignacion_permiso_id=a.id WHERE p.codigo='areas.gestionar'""")
    caso('un_solo_gestor_inicial_restringido', gestores == 'admin.uat:RESTRICTED:tenant:true' and
         q("SELECT count(*) FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='areas.gestionar' AND a.rol_id IS NOT NULL") == '0', gestores=gestores)
    caso('matriz_de_roles_mas_areas_ver', q("SELECT count(*) FROM asignaciones_permiso a JOIN roles r ON r.id=a.rol_id WHERE r.codigo='ADMIN'") == '121'
         and q("SELECT string_agg(r.codigo||':'||n, ',' ORDER BY r.codigo) FROM (SELECT rol_id, count(*) n FROM asignaciones_permiso WHERE rol_id IS NOT NULL GROUP BY rol_id) x JOIN roles r ON r.id=x.rol_id")
         == 'ADMIN:121,ALMACEN:58,CONSULTA:18,CONTABILIDAD:26,HSE:84')
    salida = subprocess.run([PY, '-c', FOTO], cwd=str(BACK), env=env_api(LIMPIA) | dict(URL_MIGRACION=url_su(LIMPIA)), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900, stdin=subprocess.DEVNULL).stdout
    foto = json.loads(next(l for l in salida.splitlines() if l.startswith('FOTO='))[5:])
    caso('admin_inicial_ve_y_gestiona', {'areas.ver', 'areas.gestionar'} <= set(foto.get('admin.uat', [])))
    caso('configuraciones_del_cliente_sin_area', q('SELECT count(*) FROM areas_requerimiento') != '0' and q('SELECT count(*) FROM areas_requerimiento WHERE area_organizacional_id IS NOT NULL') == '0')
    caso('columnas_nuevas_nulas', q("""SELECT count(*) FROM information_schema.columns WHERE (table_name='areas_organizacionales' AND column_name IN ('descripcion','area_superior_id','responsable_trabajador_id'))
        OR (table_name IN ('trabajadores','areas_requerimiento') AND column_name='area_organizacional_id')""") == '5'
         and q("SELECT count(*) FROM information_schema.columns WHERE column_name IN ('area_superior_id','responsable_trabajador_id','descripcion','area_organizacional_id') AND table_name IN ('areas_organizacionales','trabajadores','areas_requerimiento') AND is_nullable='NO'") == '0')
    caso('guardas_de_la_base', q("SELECT count(*) FROM pg_trigger WHERE tgname IN ('kardex_area_jerarquia_guard','kardex_trabajador_area_guard')") == '2'
         and q("SELECT count(*) FROM pg_constraint WHERE conname IN ('fk_areas_org_superior_tenant','fk_areas_org_responsable_tenant','ck_areas_org_superior_distinta','fk_trabajadores_area_org_tenant','fk_areas_req_area_org_tenant','uq_trabajadores_id_tenant')") == '6'
         and q("SELECT count(*) FROM pg_indexes WHERE indexname='uq_areas_req_area_organizacional'") == '1')
    caso('auditoria_instalacion', q("SELECT count(*) FROM auditoria WHERE accion='INSTALACION_INICIAL' AND detalle LIKE '%areas.gestionar%'") == '1')
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{LIMPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {LIMPIA}', 'postgres')
    caso('base_limpia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{LIMPIA}'", 'postgres') == '0')
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'INSTALACION_LIMPIA_UAT010.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R) - len(fallos), '/', len(R), 'FALLOS', fallos)
