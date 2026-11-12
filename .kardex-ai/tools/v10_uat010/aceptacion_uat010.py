"""UAT-010: aceptación por API real sobre la instancia desechable DEV_UAT010 (destructiva: después se restaura respaldos/migrada_uat010.dump).
Cubre permisos (sin escalada, el área no otorga nada), creación/edición, códigos duplicados, jerarquía, trabajadores, usuarios, desactivación
segura y transaccional, vínculo con requerimientos, catálogos/almacenes restringidos (investigación B), aislamiento entre organizaciones,
auditoría, concurrencia y reintentos. SQL solo para leer, salvo los fixtures de prueba marcados (segunda organización y una concesión temporal).
Resultado: resultados/API_ACEPTACION_UAT010.json."""
import datetime, json, sys, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import H, entrar

assert not FASE_BASE; R = {}
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
FOTO = Path(__file__).with_name('migracion_historica_uat010.py').read_text(encoding='utf-8').split("FOTO = '''", 1)[1].split("'''", 1)[0]


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False, default=str)[:400], flush=True)


def j(r):
    try: return r.json()
    except Exception: return None


def patch(h, ruta, datos): return h.crudo('PATCH', ruta, json.dumps(datos).encode())
def delete(h, ruta): return h.crudo('DELETE', ruta)
def q(sql): return psql(sql)
def psql_rechaza(sql):
    try:
        psql(sql); return False
    except SystemExit:
        return True


def auditoria(accion): return int(q(f"SELECT count(*) FROM auditoria WHERE accion='{accion}'"))


def foto():
    r = subprocess.run([PY, '-c', FOTO], cwd=str(BACK), env=env_api() | dict(URL_MIGRACION=url_su()), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900, stdin=subprocess.DEVNULL)
    linea = next((l for l in r.stdout.splitlines() if l.startswith('FOTO=')), None)
    if r.returncode or not linea: raise SystemExit('FOTO_FALLO: ' + ocultar(r.stderr[-400:]))
    return json.loads(linea[5:])


def en_paralelo(fns):
    out = [None] * len(fns); b = threading.Barrier(len(fns))
    def correr(i, f): b.wait(); out[i] = f()
    hs = [threading.Thread(target=correr, args=(i, f)) for i, f in enumerate(fns)]
    for t in hs: t.start()
    for t in hs: t.join()
    return out


codigo_certificado(); iniciar_pg(); verificar_identidad(); iniciar_api()
assert q('SELECT version_num FROM alembic_version') == 'c0d1e2f3a4b5'
FOTO_INICIAL = foto()
adm, adm2, alm, con, cont, hse, prov = (entrar(u) for u in ('admin.uat', 'admin2.uat', 'almacen.uat', 'consulta.uat', 'contabilidad.uat', 'hse.uat', 'proveedor.uat'))
T = q("SELECT id FROM tenants WHERE codigo='UAT_PROPIETARIO_V10'"); ADMIN_ID = q("SELECT id FROM usuarios WHERE username='admin.uat'")
trab = dict(x.split('|') for x in q("SELECT nombre_completo, id FROM trabajadores ORDER BY id").splitlines())
uid = dict(x.split('|') for x in q("SELECT username, id FROM usuarios ORDER BY id").splitlines())

# ---------------------------------------------------------------- 1. Permisos: quién ve, quién gestiona
caso('admin_ve_y_gestiona', j(adm.get('/api/areas/capacidades')) == dict(ver=True, gestionar=True, configurar_requerimientos=True))
caso('admin_sin_almacenes_editar_solo_lectura', j(adm2.get('/api/areas/capacidades')) == dict(ver=True, gestionar=False, configurar_requerimientos=False)
     and adm2.get('/api/areas').status_code == 200 and adm2.post('/api/areas', dict(codigo='NOPUEDE', nombre='No puede')).status_code == 403)
caso('otros_roles_sin_acceso', all(h.get('/api/areas').status_code == 403 for h in (alm, con, cont, hse)))
caso('proveedor_sin_acceso', prov.get('/api/areas').status_code == 403 and prov.post('/api/areas', dict(codigo='PROV', nombre='Proveedor')).status_code == 403)
caso('sin_sesion_401', H().get('/api/areas').status_code == 401)
caso('lectura_no_puede_escribir', all(r.status_code == 403 for r in (adm2.post('/api/areas/1/trabajadores', dict(trabajador_ids=[1])), adm2.put(f"/api/areas/usuarios/{uid['consulta.uat']}/area", dict(area_id=1)),
                                                                     adm2.post('/api/areas/1/estado', dict(activo=False, motivo='prueba de lectura')))))

