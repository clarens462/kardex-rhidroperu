"""UAT-010B: aceptación por API real sobre la instancia desechable DEV_UAT010B (destructiva: después se restaura respaldos/migrada_uat010b.dump).
Cubre el comportamiento histórico por defecto, la autorización de la política y de las excepciones (sin escalada, el área no otorga nada),
la aplicación en el servidor, operaciones pendientes, reintentos, aislamiento entre organizaciones, auditoría y concurrencia:
- pruebas de bloqueo DETERMINISTAS: una transacción de prueba retiene la fila que tomaría una desactivación, un cambio de política, una
  revocación o un cambio de área; se comprueba que la creación ESPERA y que decide con el resultado confirmado;
- pruebas de carrera reales (hilos sincronizados) entre creación y desactivación, y una mezcla de operaciones sin errores 500 (interbloqueos).
SQL solo para leer, salvo los fixtures marcados (segunda organización ficticia y las transacciones de bloqueo). Resultado:
resultados/API_ACEPTACION_UAT010B.json."""
import datetime, json, sys, threading, time
from pathlib import Path
import psycopg
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import H, entrar

assert not FASE_BASE; R = {}
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
FOTO = Path(__file__).with_name('migracion_historica_uat010b.py').read_text(encoding='utf-8').split("FOTO = '''", 1)[1].split("'''", 1)[0]
PERMISO = 'requerimientos.crear_otras_areas'


def caso(n, ok, **d):
    R[n] = dict(ok=bool(ok), **d); print('PASS' if ok else 'FAIL', n, '' if ok else json.dumps(d, ensure_ascii=False, default=str)[:500], flush=True)


def j(r):
    try: return r.json()
    except Exception: return None


def q(sql): return psql(sql)
def auditoria(accion): return int(q(f"SELECT count(*) FROM auditoria WHERE accion='{accion}'"))
def patch(h, ruta, datos): return h.crudo('PATCH', ruta, json.dumps(datos).encode())
def reqs(config): return int(q(f"SELECT count(*) FROM requerimientos r JOIN areas_requerimiento c ON c.id=r.area_requerimiento_id WHERE c.codigo='{config}'"))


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


def crear_req(h, config, producto, almacen='ALM-GEN'):
    return h.post('/api/requerimientos', dict(area_codigo=config, almacen_codigo=almacen, fecha=HOY, observacion='UAT-010B',
                                              detalles=[dict(producto_id=int(producto), cantidad='1')]))


def alcance(h, area, solo, motivo='Prueba UAT-010B'): return h.put(f'/api/areas/{area}/configuracion/alcance', dict(solo_usuarios_area=solo, motivo=motivo))
def otorgar(h, area, usuario, empresa=False, motivo='Prueba UAT-010B', **extra): return h.post(f'/api/areas/{area}/excepciones', dict(usuario_id=int(usuario), toda_la_empresa=empresa, motivo=motivo, **extra))
def revocar(h, area, usuario, empresa=False, motivo='Prueba UAT-010B'): return h.post(f'/api/areas/{area}/excepciones/revocar', dict(usuario_id=int(usuario), toda_la_empresa=empresa, motivo=motivo))
def catalogo(h): return {a['codigo']: a for a in (j(h.get('/api/requerimientos/catalogos')) or {}).get('areas', [])}


def con_bloqueo(sql_bloqueo, accion_api, sql_cambio, espera=1.5):
    """Transacción de prueba que retiene una fila (como la desactivación, la política o la revocación en curso). Devuelve si la petición
    a la API quedó esperando mientras la fila estaba retenida y la respuesta que dio al liberarla tras confirmar sql_cambio."""
    url = f"postgresql://postgres:{leer('postgres_superuser')}@127.0.0.1:{PG}/{DB}"; salida = {}
    with psycopg.connect(url, autocommit=False) as cx:
        cx.execute(sql_bloqueo)
        t = threading.Thread(target=lambda: salida.setdefault('r', accion_api())); t.start(); time.sleep(espera)
        espero = t.is_alive()
        for s in sql_cambio: cx.execute(s)
        cx.commit()
    t.join(60)
    return espero, salida.get('r')


