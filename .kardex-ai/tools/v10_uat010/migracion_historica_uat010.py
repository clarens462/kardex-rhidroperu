"""UAT-010: migración c0d1e2f3a4b5 sobre una base CON HISTÓRICOS (329b3eb + semillas demo, UAT-009, UAT-009B e histórico UAT-010).
Copia (pg_dump, solo lectura) la base de esta instancia mientras está en b9d0e1f2a3b4, la restaura como kardex_historico_uat010, aplica upgrade con
el código de UAT-010 y verifica:
- ninguna fila de negocio cambia (huellas por tabla, sin las columnas nuevas), requerimientos y movimientos idénticos;
- columnas nuevas nulas: ningún trabajador ni configuración se asigna por coincidencia de texto;
- permisos efectivos de TODOS los usuarios (motor evaluar_permiso, por organización y por almacén) antes y después: la única diferencia
  admitida es areas.ver para cuentas con rol ADMIN y areas.gestionar para quien hoy gestiona áreas (ADMIN + almacenes.editar);
- guardas de la base (organización cruzada, ciclos, área técnica, área inactiva) y downgrade/upgrade.
Borra la copia al terminar. Resultado: resultados/MIGRACION_HISTORICA_UAT010.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *

COPIA = 'kardex_historico_uat010'; DUMP = RAIZ / 'run' / 'historico_uat010.dump'; R = {}
NUEVAS = ('descripcion', 'area_superior_id', 'responsable_trabajador_id', 'area_organizacional_id')
TABLAS = ('productos', 'proyectos', 'almacenes', 'trabajadores', 'cargos', 'usuarios', 'areas_organizacionales', 'areas_requerimiento', 'areas_requerimiento_almacenes',
          'catalogo_requerimiento_productos', 'requerimientos', 'requerimiento_detalles', 'movimientos', 'movimiento_detalles', 'lotes', 'consumos_fifo', 'stock_almacen',
          'ordenes_compra', 'roles', 'usuarios_proyectos')
PREVIA, CABEZA = 'b9d0e1f2a3b4', 'c0d1e2f3a4b5'
ALCANCES_PREVIOS = "SELECT count(*)||':'||md5(string_agg(to_jsonb(s)::text, '|' ORDER BY s.id)) FROM alcances_permiso s JOIN permisos p ON p.id=s.permiso_id WHERE p.codigo NOT LIKE 'areas.%%'"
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


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False)[:400], flush=True)


def huella(db):
    fila = "(to_jsonb(t)" + ''.join(f" - '{c}'" for c in NUEVAS) + ")::text"
    return {t: psql(f"SELECT count(*)||':'||coalesce(md5(string_agg({fila}, '|' ORDER BY {fila})),'') FROM {t} t", db) for t in TABLAS}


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
        psql(sql, COPIA); return False
    except SystemExit as e:
        return texto is None or texto in str(e)


assert not FASE_BASE, 'EJECUTAR_CON_EL_CODIGO_DE_UAT010'
codigo_certificado(); iniciar_pg(); verificar_identidad(); DUMP.parent.mkdir(exist_ok=True)
assert psql('SELECT version_num FROM alembic_version') == PREVIA, 'LA_INSTANCIA_YA_NO_ESTA_EN_LA_BASE_HISTORICA'
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(DUMP), DB], env=env_su(), capture_output=True, text=True)
caso('copia_solo_lectura_origen', d.returncode == 0, error=d.stderr[-200:])
try:
    psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); psql(f'CREATE DATABASE {COPIA} OWNER kardex_app', 'postgres')
    r = subprocess.run([str(BIN / 'pg_restore.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-d', COPIA, '--exit-on-error', str(DUMP)], env=env_su(), capture_output=True, text=True)
    caso('historico_en_b9d0', psql('SELECT version_num FROM alembic_version', COPIA) == PREVIA and r.returncode == 0, error=r.stderr[-200:])
    caso('historico_con_datos', all(int(psql(f'SELECT count(*) FROM {t}', COPIA)) > 0 for t in ('requerimientos', 'movimientos', 'trabajadores', 'areas_requerimiento')),
         requerimientos=psql('SELECT count(*) FROM requerimientos', COPIA), trabajadores=psql('SELECT count(*) FROM trabajadores', COPIA))
    previo = huella(COPIA); antes = foto(Path('D:/KardexFixUAT009B/backend'))  # permisos efectivos con el código histórico
    asign_antes = psql("SELECT count(*) FROM asignaciones_permiso", COPIA); alcances_antes = psql(ALCANCES_PREVIOS, COPIA)
    rc, log = alembic('upgrade', 'head'); caso('upgrade_historico', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == CABEZA, log=log)
    caso('upgrade_no_altera_filas', huella(COPIA) == previo, cambios=[t for t, v in huella(COPIA).items() if v != previo[t]])
    caso('alcances_previos_intactos', psql(ALCANCES_PREVIOS, COPIA) == alcances_antes and psql("SELECT count(*) FROM alcances_permiso s JOIN permisos p ON p.id=s.permiso_id WHERE p.codigo LIKE 'areas.%%'", COPIA) == '1')
    caso('ningun_trabajador_asignado_por_texto', psql('SELECT count(*) FROM trabajadores WHERE area_organizacional_id IS NOT NULL', COPIA) == '0',
         con_texto=psql("SELECT count(*) FROM trabajadores WHERE coalesce(area,'')<>''", COPIA))
    caso('texto_libre_conservado', psql("SELECT md5(string_agg(coalesce(area,'∅'), '|' ORDER BY id)) FROM trabajadores", COPIA) == psql("SELECT md5(string_agg(coalesce(area,'∅'), '|' ORDER BY id)) FROM trabajadores", DB))
    caso('ninguna_configuracion_vinculada_sola', psql('SELECT count(*) FROM areas_requerimiento WHERE area_organizacional_id IS NOT NULL', COPIA) == '0')
    caso('ninguna_area_nueva_ni_jerarquia', psql('SELECT count(*) FROM areas_organizacionales WHERE area_superior_id IS NOT NULL OR responsable_trabajador_id IS NOT NULL OR descripcion IS NOT NULL', COPIA) == '0'
         and psql('SELECT count(*) FROM areas_organizacionales', COPIA) == psql('SELECT count(*) FROM areas_organizacionales', DB))
    caso('catalogo_141', psql('SELECT count(DISTINCT codigo) FROM permisos', COPIA) == '141')
    despues = foto()
    # Un permiso GLOBAL vale para cualquier recurso de la organización (también por almacén): se compara por código de permiso.
    nuevos = {u: sorted({c.split('@')[0] for c in set(despues.get(u, [])) - set(antes.get(u, []))}) for u in despues}
    perdidos = {u: sorted(set(antes.get(u, [])) - set(despues.get(u, []))) for u in antes}
    admins = psql("SELECT string_agg(username, ',' ORDER BY username) FROM usuarios WHERE rol='ADMIN' AND activo", COPIA).split(',')
    esperado = {u: sorted((['areas.gestionar'] if u == 'admin.uat' else []) + (['areas.ver'] if u in admins else [])) for u in despues}
    caso('ningun_permiso_perdido', not any(perdidos.values()), perdidos={k: v for k, v in perdidos.items() if v})
    caso('solo_los_permisos_aprobados_se_agregan', nuevos == esperado, nuevos={k: v for k, v in nuevos.items() if v}, esperado={k: v for k, v in esperado.items() if v})
    caso('admin2_sin_almacenes_editar_no_gestiona', 'areas.gestionar' not in despues.get('admin2.uat', []) and 'areas.ver' in despues.get('admin2.uat', []))
    caso('proveedor_y_otros_roles_sin_cambios', all(not nuevos[u] for u in despues if u not in admins))
    caso('concesiones_iniciales_exactas', int(psql('SELECT count(*) FROM asignaciones_permiso', COPIA)) - int(asign_antes) == 1 + 1 and
         psql("SELECT count(*) FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='areas.gestionar' AND a.rol_id IS NOT NULL", COPIA) == '0',
         agregadas=int(psql('SELECT count(*) FROM asignaciones_permiso', COPIA)) - int(asign_antes))
    caso('concesion_inicial_auditada', psql("SELECT count(*) FROM auditoria WHERE accion='CONCESION_INICIAL_AREAS'", COPIA) == psql('SELECT count(*) FROM tenants', COPIA))
    # Guardas de la base.
    t = psql('SELECT min(id) FROM tenants', COPIA); adm = psql("SELECT id FROM areas_organizacionales WHERE codigo='ADMINISTRACION'", COPIA)
    tec = psql("SELECT id FROM areas_organizacionales WHERE codigo='PROVEEDORES_EXTERNOS'", COPIA); trab = psql('SELECT min(id) FROM trabajadores WHERE activo', COPIA)
    psql(f"INSERT INTO tenants(codigo,nombre,activo) VALUES('UAT_OTRA_ORG','Otra organización ficticia',true)", COPIA)
    otra = psql("SELECT id FROM tenants WHERE codigo='UAT_OTRA_ORG'", COPIA)
    psql(f"INSERT INTO areas_organizacionales(tenant_id,codigo,nombre) VALUES({otra},'AJENA','Área ajena')", COPIA); ajena = psql("SELECT id FROM areas_organizacionales WHERE codigo='AJENA'", COPIA)
    caso('bd_rechaza_trabajador_en_area_de_otra_organizacion', rechaza(f'UPDATE trabajadores SET area_organizacional_id={ajena} WHERE id={trab}'))
    caso('bd_rechaza_superior_de_otra_organizacion', rechaza(f'UPDATE areas_organizacionales SET area_superior_id={ajena} WHERE id={adm}', 'fk_areas_org_superior_tenant'))
    caso('bd_rechaza_configuracion_de_otra_organizacion', rechaza(f"UPDATE areas_requerimiento SET area_organizacional_id={ajena} WHERE codigo='ALMACEN'", 'fk_areas_req_area_org_tenant'))
    caso('bd_rechaza_trabajador_en_area_tecnica', rechaza(f'UPDATE trabajadores SET area_organizacional_id={tec} WHERE id={trab}', 'TRABAJADOR_AREA_NO_ASIGNABLE'))
    psql(f"INSERT INTO areas_organizacionales(tenant_id,codigo,nombre) VALUES({t},'H1','H1'),({t},'H2','H2')", COPIA)
    h1, h2 = psql("SELECT id FROM areas_organizacionales WHERE codigo='H1'", COPIA), psql("SELECT id FROM areas_organizacionales WHERE codigo='H2'", COPIA)
    psql(f'UPDATE areas_organizacionales SET area_superior_id={h1} WHERE id={h2}', COPIA)
    caso('bd_rechaza_ciclo', rechaza(f'UPDATE areas_organizacionales SET area_superior_id={h2} WHERE id={h1}', 'AREA_JERARQUIA_CICLICA'))
    caso('bd_rechaza_autorreferencia', rechaza(f'UPDATE areas_organizacionales SET area_superior_id={h1} WHERE id={h1}'))
    psql(f'UPDATE areas_organizacionales SET activo=false WHERE id={h1}', COPIA)
    caso('bd_rechaza_trabajador_en_area_inactiva', rechaza(f'UPDATE trabajadores SET area_organizacional_id={h1} WHERE id={trab}', 'TRABAJADOR_AREA_NO_ASIGNABLE'))
    psql(f"UPDATE trabajadores SET area_organizacional_id={h2} WHERE id={trab}", COPIA)
    caso('bd_acepta_area_activa_propia', psql(f'SELECT area_organizacional_id FROM trabajadores WHERE id={trab}', COPIA) == h2)
    psql(f'UPDATE trabajadores SET area_organizacional_id=NULL WHERE id={trab}', COPIA); psql(f'DELETE FROM areas_organizacionales WHERE id IN ({h2},{h1},{ajena})', COPIA)
    psql(f"DELETE FROM tenants WHERE id={otra}", COPIA)
    caso('bd_rechaza_vinculo_doble', rechaza(f"UPDATE areas_requerimiento SET area_organizacional_id={adm} WHERE codigo IN ('ALMACEN','SEGURIDAD')", 'uq_areas_req_area_organizacional'))
    previo_dg = huella(COPIA)
    rc, log = alembic('downgrade', PREVIA)
    caso('downgrade', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == PREVIA and huella(COPIA) == previo
         and psql("SELECT count(*) FROM permisos WHERE codigo LIKE 'areas.%%'", COPIA) == '0'
         and psql("SELECT count(*) FROM information_schema.columns WHERE table_name IN ('trabajadores','areas_requerimiento','areas_organizacionales') AND column_name IN ('area_organizacional_id','area_superior_id','descripcion','responsable_trabajador_id')", COPIA) == '0'
         and foto(Path('D:/KardexFixUAT009B/backend')) == antes, log=log)
    rc, log = alembic('upgrade', 'head')
    caso('reupgrade', rc == 0 and psql('SELECT version_num FROM alembic_version', COPIA) == CABEZA and huella(COPIA) == previo_dg and foto() == despues, log=log)
finally:
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='{COPIA}'", 'postgres'); psql(f'DROP DATABASE IF EXISTS {COPIA}', 'postgres'); DUMP.unlink(missing_ok=True)
    caso('copia_eliminada', psql(f"SELECT count(*) FROM pg_database WHERE datname='{COPIA}'", 'postgres') == '0' and not DUMP.exists())
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'MIGRACION_HISTORICA_UAT010.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
print('TOTAL', sum(v['ok'] for v in R.values()), '/', len(R))