# ---------------------------------------------------------------- 2. Crear y editar
audit0 = auditoria('CREAR_AREA')
ope = j(adm.post('/api/areas', dict(codigo='operaciones', nombre='Operaciones de campo', descripcion='Cuadrillas de obra y mantenimiento.', responsable_trabajador_id=int(trab['Luis Paredes Ficticio']))))
caso('crear_area', ope and q(f"SELECT codigo||'|'||nombre FROM areas_organizacionales WHERE id={ope['id']}") == 'OPERACIONES|Operaciones de campo')
OPE = ope['id']
r = adm.post('/api/areas', dict(codigo='OPERACIONES', nombre='Duplicada'))
caso('codigo_duplicado_409', r.status_code == 409 and 'Operaciones de campo' in r.text, estado=r.status_code)
caso('codigos_reservados_409', all(adm.post('/api/areas', dict(codigo=c, nombre='Reservada')).status_code == 409 for c in ('ADMINISTRACION', 'PROVEEDORES_EXTERNOS')))
caso('codigo_invalido_422', all(adm.post('/api/areas', dict(codigo=c, nombre='Inválida')).status_code == 422 for c in ('OPE SUR', 'Ñ1', '-X', 'A')))
caso('campo_extra_rechazado', adm.post('/api/areas', dict(codigo='EXTRA', nombre='Extra', tenant_id=999)).status_code == 422)
inactivo = trab['Tomás Inactivo Ficticio']
caso('responsable_inactivo_409', adm.post('/api/areas', dict(codigo='RESPINACT', nombre='Resp inactivo', responsable_trabajador_id=int(inactivo))).status_code == 409)
tec = int(q("SELECT id FROM areas_organizacionales WHERE codigo='PROVEEDORES_EXTERNOS'")); admin_area = int(q("SELECT id FROM areas_organizacionales WHERE codigo='ADMINISTRACION'"))
caso('superior_tecnica_409', adm.post('/api/areas', dict(codigo='HIJATEC', nombre='Hija técnica', area_superior_id=tec)).status_code == 409)
caso('superior_inexistente_404', adm.post('/api/areas', dict(codigo='HUERFANA', nombre='Huérfana', area_superior_id=999999)).status_code == 404)
caso('errores_no_escriben', auditoria('CREAR_AREA') == audit0 + 1 and q("SELECT count(*) FROM areas_organizacionales WHERE codigo IN ('RESPINACT','HIJATEC','HUERFANA','EXTRA')") == '0')
norte = j(adm.post('/api/areas', dict(codigo='OPE-NORTE', nombre='Mantenimiento Norte', area_superior_id=OPE)))['id']
log = j(adm.post('/api/areas', dict(codigo='LOGISTICA', nombre='Logística y almacén')))['id']
ssoma = j(adm.post('/api/areas', dict(codigo='SSOMA', nombre='Seguridad y salud')))['id']
caso('subarea_creada', q(f'SELECT area_superior_id FROM areas_organizacionales WHERE id={norte}') == str(OPE))
caso('editar_area', patch(adm, f'/api/areas/{OPE}', dict(nombre='Operaciones de campo (editada)', descripcion='Nueva descripción', responsable_trabajador_id=int(trab['Luis Paredes Ficticio']))).status_code == 200
     and q(f'SELECT nombre FROM areas_organizacionales WHERE id={OPE}') == 'Operaciones de campo (editada)' and auditoria('EDITAR_AREA') >= 1)
caso('codigo_no_editable', patch(adm, f'/api/areas/{OPE}', dict(nombre='X1', codigo='OTRO')).status_code == 422 and q(f'SELECT codigo FROM areas_organizacionales WHERE id={OPE}') == 'OPERACIONES')
caso('ciclo_rechazado', patch(adm, f'/api/areas/{OPE}', dict(nombre='Operaciones de campo (editada)', descripcion='Nueva descripción', area_superior_id=norte, responsable_trabajador_id=int(trab['Luis Paredes Ficticio']))).status_code == 409)
caso('autosuperior_rechazado', patch(adm, f'/api/areas/{norte}', dict(nombre='Mantenimiento Norte', area_superior_id=norte)).status_code == 409)
cadena, padre = [], norte
for i in range(4):
    r = adm.post('/api/areas', dict(codigo=f'NIVEL{i}', nombre=f'Nivel {i}', area_superior_id=padre)); cadena.append(r.status_code); padre = (j(r) or {}).get('id', padre)