codigo_certificado(); iniciar_pg(); verificar_identidad(); iniciar_api()
assert q('SELECT version_num FROM alembic_version') == 'd1e2f3a4b5c6'
FOTO_INICIAL = foto()
adm, adm2, alm, jefe, con, cont, hse, prov = (entrar(u) for u in ('admin.uat', 'admin2.uat', 'almacen.uat', 'jefe.uat', 'consulta.uat', 'contabilidad.uat', 'hse.uat', 'proveedor.uat'))
U = dict(x.split('|') for x in q('SELECT username, id FROM usuarios').splitlines())
A = dict(x.split('|') for x in q('SELECT codigo, id FROM areas_organizacionales').splitlines())
T = q("SELECT id FROM tenants WHERE codigo='UAT_PROPIETARIO_V10'")
PROD = q(f'SELECT min(id) FROM productos WHERE activo AND tenant_id={T}')
LISTA_NORTE = q("SELECT min(producto_id) FROM catalogo_requerimiento_productos x JOIN areas_requerimiento c ON c.id=x.area_requerimiento_id WHERE c.codigo='OPE-NORTE' AND x.activo")
FUERA_NORTE = q(f"SELECT min(id) FROM productos WHERE activo AND tenant_id={T} AND id NOT IN (SELECT producto_id FROM catalogo_requerimiento_productos x JOIN areas_requerimiento c ON c.id=x.area_requerimiento_id WHERE c.codigo='OPE-NORTE' AND x.activo)")
LOG, NORTE, SSOMA, ADMI = A['LOGISTICA'], A['OPE-NORTE'], A['SSOMA'], A['ADMINISTRACION']
ALM_GEN = q("SELECT id FROM almacenes WHERE codigo='ALM-GEN'")

# ------------------------------------------------------------ 1. Comportamiento histórico por defecto
cats = {u: catalogo(h) for u, h in (('admin', adm), ('almacen', alm), ('hse', hse), ('consulta', con), ('contabilidad', cont))}
caso('historico_catalogos_iguales_para_todos', all(set(c) == set(cats['admin']) and all(a['puede_pedir'] and not a['solo_usuarios_area'] for a in c.values()) for c in cats.values()),
     areas=sorted(cats['admin']))
n0 = reqs('ALMACEN'); r = crear_req(cont, 'ALMACEN', PROD)
caso('historico_otra_area_puede_pedir', r.status_code == 201 and reqs('ALMACEN') == n0 + 1, estado=r.status_code, cuerpo=r.text[:200])
d = j(adm.get(f'/api/areas/{LOG}'))
caso('historico_detalle_todos_con_permiso', d['configuracion']['quien_puede_pedir'] == 'TODOS_CON_PERMISO' and d['configuracion']['excepciones'] == []
     and d['configuracion']['solo_usuarios_area'] is False)

# ------------------------------------------------------------ 2. Quién puede cambiar la política
caso('politica_sin_sesion_401', H().put(f'/api/areas/{LOG}/configuracion/alcance', dict(solo_usuarios_area=True, motivo='xxxxx')).status_code == 401)
caso('politica_admin_sin_almacenes_editar_403', alcance(adm2, LOG, True).status_code == 403)
caso('politica_roles_no_admin_403', [alcance(h, LOG, True).status_code for h in (alm, jefe, con, cont, hse)] == [403] * 5)
caso('politica_proveedor_403', alcance(prov, LOG, True).status_code == 403)
caso('politica_motivo_obligatorio_422', alcance(adm, LOG, True, motivo='').status_code == 422 and alcance(adm, LOG, True, motivo='    a    ').status_code == 422)
caso('politica_organizacion_en_peticion_422', adm.put(f'/api/areas/{LOG}/configuracion/alcance', dict(solo_usuarios_area=True, motivo='Prueba UAT-010B', tenant_id=999)).status_code == 422)
caso('politica_area_sin_configuracion_409', alcance(adm, SSOMA, True).status_code == 409)
caso('politica_area_tecnica_409', alcance(adm, A['PROVEEDORES_EXTERNOS'], True).status_code == 409)
caso('politica_area_inactiva_no_se_enciende_409', alcance(adm, A['PROYECTOS-2025'], True).status_code == 409)
caso('politica_area_inexistente_404', alcance(adm, 999999, True).status_code == 404)
caso('nada_cambio_tras_rechazos', q('SELECT count(*) FROM areas_requerimiento WHERE solo_usuarios_area') == '0' and auditoria('POLITICA_ALCANCE_REQUERIMIENTOS') == 0)
r = alcance(adm, LOG, True, motivo='Solo Logística pide a su nombre'); r2 = alcance(adm, LOG, True, motivo='Reintento idéntico')
caso('politica_encender_y_reintento_idempotente', r.status_code == 200 and j(r2).get('sin_cambio') is True and auditoria('POLITICA_ALCANCE_REQUERIMIENTOS') == 1
     and 'Solo Logística pide a su nombre' in q("SELECT detalle FROM auditoria WHERE accion='POLITICA_ALCANCE_REQUERIMIENTOS'")
     and q("SELECT usuario_id FROM auditoria WHERE accion='POLITICA_ALCANCE_REQUERIMIENTOS'") == U['admin.uat'], r=r.text[:200])

