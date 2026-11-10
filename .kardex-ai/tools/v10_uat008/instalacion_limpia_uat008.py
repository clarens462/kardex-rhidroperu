"""UAT-008: instalación LIMPIA con el instalador normal de la rama (scripts/instalar_cliente.py) sobre una base vacía nueva de este clúster
desechable. Comprueba cabeza b8c9d0e1f2a3, 139 permisos, tabla de políticas vacía (predeterminada: obligatoria), columnas y restricciones; luego borra la base. Resultado: resultados/INSTALACION_LIMPIA.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

LIMPIA = 'kardex_limpia_uat008'; R = {}


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:300], flush=True)


iniciar_pg(); verificar_identidad()
psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{LIMPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {LIMPIA}', 'postgres')
try:
    # Mismo procedimiento que uat.instalar_base, con un directorio de secretos propio y vacío (el instalador se niega a reutilizar uno con contenido).
    import shutil
    secretos = RUN / 'secretos_instalacion_limpia'; shutil.rmtree(secretos, ignore_errors=True); secretos.mkdir(parents=True)
    psql(f'CREATE DATABASE {LIMPIA} OWNER kardex_app', 'postgres'); psql(f'REVOKE ALL ON DATABASE {LIMPIA} FROM PUBLIC', 'postgres')
    adm = SEC / 'adm_limpia.tmp'; adm.write_text(leer('admin.uat'))
    try:
        r = subprocess.run([PY, 'scripts/instalar_cliente.py', '--config', str(HERR / 'cliente_uat.json'), '--expected-db', LIMPIA, '--expected-host', '127.0.0.1', '--expected-port', str(PG),
                            '--expected-server', psql('SELECT system_identifier::text FROM pg_control_system()', 'postgres'), '--clave-archivo', str(adm), '--secretos-dir', str(secretos)],
                           cwd=str(BACK), env=env_api(LIMPIA) | dict(KARDEX_INSTALL_DATABASE_URL=url_su(LIMPIA)), capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=600)
    finally:
        adm.unlink(missing_ok=True); shutil.rmtree(secretos, ignore_errors=True)
    caso('instalador_normal', r.returncode == 0, salida=ocultar((r.stdout + r.stderr)[-300:]))
    caso('cabeza_uat008', psql('SELECT version_num FROM alembic_version', LIMPIA) == 'b9d0e1f2a3b4')
    caso('permisos_139', psql('SELECT count(DISTINCT codigo) FROM permisos', LIMPIA) == '139')
    caso('columnas_nuevas', psql("SELECT count(*) FROM information_schema.columns WHERE (table_name='productos' AND column_name IN ('peso_bruto_unitario','unidad_peso_bruto')) OR (table_name='proyectos' AND column_name='codigo_establecimiento_sunat')", LIMPIA) == '3')
    caso('sin_valores_iniciales', psql('SELECT count(*) FROM productos WHERE peso_bruto_unitario IS NOT NULL', LIMPIA) == '0' and psql('SELECT count(*) FROM proyectos WHERE codigo_establecimiento_sunat IS NOT NULL', LIMPIA) == '0')
    caso('restricciones', psql("SELECT count(*) FROM pg_constraint WHERE conname IN ('ck_productos_peso_bruto_completo','ck_productos_peso_bruto_valor','ck_proyectos_establecimiento_sunat')", LIMPIA) == '3')
    caso('clasificacion_destino', psql("SELECT count(*) FROM information_schema.columns WHERE table_name='proyectos' AND column_name IN ('clasificacion_ubicacion','punto_recepcion')", LIMPIA) == '2'
         and psql("SELECT count(*) FROM pg_constraint WHERE conname IN ('ck_proyectos_clasificacion_ubicacion','ck_proyectos_establecimiento_solo_propio','ck_proyectos_punto_recepcion')", LIMPIA) == '3')
    caso('politicas_tabla_vacia', psql("SELECT count(*) FROM pg_tables WHERE tablename='politicas_aprobacion_entrega'", LIMPIA) == '1' and psql('SELECT count(*) FROM politicas_aprobacion_entrega', LIMPIA) == '0')
    caso('instantaneas_politica', psql("SELECT count(*) FROM information_schema.columns WHERE table_name IN ('gre_simuladas','entrega_operaciones') AND column_name IN ('politica_aprobacion','politica_version')", LIMPIA) == '4')
    caso('disparadores_politica', psql("SELECT count(*) FROM pg_trigger WHERE tgname IN ('trg_politica_aprobacion_guard','trg_gre_simulada_politica_guard','trg_entrega_operacion_politica_guard')", LIMPIA) == '3')
    caso('duenio_kardex_app', psql("SELECT tableowner FROM pg_tables WHERE tablename='politicas_aprobacion_entrega'", LIMPIA) == 'kardex_app')
    caso('tablas_uat004_presentes', psql("SELECT count(*) FROM pg_tables WHERE tablename IN ('gre_simuladas','gre_simulada_respuestas')", LIMPIA) == '2')
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{LIMPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {LIMPIA}', 'postgres')
    caso('base_limpia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{LIMPIA}'", 'postgres') == '0')
(RAIZ / 'resultados' / 'INSTALACION_LIMPIA_UAT008.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