caso('profundidad_limitada', cadena[:2] == [201, 201] and 409 in cadena, codigos=cadena)
caso('inicial_solo_nombre_y_descripcion', patch(adm, f'/api/areas/{admin_area}', dict(nombre='Administración', descripcion='Gerencia y finanzas')).status_code == 200
     and patch(adm, f'/api/areas/{admin_area}', dict(nombre='Administración', area_superior_id=OPE)).status_code == 409)
caso('tecnica_no_editable', patch(adm, f'/api/areas/{tec}', dict(nombre='Otra')).status_code == 409)

# ---------------------------------------------------------------- 3. Concurrencia: alta simultánea del mismo código
rs = en_paralelo([lambda: adm.post('/api/areas', dict(codigo='CARRERA', nombre='Carrera')) for _ in range(6)])
caso('alta_concurrente_un_solo_ganador', sorted(r.status_code for r in rs) == [201] + [409] * 5 and q("SELECT count(*) FROM areas_organizacionales WHERE codigo='CARRERA'") == '1',
     codigos=sorted(r.status_code for r in rs))

# ---------------------------------------------------------------- 4. Trabajadores
texto_antes = q("SELECT md5(string_agg(coalesce(area,'∅'), '|' ORDER BY id)) FROM trabajadores")
cand = j(adm.get('/api/areas/trabajadores?alcance=sin_area'))
caso('candidatos_solo_activos_con_texto_de_referencia', cand and all(c['area'] is None for c in cand['items']) and inactivo not in {str(c['id']) for c in cand['items']}
     and any(c['texto_anterior'] for c in cand['items']) and cand['sin_area'] == len(cand['items']))
tres = [int(trab[n]) for n in ('Luis Paredes Ficticio', 'Marco Cáceres Ficticio', 'Elena Vargas Ficticia')]
a1 = j(adm.post(f'/api/areas/{OPE}/trabajadores', dict(trabajador_ids=tres)))
caso('asignar_trabajadores', a1 == dict(asignados=3, movidos=0, sin_cambio=0) and q(f'SELECT count(*) FROM trabajadores WHERE area_organizacional_id={OPE}') == '3')
caso('reintento_idempotente', j(adm.post(f'/api/areas/{OPE}/trabajadores', dict(trabajador_ids=tres))) == dict(asignados=0, movidos=0, sin_cambio=3)
     and auditoria('ASIGNAR_AREA_TRABAJADOR') == 3)
caso('reasignar_mueve_de_area', j(adm.post(f'/api/areas/{norte}/trabajadores', dict(trabajador_ids=[tres[2]]))) == dict(asignados=0, movidos=1, sin_cambio=0)
     and q(f"SELECT detalle FROM auditoria WHERE accion='ASIGNAR_AREA_TRABAJADOR' ORDER BY id DESC LIMIT 1") == 'OPE-NORTE; anterior=OPERACIONES')
caso('trabajador_inactivo_409', adm.post(f'/api/areas/{OPE}/trabajadores', dict(trabajador_ids=[int(inactivo)])).status_code == 409)
caso('area_tecnica_sin_trabajadores', adm.post(f'/api/areas/{tec}/trabajadores', dict(trabajador_ids=[int(trab['Raúl Chávez Ficticio'])])).status_code == 409)
caso('limite_200', adm.post(f'/api/areas/{OPE}/trabajadores', dict(trabajador_ids=list(range(1, 202)))).status_code == 422)
caso('mezcla_invalida_no_escribe_nada', adm.post(f'/api/areas/{OPE}/trabajadores', dict(trabajador_ids=[int(trab['Raúl Chávez Ficticio']), int(inactivo)])).status_code == 409
     and q(f"SELECT area_organizacional_id IS NULL FROM trabajadores WHERE id={trab['Raúl Chávez Ficticio']}") == 't')
caso('texto_libre_intacto', q("SELECT md5(string_agg(coalesce(area,'∅'), '|' ORDER BY id)) FROM trabajadores") == texto_antes)
caso('quitar_responsable_409', delete(adm, f"/api/areas/{OPE}/trabajadores/{trab['Luis Paredes Ficticio']}").status_code == 409)
caso('quitar_trabajador', delete(adm, f"/api/areas/{OPE}/trabajadores/{trab['Marco Cáceres Ficticio']}").status_code == 200
     and q(f"SELECT area_organizacional_id IS NULL FROM trabajadores WHERE id={trab['Marco Cáceres Ficticio']}") == 't' and auditoria('QUITAR_AREA_TRABAJADOR') == 1)