# ------------------------------------------------------------ 3. Aplicación en el servidor
n0 = reqs('ALMACEN'); r = crear_req(cont, 'ALMACEN', PROD)
caso('restringida_otra_area_403', r.status_code == 403 and 'solo admite requerimientos de sus propios usuarios' in r.text and reqs('ALMACEN') == n0, estado=r.status_code)
caso('restringida_reintento_sigue_403', [crear_req(cont, 'ALMACEN', PROD).status_code for _ in range(3)] == [403] * 3 and reqs('ALMACEN') == n0)
r = crear_req(alm, 'ALMACEN', PROD)
caso('restringida_miembro_201', r.status_code == 201, estado=r.status_code, cuerpo=r.text[:200])
caso('admin_no_exento_por_rol_403', crear_req(adm, 'ALMACEN', PROD).status_code == 403)
c_otro, c_alm = catalogo(cont), catalogo(alm)
caso('catalogo_informa_a_cada_sesion', c_otro['ALMACEN']['puede_pedir'] is False and c_otro['ALMACEN']['solo_usuarios_area'] is True and c_alm['ALMACEN']['puede_pedir'] is True
     and all(a['puede_pedir'] for k, a in c_otro.items() if k != 'ALMACEN'))
caso('otras_areas_siguen_abiertas', crear_req(cont, 'OPE-NORTE', LISTA_NORTE).status_code == 201)
d = j(adm.get(f'/api/areas/{LOG}'))
caso('detalle_solo_usuarios_area', d['configuracion']['quien_puede_pedir'] == 'SOLO_USUARIOS_AREA' and d['configuracion']['solo_usuarios_area'] is True)
caso('lectura_sin_gestion_ve_la_politica', j(adm2.get(f'/api/areas/{LOG}'))['configuracion']['quien_puede_pedir'] == 'SOLO_USUARIOS_AREA')

# Nota: hse.uat no sirve como solicitante en ALM-GEN: su visibilidad histórica (solo almacenes HSE) devuelve 404 al releer lo creado.
# Operaciones pendientes: lo registrado antes sigue su trámite; la política solo gobierna las altas.
borrador = q("SELECT id FROM requerimientos WHERE codigo='REQ-2026-000006'")
r = adm.post(f'/api/requerimientos/{borrador}/enviar', dict(comentario='Envío tras restringir el área'))
caso('pendiente_anterior_sigue_su_tramite', r.status_code == 200 and q(f'SELECT estado_actual FROM requerimientos WHERE id={borrador}') == 'ENVIADO', estado=r.status_code, cuerpo=r.text[:200])
caso('pendientes_siguen_bloqueando_desactivar', adm.post(f'/api/areas/{LOG}/estado', dict(activo=False, motivo='Intento con pendientes')).status_code == 409)
caso('historicos_intactos', q("SELECT count(*) FROM requerimientos WHERE codigo LIKE 'REQ-2026-00000%' AND solicitante_usuario_id=" + U['admin.uat']) == '6')

# Pertenecer a un área no da permisos: mover a contabilidad.uat (Administración) a Logística le deja pedir allí y no cambia ninguno de sus permisos.
foto_otro = FOTO_INICIAL['contabilidad.uat']
caso('mover_usuario_a_area', adm.put(f"/api/areas/usuarios/{U['contabilidad.uat']}/area", dict(area_id=int(LOG))).status_code == 200)
caso('miembro_nuevo_puede_pedir', crear_req(cont, 'ALMACEN', PROD).status_code == 201)
caso('pertenecer_no_otorga_permisos', foto()['contabilidad.uat'] == foto_otro)
caso('devolver_usuario_a_su_area', adm.put(f"/api/areas/usuarios/{U['contabilidad.uat']}/area", dict(area_id=int(ADMI))).status_code == 200 and crear_req(cont, 'ALMACEN', PROD).status_code == 403)

