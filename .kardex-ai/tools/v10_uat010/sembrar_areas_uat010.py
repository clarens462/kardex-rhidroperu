"""DEV_UAT010: escenario ficticio de áreas para la aceptación funcional, por la API real de UAT-010 (sobre respaldos/migrada_uat010.dump).
Deja pendientes, a propósito, los recorridos del propietario: trabajadores sin área, las configuraciones SEGURIDAD y OPERACIONES sin vincular y
un área sin requerimientos. Guarda respaldos/sembrada_uat010.dump. Resultado sin secretos: SEMILLA_AREAS_UAT010.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar

assert not FASE_BASE; R = {}


def paso(n, r, *esp):
    ok = r.status_code in (esp or (200, 201)); R[n] = dict(ok=ok, estado=r.status_code, **({} if ok else dict(detalle=r.text[:300])))
    print('PASS' if ok else 'FAIL', n, '' if ok else r.text[:200], flush=True)
    return r.json() if ok and r.body[:1] in b'{[' else None


codigo_certificado(); iniciar_pg(); verificar_identidad(); iniciar_api()
assert psql('SELECT count(*) FROM areas_organizacionales') == '2', 'RESTAURAR_PRIMERO_migrada_uat010.dump'
h = entrar('admin.uat')
t = dict(x.split('|') for x in psql('SELECT nombre_completo, id FROM trabajadores').splitlines()); u = dict(x.split('|') for x in psql('SELECT username, id FROM usuarios').splitlines())
cfg = dict(x.split('|') for x in psql('SELECT codigo, id FROM areas_requerimiento').splitlines()); alm = dict(x.split('|') for x in psql('SELECT codigo, id FROM almacenes').splitlines())
adm = int(psql("SELECT id FROM areas_organizacionales WHERE codigo='ADMINISTRACION'"))
paso('administracion', h.crudo('PATCH', f'/api/areas/{adm}', json.dumps(dict(nombre='Administración', descripcion='Gerencia, finanzas y gestión de personal.')).encode()))
ope = paso('operaciones', h.post('/api/areas', dict(codigo='OPERACIONES', nombre='Operaciones de campo', descripcion='Cuadrillas de obra y mantenimiento.', responsable_trabajador_id=int(t['Luis Paredes Ficticio']))))['id']
norte = paso('ope_norte', h.post('/api/areas', dict(codigo='OPE-NORTE', nombre='Mantenimiento Norte', descripcion='Cuadrilla de la obra norte.', area_superior_id=ope, responsable_trabajador_id=int(t['Jorge Ticona Ficticio']))))['id']
log = paso('logistica', h.post('/api/areas', dict(codigo='LOGISTICA', nombre='Logística y almacén', descripcion='Recepción, despacho y control de stock.', responsable_trabajador_id=int(t['Ana Mendoza Ficticia']))))['id']
ssoma = paso('ssoma', h.post('/api/areas', dict(codigo='SSOMA', nombre='Seguridad y salud', descripcion='Prevención, EPP e inspecciones.')))['id']
proy = paso('proyectos_2025', h.post('/api/areas', dict(codigo='PROYECTOS-2025', nombre='Proyectos 2025', descripcion='Área cerrada; conserva su historial.')))['id']
paso('trab_operaciones', h.post(f'/api/areas/{ope}/trabajadores', dict(trabajador_ids=[int(t['Luis Paredes Ficticio'])])))
paso('trab_norte', h.post(f'/api/areas/{norte}/trabajadores', dict(trabajador_ids=[int(t['Jorge Ticona Ficticio'])])))
paso('trab_logistica', h.post(f'/api/areas/{log}/trabajadores', dict(trabajador_ids=[int(t[n]) for n in ('Ana Mendoza Ficticia', 'Pedro Rojas Ficticio', 'Sonia Lima Ficticia')])))
paso('trab_ssoma', h.post(f'/api/areas/{ssoma}/trabajadores', dict(trabajador_ids=[int(t['Carmen Huamán Ficticia'])])))
paso('trab_admin', h.post(f'/api/areas/{adm}/trabajadores', dict(trabajador_ids=[int(t['Rosa Quispe Ficticia'])])))
for usuario, area in (('almacen.uat', log), ('jefe.uat', ope), ('hse.uat', ssoma), ('consulta.uat', norte)):
    paso(f'usuario_{usuario}', h.put(f'/api/areas/usuarios/{u[usuario]}/area', dict(area_id=area)))
paso('vincular_almacen', h.post(f'/api/areas/{log}/configuracion/vincular', dict(configuracion_id=int(cfg['ALMACEN']))))
nc = paso('config_norte', h.post(f'/api/areas/{norte}/configuracion', dict(codigo='OPE-NORTE')))
if nc:
    paso('config_norte_almacen', h.put(f"/api/almacenes/areas-requerimiento/{nc['id']}/almacenes/{alm['ALM-GEN']}", dict(activo=True, catalogo_abierto=False)))
    ids = psql('SELECT id FROM productos WHERE activo ORDER BY codigo LIMIT 5').split()
    paso('config_norte_lista', h.put(f"/api/almacenes/areas-requerimiento/{nc['id']}/almacenes/{alm['ALM-GEN']}/productos", dict(producto_ids=[int(x) for x in ids])))
paso('cerrar_proyectos_2025', h.post(f'/api/areas/{proy}/estado', dict(activo=False, motivo='Proyectos del año cerrados; se conserva el historial.')))
fallos = [k for k, v in R.items() if not v['ok']]
R['_resumen'] = dict(areas=psql("SELECT string_agg(codigo||(CASE WHEN activo THEN '' ELSE '(inactiva)' END), ', ' ORDER BY id) FROM areas_organizacionales"),
                     trabajadores_sin_area=psql('SELECT count(*) FROM trabajadores WHERE activo AND area_organizacional_id IS NULL'),
                     configuraciones_sin_area=psql("SELECT string_agg(codigo, ', ' ORDER BY codigo) FROM areas_requerimiento WHERE area_organizacional_id IS NULL"), fallos=fallos)
(RAIZ / 'SEMILLA_AREAS_UAT010.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
d = subprocess.run([str(BIN / 'pg_dump.exe'), '-h', '127.0.0.1', '-p', str(PG), '-U', 'postgres', '-w', '-Fc', '-f', str(RESPALDOS / 'sembrada_uat010.dump'), DB], env=env_su(), capture_output=True, text=True)
print('TOTAL', sum(v['ok'] for k, v in R.items() if not k.startswith('_')), '/', len(R) - 1, 'FALLOS', fallos, 'RESPALDO', d.returncode); print(json.dumps(R['_resumen'], ensure_ascii=False))