caso('quitar_ajeno_404', delete(adm, f"/api/areas/{OPE}/trabajadores/{trab['Raúl Chávez Ficticio']}").status_code == 404)

# ---------------------------------------------------------------- 5. Usuarios: cambio de área y área sin permisos
ef_antes = j(adm.get(f"/api/areas/usuarios/{uid['consulta.uat']}/permisos-efectivos")); caps_consulta = con.get('/api/areas').status_code
r = adm.put(f"/api/areas/usuarios/{uid['consulta.uat']}/area", dict(area_id=OPE))
ef_despues = j(adm.get(f"/api/areas/usuarios/{uid['consulta.uat']}/permisos-efectivos"))
caso('cambiar_area_usuario', r.status_code == 200 and q(f"SELECT area_organizacional_id FROM usuarios WHERE id={uid['consulta.uat']}") == str(OPE) and auditoria('CAMBIAR_AREA_USUARIO') == 1)
caso('el_area_no_otorga_permisos', ef_antes['permisos'] == ef_despues['permisos'] and ef_despues['permisos_por_area'] == 0 and con.get('/api/areas').status_code == caps_consulta == 403
     and con.get('/api/requerimientos').status_code == entrar('consulta.uat').get('/api/requerimientos').status_code)
caso('usuario_sigue_operando_tras_cambio', entrar('consulta.uat').get('/api/stock/almacenes').status_code in (200, 403) and con.get('/api/auth/me').status_code == 200)
caso('no_cambia_su_propia_area', adm.put(f"/api/areas/usuarios/{ADMIN_ID}/area", dict(area_id=OPE)).status_code == 403)
caso('proveedor_queda_en_su_area', adm.put(f"/api/areas/usuarios/{uid['proveedor.uat']}/area", dict(area_id=OPE)).status_code == 409)
caso('destino_tecnico_409', adm.put(f"/api/areas/usuarios/{uid['almacen.uat']}/area", dict(area_id=tec)).status_code == 409)
caso('reintento_cambio_area_sin_cambio', j(adm.put(f"/api/areas/usuarios/{uid['consulta.uat']}/area", dict(area_id=OPE))) == dict(id=int(uid['consulta.uat']), sin_cambio=True) and auditoria('CAMBIAR_AREA_USUARIO') == 1)
pe = j(adm.get(f"/api/areas/usuarios/{uid['almacen.uat']}/permisos-efectivos"))
caso('permisos_efectivos_vista', pe and pe['por_rol'] == int(q("SELECT count(*) FROM asignaciones_permiso a JOIN roles r ON r.id=a.rol_id WHERE r.codigo='ALMACEN' AND r.tenant_id=" + T + " AND a.activo"))
     and pe['permisos_por_area'] == 0 and pe['usuario']['rol'] == 'ALMACEN', por_rol=pe and pe['por_rol'])
caso('permisos_efectivos_de_lectura', adm.crudo('POST', f"/api/areas/usuarios/{uid['almacen.uat']}/permisos-efectivos", b'{}').status_code == 405)

# ---------------------------------------------------------------- 6. Desactivación segura
r = j(adm.get(f'/api/areas/{OPE}/comprobacion-desactivar')); bloq = {c['clave'] for c in r['comprobaciones'] if c['estado'] == 'BLOQUEA'}
caso('comprobacion_bloquea_usuarios_trabajadores_subareas', not r['puede'] and {'usuarios', 'trabajadores', 'subareas'} <= bloq, bloquea=sorted(bloq))
audit_d = auditoria('DESACTIVAR_AREA')
r = adm.post(f'/api/areas/{OPE}/estado', dict(activo=False, motivo='Prueba de bloqueo'))
caso('desactivar_bloqueado_409', r.status_code == 409 and q(f'SELECT activo FROM areas_organizacionales WHERE id={OPE}') == 't' and auditoria('DESACTIVAR_AREA') == audit_d, detalle=r.text[:200])
caso('desactivar_admin_con_usuarios_409', adm.post(f'/api/areas/{admin_area}/estado', dict(activo=False, motivo='No debe pasar')).status_code == 409)
caso('desactivar_tecnica_409', adm.post(f'/api/areas/{tec}/estado', dict(activo=False, motivo='No debe pasar')).status_code == 409)
carrera = int(q("SELECT id FROM areas_organizacionales WHERE codigo='CARRERA'"))
caso('motivo_obligatorio', adm.post(f'/api/areas/{carrera}/estado', dict(activo=False)).status_code == 422 and adm.post(f'/api/areas/{carrera}/estado', dict(activo=False, motivo='abc')).status_code == 422)
caso('desactivar_area_libre', adm.post(f'/api/areas/{carrera}/estado', dict(activo=False, motivo='Área de prueba sin uso')).status_code == 200 and auditoria('DESACTIVAR_AREA') == audit_d + 1
     and 'motivo=Área de prueba sin uso' in q("SELECT detalle FROM auditoria WHERE accion='DESACTIVAR_AREA' ORDER BY id DESC LIMIT 1"))