# ------------------------------------------------------------ 4. Excepciones
caso('excepcion_admin_sin_almacenes_editar_403', otorgar(adm2, LOG, U['contabilidad.uat']).status_code == 403)
caso('excepcion_roles_no_admin_403', [otorgar(h, LOG, U['contabilidad.uat']).status_code for h in (alm, jefe, hse, prov)] == [403] * 4)
caso('excepcion_propia_403', otorgar(adm, LOG, U['admin.uat']).status_code == 403)
caso('excepcion_a_proveedor_409', otorgar(adm, LOG, U['proveedor.uat']).status_code == 409)
caso('excepcion_usuario_inexistente_404', otorgar(adm, LOG, 999999).status_code == 404)
caso('excepcion_area_tecnica_409', otorgar(adm, A['PROVEEDORES_EXTERNOS'], U['contabilidad.uat']).status_code == 409)
caso('excepcion_area_inactiva_409', otorgar(adm, A['PROYECTOS-2025'], U['contabilidad.uat']).status_code == 409)
caso('excepcion_motivo_y_campos_estrictos_422', otorgar(adm, LOG, U['contabilidad.uat'], motivo='x').status_code == 422 and otorgar(adm, LOG, U['contabilidad.uat'], tenant_id=1).status_code == 422)
caso('candidatos_exigen_gestion', adm2.get(f'/api/areas/{LOG}/excepciones/candidatos').status_code == 403)
cand = {c['username'] for c in j(adm.get(f'/api/areas/{LOG}/excepciones/candidatos'))}
caso('candidatos_sin_propia_proveedor_ni_miembros', 'admin.uat' not in cand and 'proveedor.uat' not in cand and 'almacen.uat' not in cand and 'contabilidad.uat' in cand, candidatos=sorted(cand))
caso('nada_concedido_tras_rechazos', q(f"SELECT count(*) FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='{PERMISO}'") == '0')
r = otorgar(adm, LOG, U['contabilidad.uat'], motivo='Compras de SSOMA para Logística'); r2 = otorgar(adm, LOG, U['contabilidad.uat'])
g = q(f"""SELECT a.id||':'||a.scope_mode||':'||a.activo||':'||coalesce(a.rol_id::text,'-')||':'||a.otorgado_por_usuario_id||':'||
          (SELECT string_agg(s.tipo_recurso||'='||s.recurso_clave, ',') FROM alcances_permiso s WHERE s.asignacion_permiso_id=a.id)
          FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='{PERMISO}' AND a.usuario_id={U['contabilidad.uat']}""")
caso('excepcion_otorgada_personal_restringida_y_reintento', r.status_code == 200 and j(r2).get('sin_cambio') is True
     and g.split(':', 1)[1] == f"RESTRICTED:true:-:{U['admin.uat']}:area={LOG}" and auditoria('OTORGAR_EXCEPCION_REQUERIMIENTOS') == 1, concesion=g, r=r.text[:200])
caso('excepcion_visible_en_detalle', [x['username'] for x in j(adm.get(f'/api/areas/{LOG}'))['configuracion']['excepciones']] == ['contabilidad.uat'])
caso('con_excepcion_puede_pedir', crear_req(cont, 'ALMACEN', PROD).status_code == 201 and catalogo(cont)['ALMACEN']['puede_pedir'] is True)
alcance(adm, NORTE, True, motivo='Solo Ope Norte pide a su nombre')
caso('excepcion_de_area_no_se_extiende', crear_req(cont, 'OPE-NORTE', LISTA_NORTE).status_code == 403)
r = otorgar(adm, NORTE, U['jefe.uat'], empresa=True, motivo='Comprador de todas las áreas')
caso('excepcion_empresa', r.status_code == 200 and crear_req(jefe, 'OPE-NORTE', LISTA_NORTE).status_code == 201 and crear_req(jefe, 'ALMACEN', PROD).status_code == 201
     and 'jefe.uat' in [x['username'] for x in j(adm.get(f'/api/areas/{LOG}'))['configuracion']['excepciones']])