caso('area_inactiva_no_admite_personas', adm.post(f'/api/areas/{carrera}/trabajadores', dict(trabajador_ids=[int(trab['Raúl Chávez Ficticio'])])).status_code == 409
     and adm.put(f"/api/areas/usuarios/{uid['almacen.uat']}/area", dict(area_id=carrera)).status_code == 409)
caso('superior_inactiva_rechazada', adm.post('/api/areas', dict(codigo='HIJAINACT', nombre='Hija de inactiva', area_superior_id=carrera)).status_code == 409)
# Trabajadores activos bloquean (corrección A); los inactivos no, y conservan el área.
q_inact = trab['Lucía Retirada Ficticia']
psql(f'UPDATE trabajadores SET activo=true WHERE id={q_inact}'); adm.post(f'/api/areas/{ssoma}/trabajadores', dict(trabajador_ids=[int(q_inact)])); psql(f'UPDATE trabajadores SET activo=false WHERE id={q_inact}')  # fixture: inactivo con área
adm.post(f'/api/areas/{ssoma}/trabajadores', dict(trabajador_ids=[int(trab['Carmen Huamán Ficticia'])]))
r = j(adm.get(f'/api/areas/{ssoma}/comprobacion-desactivar'))
caso('trabajador_activo_bloquea', not r['puede'] and [c['clave'] for c in r['comprobaciones'] if c['estado'] == 'BLOQUEA'] == ['trabajadores'])
caso('reasignar_antes_de_desactivar', j(adm.post(f'/api/areas/{log}/trabajadores', dict(trabajador_ids=[int(trab['Carmen Huamán Ficticia'])])))['movidos'] == 1
     and j(adm.get(f'/api/areas/{ssoma}/comprobacion-desactivar'))['puede'])
caso('desactivar_con_inactivo_conserva_historia', adm.post(f'/api/areas/{ssoma}/estado', dict(activo=False, motivo='Se integra a Logística')).status_code == 200
     and q(f'SELECT area_organizacional_id FROM trabajadores WHERE id={q_inact}') == str(ssoma))
caso('reactivar', adm.post(f'/api/areas/{ssoma}/estado', dict(activo=True)).status_code == 200 and auditoria('REACTIVAR_AREA') == 1)
# Concurrencia: desactivar mientras otro asigna un trabajador. Nunca debe quedar un área inactiva con trabajadores activos.
viol = []
for i in range(6):
    x = j(adm.post('/api/areas', dict(codigo=f'RACE{i}', nombre=f'Carrera {i}')))['id']
    w = int(trab['Raúl Chávez Ficticio']); adm.post(f'/api/areas/{log}/trabajadores', dict(trabajador_ids=[w]))
    en_paralelo([lambda: adm.post(f'/api/areas/{x}/estado', dict(activo=False, motivo='Carrera de prueba')), lambda: adm.post(f'/api/areas/{x}/trabajadores', dict(trabajador_ids=[w]))])
    if q(f'SELECT count(*) FROM trabajadores t JOIN areas_organizacionales a ON a.id=t.area_organizacional_id WHERE a.id={x} AND NOT a.activo AND t.activo') != '0': viol.append(x)
caso('desactivar_y_asignar_concurrentes_consistentes', not viol, violaciones=viol)

# ---------------------------------------------------------------- 7. Configuración de requerimientos
cfg = dict(x.split('|') for x in q('SELECT codigo, id FROM areas_requerimiento').splitlines())
req_huella = q("SELECT md5(string_agg(to_jsonb(r)::text, '|' ORDER BY id)) FROM requerimientos r")
caso('vincular_configuracion', adm.post(f'/api/areas/{log}/configuracion/vincular', dict(configuracion_id=int(cfg['ALMACEN']))).status_code == 200
     and q(f"SELECT area_organizacional_id FROM areas_requerimiento WHERE codigo='ALMACEN'") == str(log))
caso('requerimientos_historicos_intactos', q("SELECT md5(string_agg(to_jsonb(r)::text, '|' ORDER BY id)) FROM requerimientos r") == req_huella)
caso('configuracion_de_otra_area_409', adm.post(f'/api/areas/{ssoma}/configuracion/vincular', dict(configuracion_id=int(cfg['ALMACEN']))).status_code == 409)
caso('segunda_configuracion_409', adm.post(f'/api/areas/{log}/configuracion', dict(codigo='LOG2')).status_code == 409
     and adm.post(f'/api/areas/{log}/configuracion/vincular', dict(configuracion_id=int(cfg['SEGURIDAD']))).status_code == 409)
nueva = adm.post(f'/api/areas/{norte}/configuracion', dict(codigo='OPE-NORTE'))
caso('crear_configuracion', nueva.status_code == 201 and q("SELECT habilitada::int||'|'||area_organizacional_id FROM areas_requerimiento WHERE codigo='OPE-NORTE'") == f'1|{norte}')
caso('codigo_configuracion_duplicado_409', adm.post(f'/api/areas/{ssoma}/configuracion', dict(codigo='SEGURIDAD')).status_code == 409)
caso('area_tecnica_sin_configuracion', adm.post(f'/api/areas/{tec}/configuracion', dict(codigo='TEC')).status_code == 409)
lst = j(adm.get('/api/areas')); fila_log = next(a for a in lst['areas'] if a['id'] == log)
caso('listado_refleja_configuracion', fila_log['configuracion']['codigo'] == 'ALMACEN' and fila_log['configuracion']['pendientes'] == 6 and lst['indicadores']['configuraciones_sin_area'] == 2)
r = j(adm.get(f'/api/areas/{log}/comprobacion-desactivar'))
caso('pendientes_bloquean_desactivar', 'pendientes' in {c['clave'] for c in r['comprobaciones'] if c['estado'] == 'BLOQUEA'})
# Separación: areas.gestionar sin almacenes.editar no configura requerimientos (fixture temporal en la instancia desechable).
perm = q("SELECT id FROM permisos WHERE codigo='areas.gestionar'")
asg = q(f"INSERT INTO asignaciones_permiso(permiso_id,usuario_id,scope_mode,activo) VALUES({perm},{uid['admin2.uat']},'RESTRICTED',true) RETURNING id").splitlines()[0]
q(f"INSERT INTO alcances_permiso(asignacion_permiso_id,permiso_id,tipo_recurso,recurso_clave) VALUES({asg},{perm},'tenant','{T}')")
adm2b = entrar('admin2.uat')
sep = (j(adm2b.get('/api/areas/capacidades')), adm2b.post(f'/api/areas/{ssoma}/configuracion', dict(codigo='SSOMA')).status_code,
       adm2b.crudo('PATCH', f"/api/almacenes/areas-requerimiento/{cfg['ALMACEN']}", json.dumps(dict(nombre='Almacén', habilitada=False)).encode()).status_code,
       adm2b.post('/api/areas', dict(codigo='DE-ADMIN2', nombre='Creada por admin2')).status_code)
caso('gestionar_areas_no_basta_para_configurar', sep == (dict(ver=True, gestionar=True, configurar_requerimientos=False), 403, 403, 201), detalle=sep)
q(f'DELETE FROM alcances_permiso WHERE asignacion_permiso_id={asg}'); q(f'DELETE FROM asignaciones_permiso WHERE id={asg}')
caso('fixture_temporal_retirado', j(entrar('admin2.uat').get('/api/areas/capacidades'))['gestionar'] is False)