caso('excepcion_no_salta_la_lista_de_productos', bool(FUERA_NORTE) and crear_req(jefe, 'OPE-NORTE', FUERA_NORTE).status_code == 422)
caso('excepcion_no_cambia_otros_permisos', foto()['contabilidad.uat'] == foto_otro)
r = revocar(adm, LOG, U['contabilidad.uat'], motivo='Fin del encargo'); r2 = revocar(adm, LOG, U['contabilidad.uat'])
caso('revocar_y_reintento', r.status_code == 200 and j(r).get('concesion_activa') is False and j(r2).get('sin_cambio') is True and crear_req(cont, 'ALMACEN', PROD).status_code == 403
     and auditoria('REVOCAR_EXCEPCION_REQUERIMIENTOS') == 1)
asig = q(f"SELECT id FROM asignaciones_permiso a WHERE a.usuario_id={U['contabilidad.uat']} AND permiso_id=(SELECT id FROM permisos WHERE codigo='{PERMISO}')")
r = otorgar(adm, LOG, U['contabilidad.uat'], motivo='Nuevo encargo')
caso('reotorgar_reutiliza_la_concesion', r.status_code == 200 and q(f"SELECT string_agg(id::text||':'||activo, ',') FROM asignaciones_permiso WHERE usuario_id={U['contabilidad.uat']} AND permiso_id=(SELECT id FROM permisos WHERE codigo='{PERMISO}')") == f'{asig}:true')
revocar(adm, LOG, U['contabilidad.uat'], motivo='Fin del nuevo encargo')

# Apagar devuelve el comportamiento histórico; las excepciones quedan sin efecto hasta volver a restringir.
r = alcance(adm, NORTE, False, motivo='Ope Norte vuelve a estar abierta')
caso('apagar_vuelve_al_historico', r.status_code == 200 and crear_req(cont, 'OPE-NORTE', LISTA_NORTE).status_code == 201 and auditoria('POLITICA_ALCANCE_REQUERIMIENTOS') == 3)

# ------------------------------------------------------------ 5. Aislamiento entre organizaciones (fixture SQL de una organización ficticia)
q("INSERT INTO tenants(codigo,nombre,activo) VALUES('UAT_OTRA_ORG_010B','Otra organización ficticia',true)")
OTRA = q("SELECT id FROM tenants WHERE codigo='UAT_OTRA_ORG_010B'")
q(f"INSERT INTO areas_organizacionales(tenant_id,codigo,nombre) VALUES({OTRA},'AJENA','Área ajena')"); AJENA = q("SELECT id FROM areas_organizacionales WHERE codigo='AJENA'")
q(f"INSERT INTO areas_requerimiento(tenant_id,codigo,nombre,habilitada,area_organizacional_id) VALUES({OTRA},'AJENA','Ajena',true,{AJENA})")
caso('aislamiento_politica_otra_org_404', alcance(adm, AJENA, True).status_code == 404 and q("SELECT solo_usuarios_area FROM areas_requerimiento WHERE codigo='AJENA'") == 'f')
caso('aislamiento_excepcion_otra_org_404', otorgar(adm, AJENA, U['contabilidad.uat']).status_code == 404 and revocar(adm, AJENA, U['contabilidad.uat']).status_code == 404)
caso('aislamiento_detalle_y_candidatos_404', adm.get(f'/api/areas/{AJENA}').status_code == 404 and adm.get(f'/api/areas/{AJENA}/excepciones/candidatos').status_code == 404)
caso('aislamiento_catalogo', 'AJENA' not in catalogo(adm) and crear_req(adm, 'AJENA', PROD).status_code == 422)

# ------------------------------------------------------------ 6. Bloqueos deterministas (la carrera de UAT-010 y las nuevas)
def area_de_carrera(n):
    r = adm.post('/api/areas', dict(codigo=f'CARRERA-{n}', nombre=f'Carrera {n}')); area = j(r)['id']
    cfg = j(adm.post(f'/api/areas/{area}/configuracion', dict(codigo=f'CARRERA-{n}')))['id']
    adm.put(f'/api/almacenes/areas-requerimiento/{cfg}/almacenes/{ALM_GEN}', dict(activo=True, catalogo_abierto=True))
    return area, cfg

area, cfg = area_de_carrera('B1')
espero, r = con_bloqueo(f'SELECT 1 FROM areas_requerimiento WHERE id={cfg} FOR UPDATE', lambda: crear_req(alm, 'CARRERA-B1', PROD),
                        [f'UPDATE areas_requerimiento SET habilitada=false WHERE id={cfg}'])