# ---------------------------------------------------------------- 8. Catálogos y almacenes restringidos (investigación B)
prod_lista = q(f"SELECT min(producto_id) FROM catalogo_requerimiento_productos WHERE area_requerimiento_id={cfg['OPERACIONES']} AND activo")
prod_fuera = q(f"SELECT min(id) FROM productos WHERE activo AND id NOT IN (SELECT producto_id FROM catalogo_requerimiento_productos WHERE area_requerimiento_id={cfg['OPERACIONES']} AND activo)")
def pedir(h, area, almacen, producto): return h.post('/api/requerimientos', dict(area_codigo=area, almacen_codigo=almacen, fecha=HOY, detalles=[dict(producto_id=int(producto), cantidad='1')]))
caso('lista_restringida_permite_lo_listado', pedir(alm, 'OPERACIONES', 'ALM-GEN', prod_lista).status_code in (200, 201))
caso('lista_restringida_rechaza_lo_no_listado', pedir(alm, 'OPERACIONES', 'ALM-GEN', prod_fuera).status_code == 422)
caso('lista_vacia_no_autoriza_nada', pedir(alm, 'SEGURIDAD', 'ALM-EPP', prod_lista).status_code == 422)
caso('almacen_no_asociado_rechazado', pedir(alm, 'OPERACIONES', 'ALM-EPP', prod_lista).status_code == 422)
r_otra = pedir(alm, 'ALMACEN', 'ALM-GEN', prod_fuera)
caso('otra_area_con_catalogo_abierto_permitida_por_diseno', r_otra.status_code in (200, 201),
     nota='Comportamiento vigente: el catálogo restringe a la configuración del área, no a la persona; cualquier usuario con requerimientos.crear elige el área. No es una elusión de permisos: no existe hoy una restricción por usuario. «Solo usuarios de esta área» queda deshabilitada.')
caso('proveedor_no_pide', pedir(prov, 'ALMACEN', 'ALM-GEN', prod_lista).status_code == 403)
adm.post(f'/api/areas/{ssoma}/configuracion/vincular', dict(configuracion_id=int(cfg['OPERACIONES'])))
pend = [c for c in j(adm.get(f'/api/areas/{ssoma}/comprobacion-desactivar'))['comprobaciones'] if c['clave'] == 'pendientes'][0]['cantidad']
if pend:  # el requerimiento de la prueba anterior quedó pendiente en OPERACIONES: se cancela por SQL solo para poder ensayar el cierre
    q(f"UPDATE requerimientos SET estado_actual='CANCELADO' WHERE area_requerimiento_id={cfg['OPERACIONES']} AND estado_actual IN ('BORRADOR','ENVIADO')")
caso('desactivar_area_cierra_su_configuracion', adm.post(f'/api/areas/{ssoma}/estado', dict(activo=False, motivo='Cierre de prueba de configuración')).status_code == 200
     and q(f"SELECT habilitada FROM areas_requerimiento WHERE id={cfg['OPERACIONES']}") == 'f')
caso('area_inactiva_no_recibe_pedidos', pedir(alm, 'OPERACIONES', 'ALM-GEN', prod_lista).status_code == 422)
caso('no_se_rehabilita_con_area_inactiva', adm.crudo('PATCH', f"/api/almacenes/areas-requerimiento/{cfg['OPERACIONES']}", json.dumps(dict(nombre='Operaciones (configuración previa)', habilitada=True)).encode()).status_code == 409)
adm.post(f'/api/areas/{ssoma}/estado', dict(activo=True))
caso('reactivar_no_rehabilita_sola', q(f"SELECT habilitada FROM areas_requerimiento WHERE id={cfg['OPERACIONES']}") == 'f')

# ---------------------------------------------------------------- 9. Aislamiento entre organizaciones (fixture: segunda organización ficticia por SQL)
q("INSERT INTO tenants(codigo,nombre,activo) VALUES('UAT_OTRA_ORG','Otra organización ficticia',true)"); B = q("SELECT id FROM tenants WHERE codigo='UAT_OTRA_ORG'")
area_b = q(f"INSERT INTO areas_organizacionales(tenant_id,codigo,nombre) VALUES({B},'OPERACIONES','Operaciones B') RETURNING id").splitlines()[0]
trab_b = q(f"INSERT INTO trabajadores(tenant_id,nombre_completo,documento,area) VALUES({B},'Trabajador de otra organización','77777777','Operaciones') RETURNING id").splitlines()[0]
cfg_b = q(f"INSERT INTO areas_requerimiento(tenant_id,codigo,nombre,habilitada) VALUES({B},'SOLO_B','Solo B',true) RETURNING id").splitlines()[0]
caso('bd_rechaza_asociar_almacen_ajeno', psql_rechaza(f"INSERT INTO areas_requerimiento_almacenes(area_requerimiento_id,almacen_id,activo,catalogo_abierto) SELECT {cfg_b}, id, true, true FROM almacenes WHERE codigo='ALM-GEN'"))
caso('otra_org_no_aparece', all(a['codigo'] != 'OPERACIONES' or a['id'] == OPE for a in j(adm.get('/api/areas'))['areas']) and str(cfg_b) not in {str(c['id']) for c in j(adm.get('/api/areas/configuraciones-sin-area'))})
caso('otra_org_area_404', all(r.status_code == 404 for r in (adm.get(f'/api/areas/{area_b}'), patch(adm, f'/api/areas/{area_b}', dict(nombre='Hack')), adm.post(f'/api/areas/{area_b}/estado', dict(activo=False, motivo='Hack ajeno')),
                                                               adm.post(f'/api/areas/{area_b}/trabajadores', dict(trabajador_ids=[int(tres[0])])), adm.put(f"/api/areas/usuarios/{uid['almacen.uat']}/area", dict(area_id=int(area_b))))))
caso('otra_org_trabajador_404', adm.post(f'/api/areas/{log}/trabajadores', dict(trabajador_ids=[int(trab_b)])).status_code == 404 and trab_b not in {str(c['id']) for c in j(adm.get('/api/areas/trabajadores?alcance=todos'))['items']})
caso('otra_org_configuracion_404', adm.post(f'/api/areas/{ssoma}/configuracion/vincular', dict(configuracion_id=int(cfg_b))).status_code in (404, 409)
     and q(f'SELECT area_organizacional_id IS NULL FROM areas_requerimiento WHERE id={cfg_b}') == 't')
caso('otra_org_superior_404', adm.post('/api/areas', dict(codigo='HIJA-AJENA', nombre='Hija ajena', area_superior_id=int(area_b))).status_code == 404)
caso('pedir_con_configuracion_ajena_rechazado', pedir(alm, 'SOLO_B', 'ALM-GEN', prod_fuera).status_code == 422
     and 'SOLO_B' not in json.dumps(j(alm.get('/api/requerimientos/catalogos'))))
caso('otra_org_sin_cambios', q(f'SELECT count(*) FROM trabajadores WHERE tenant_id={B} AND area_organizacional_id IS NOT NULL') == '0' and q(f'SELECT activo FROM areas_organizacionales WHERE id={area_b}') == 't')
q(f'DELETE FROM areas_requerimiento WHERE id={cfg_b}'); q(f'DELETE FROM trabajadores WHERE id={trab_b}')
q(f'DELETE FROM areas_organizacionales WHERE id={area_b}'); q(f'DELETE FROM tenants WHERE id={B}')

# ---------------------------------------------------------------- 10. Auditoría y permisos efectivos de todos al final
acciones = q("SELECT string_agg(accion||':'||n, ',' ORDER BY accion) FROM (SELECT accion, count(*) n FROM auditoria WHERE accion IN ('CREAR_AREA','EDITAR_AREA','DESACTIVAR_AREA','REACTIVAR_AREA',"
             "'ASIGNAR_AREA_TRABAJADOR','QUITAR_AREA_TRABAJADOR','CAMBIAR_AREA_USUARIO','VINCULAR_CONFIGURACION_AREA') GROUP BY accion) x")
caso('auditoria_completa', all(f'{a}:' in acciones for a in ('CREAR_AREA', 'EDITAR_AREA', 'DESACTIVAR_AREA', 'REACTIVAR_AREA', 'ASIGNAR_AREA_TRABAJADOR', 'QUITAR_AREA_TRABAJADOR', 'CAMBIAR_AREA_USUARIO', 'VINCULAR_CONFIGURACION_AREA'))
     and q(f"SELECT count(*) FROM auditoria WHERE accion IN ('CREAR_AREA','EDITAR_AREA','DESACTIVAR_AREA','CAMBIAR_AREA_USUARIO') AND (usuario_id NOT IN ({ADMIN_ID},{uid['admin2.uat']}) OR tenant_id<>{T})") == '0'
     and q(f"SELECT count(*) FROM auditoria WHERE accion='CREAR_AREA' AND usuario_id={uid['admin2.uat']}") == '1', acciones=acciones)
caso('permisos_efectivos_de_todos_identicos', foto() == FOTO_INICIAL)
caso('red_solo_local', all(('127.0.0.1' in l or '::1' in l or 'localhost' in l) for l in (LOGS / 'red_api.jsonl').read_text(encoding='utf-8').splitlines() if '"socket.connect"' in l))
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'API_ACEPTACION_UAT010.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print('TOTAL', sum(v['ok'] for v in R.values()), '/', len(R), 'FALLOS', [k for k, v in R.items() if not v['ok']])