caso('carrera_desactivacion_crear_espera_y_ve_cierre', espero and r is not None and r.status_code == 422 and reqs('CARRERA-B1') == 0, espero=espero, estado=getattr(r, 'status_code', None))
q(f'UPDATE areas_requerimiento SET habilitada=true WHERE id={cfg}')  # fixture: se reabre para la prueba inversa
espero, r = con_bloqueo(f'SELECT 1 FROM areas_requerimiento WHERE id={cfg} FOR SHARE', lambda: adm.post(f'/api/areas/{area}/estado', dict(activo=False, motivo='Cierre en carrera')), [])
caso('carrera_desactivar_espera_a_la_creacion_en_curso', espero and r is not None and r.status_code == 200, espero=espero, estado=getattr(r, 'status_code', None))
area, cfg = area_de_carrera('B2')
espero, r = con_bloqueo(f'SELECT 1 FROM areas_requerimiento WHERE id={cfg} FOR UPDATE', lambda: crear_req(cont, 'CARRERA-B2', PROD),
                        [f'UPDATE areas_requerimiento SET solo_usuarios_area=true WHERE id={cfg}'])
caso('carrera_politica_crear_espera_y_aplica', espero and r is not None and r.status_code == 403 and reqs('CARRERA-B2') == 0, espero=espero, estado=getattr(r, 'status_code', None))
otorgar(adm, area, U['contabilidad.uat'], motivo='Excepción para la carrera'); g = q(f"SELECT id FROM asignaciones_permiso WHERE usuario_id={U['contabilidad.uat']} AND permiso_id=(SELECT id FROM permisos WHERE codigo='{PERMISO}')")
espero, r = con_bloqueo(f"SELECT 1 FROM usuarios WHERE id={U['contabilidad.uat']} FOR UPDATE", lambda: crear_req(cont, 'CARRERA-B2', PROD),
                        [f'DELETE FROM alcances_permiso WHERE asignacion_permiso_id={g}', f'UPDATE asignaciones_permiso SET activo=false WHERE id={g}'])
caso('carrera_revocacion_crear_espera_y_aplica', espero and r is not None and r.status_code == 403 and reqs('CARRERA-B2') == 0, espero=espero, estado=getattr(r, 'status_code', None))
espero, r = con_bloqueo(f"SELECT 1 FROM usuarios WHERE id={U['almacen.uat']} FOR UPDATE", lambda: crear_req(alm, 'ALMACEN', PROD),
                        [f"UPDATE usuarios SET area_organizacional_id={SSOMA} WHERE id={U['almacen.uat']}"])
caso('carrera_cambio_de_area_crear_espera_y_aplica', espero and r is not None and r.status_code == 403, espero=espero, estado=getattr(r, 'status_code', None))
q(f"UPDATE usuarios SET area_organizacional_id={LOG} WHERE id={U['almacen.uat']}")  # fixture: se devuelve

# ------------------------------------------------------------ 7. Carreras reales (hilos sincronizados)
viol, rondas = [], []
for n in range(1, 9):
    area, cfg = area_de_carrera(f'R{n}')
    out = en_paralelo([lambda: crear_req(alm, f'CARRERA-R{n}', PROD) for _ in range(5)] + [lambda: adm.post(f'/api/areas/{area}/estado', dict(activo=False, motivo='Cierre en carrera'))])
    creados, cierre, filas = sum(o.status_code == 201 for o in out[:5]), out[5].status_code, reqs(f'CARRERA-R{n}')
    rondas.append(dict(creados=creados, cierre=cierre, filas=filas))
    if any(o.status_code >= 500 for o in out) or filas != creados or (cierre == 200 and filas) or (cierre == 409 and not filas) or cierre not in (200, 409):
        viol.append(rondas[-1])
caso('carrera_crear_desactivar_sin_pendientes_huerfanos', not viol, violaciones=viol, rondas=rondas)
caso('carrera_ejercio_ambos_desenlaces_o_serializo', all(r['cierre'] in (200, 409) for r in rondas), rondas=rondas)
out = en_paralelo([lambda: otorgar(adm, LOG, U['jefe.uat'], motivo='Alta simultánea') for _ in range(5)])
caso('otorgar_concurrente_una_sola_concesion', all(o.status_code == 200 for o in out)
     and q(f"SELECT count(*) FROM alcances_permiso s JOIN asignaciones_permiso a ON a.id=s.asignacion_permiso_id WHERE a.usuario_id={U['jefe.uat']} AND s.tipo_recurso='area' AND s.recurso_clave='{LOG}'") == '1'
     and q(f"SELECT count(*) FROM asignaciones_permiso WHERE usuario_id={U['jefe.uat']} AND permiso_id=(SELECT id FROM permisos WHERE codigo='{PERMISO}')") == '1',
     estados=[o.status_code for o in out])
a0 = auditoria('POLITICA_ALCANCE_REQUERIMIENTOS'); out = en_paralelo([lambda: alcance(adm, NORTE, True, motivo='Encendido simultáneo') for _ in range(4)])
caso('politica_concurrente_un_solo_cambio', all(o.status_code == 200 for o in out) and sum(not j(o).get('sin_cambio') for o in out) == 1 and auditoria('POLITICA_ALCANCE_REQUERIMIENTOS') == a0 + 1,
     estados=[o.status_code for o in out])
mezcla = []
for _ in range(6):
    out = en_paralelo([lambda: crear_req(cont, 'OPE-NORTE', LISTA_NORTE), lambda: crear_req(alm, 'ALMACEN', PROD), lambda: crear_req(jefe, 'ALMACEN', PROD),
                       lambda: adm.put(f"/api/areas/usuarios/{U['contabilidad.uat']}/area", dict(area_id=int(NORTE))), lambda: adm.put(f"/api/areas/usuarios/{U['contabilidad.uat']}/area", dict(area_id=int(ADMI))),
                       lambda: otorgar(adm, NORTE, U['hse.uat'], motivo='Mezcla'), lambda: revocar(adm, NORTE, U['hse.uat'], motivo='Mezcla'),
                       lambda: alcance(adm, NORTE, False, motivo='Mezcla'), lambda: alcance(adm, NORTE, True, motivo='Mezcla'),
                       lambda: adm.post(f'/api/areas/{NORTE}/estado', dict(activo=False, motivo='Mezcla'))])
    mezcla.append([o.status_code for o in out])
caso('mezcla_concurrente_sin_errores_500', all(s < 500 for fila in mezcla for s in fila), estados=mezcla)
adm.put(f"/api/areas/usuarios/{U['contabilidad.uat']}/area", dict(area_id=int(ADMI)))

# ------------------------------------------------------------ 8. Auditoría, limpieza de excepciones y permisos finales
caso('auditoria_con_motivo', all('motivo' in json.loads(x) for x in q("SELECT detalle FROM auditoria WHERE accion IN ('POLITICA_ALCANCE_REQUERIMIENTOS','OTORGAR_EXCEPCION_REQUERIMIENTOS','REVOCAR_EXCEPCION_REQUERIMIENTOS')").splitlines()))
for usuario, area_x, empresa in ((U['jefe.uat'], LOG, False), (U['jefe.uat'], NORTE, True), (U['hse.uat'], NORTE, False)):
    revocar(adm, area_x, usuario, empresa, motivo='Cierre de la prueba')
caso('sin_excepciones_activas_al_final', q(f"SELECT count(*) FROM asignaciones_permiso a JOIN permisos p ON p.id=a.permiso_id WHERE p.codigo='{PERMISO}' AND a.activo") == '0')
for area_x in (LOG, NORTE): alcance(adm, area_x, False, motivo='Cierre de la prueba')
caso('permisos_efectivos_identicos_al_final', foto() == FOTO_INICIAL)
q(f"DELETE FROM areas_requerimiento WHERE tenant_id={OTRA}"); q(f"DELETE FROM areas_organizacionales WHERE tenant_id={OTRA}"); q(f"DELETE FROM tenants WHERE id={OTRA}")
red = [json.loads(l) for l in (LOGS / 'red_api.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()] if (LOGS / 'red_api.jsonl').exists() else []
externos = [x for x in red if not any(h in x['destino'] for h in ('127.0.0.1', "'::1'", 'localhost'))]
caso('red_solo_local', not externos, externos=externos[:5])
(RAIZ / 'resultados').mkdir(exist_ok=True)
(RAIZ / 'resultados' / 'API_ACEPTACION_UAT010B.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R) - len(fallos), '/', len(R), 'FALLOS', fallos)
