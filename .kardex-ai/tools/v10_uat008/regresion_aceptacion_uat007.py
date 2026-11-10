"""UAT-007: aceptación por API de la aprobación interna configurable por empresa, sobre la instancia DESECHABLE DEV_UAT007 restaurada al estado
sembrado y migrado (respaldos/sembrada_uat007.dump: semilla demo + UAT-005 + históricos H1..H5 de historico_uat007.py).
Cubre: históricos tras la migración, configuración (lectura, permisos, validación, idempotencia, concurrencia, auditoría), modo A con separación
de funciones, modo B de ensayo con todos los demás controles, operaciones pendientes ante cambios de política, mensajes de etapa (UAT-006), stock
y FIFO una sola vez, y red. SQL solo para leer. Resultado sin secretos: resultados/API_ACEPTACION_UAT007.json."""
import hashlib, json, sys, threading, uuid
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import H, entrar

R = {}; SALIDA = RAIZ / 'resultados' / 'API_ACEPTACION_UAT007.json'; G = '/api/gre-simulada'; CFG = '/api/configuracion/entregas/politica-aprobacion'
HOY = psql("SELECT (now() AT TIME ZONE 'America/Lima')::date")
OBL, SIN = 'APROBACION_OBLIGATORIA', 'SIN_APROBACION_ADICIONAL'


def caso(nombre, ok, **detalle):
    R[nombre] = dict(ok=bool(ok), **detalle); print('PASS' if ok else 'FAIL', nombre, '' if ok else json.dumps(detalle, ensure_ascii=False, default=str)[:400], flush=True)


def q(sql): return psql(sql)
def clave(): return str(uuid.uuid4())
def stock(prod): return Decimal(q(f"SELECT coalesce(sum(s.cantidad),0) FROM stock_almacen s JOIN almacenes a ON a.id=s.almacen_id WHERE s.producto_id={prod} AND a.rol_operativo='PRINCIPAL'") or '0')


ASIGNACIONES = "SELECT md5(string_agg(to_jsonb(a)::text, '|' ORDER BY id)) FROM asignaciones_permiso a"; asignaciones0 = q(ASIGNACIONES)
assert q('SELECT version_num FROM alembic_version') == 'b9d0e1f2a3b4' and q('SELECT count(*) FROM politicas_aprobacion_entrega') == '0', 'RESTAURAR_LA_SEMBRADA_ANTES'
previo = json.loads((RAIZ / 'resultados' / 'historico_previo' / 'huellas.json').read_text(encoding='utf-8')); HI = previo['ids']
ha, hal, hj, hco, hct, hhs, hpr = (entrar(u) for u in ('admin.uat', 'almacen.uat', 'jefe.uat', 'consulta.uat', 'contabilidad.uat', 'hse.uat', 'proveedor.uat'))
UID = {u: int(q(f"SELECT id FROM usuarios WHERE username='{u}'")) for u in ('admin.uat', 'almacen.uat', 'jefe.uat')}
P = {c: int(q(f"SELECT id FROM productos WHERE codigo='{c}'")) for c in ('MAT-CEM', 'MAT-ARE', 'MAT-GUA')}
RIO = int(q("SELECT id FROM proyectos WHERE nombre='Obra Ficticia Río Claro'")); EMP = int(q("SELECT id FROM empresas_gestionadas WHERE tipo='PRINCIPAL'"))
RUC, RAZON = q(f'SELECT ruc FROM empresas_gestionadas WHERE id={EMP}'), q(f'SELECT razon_social FROM empresas_gestionadas WHERE id={EMP}')
AL = int(q("SELECT id FROM almacenes WHERE codigo='ALM-GEN'")); V = int(q("SELECT id FROM vehiculos WHERE placa='ZZZ998'")); C = int(q("SELECT id FROM conductores WHERE numero_documento='99000911'"))
PESO = {'MAT-CEM': Decimal('42.75'), 'MAT-ARE': Decimal('1600'), 'MAT-GUA': Decimal('0.15')}


def emitir(cod='MAT-CEM', n=1, h=None):
    t = dict(motivo='13', motivo_descripcion='Traslado a obra propia (UAT-007)', modalidad='02', destinatario=dict(tipo_documento='6', documento=RUC, nombre=RAZON),
             partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110'), llegada=dict(ubigeo='150132', direccion='Jr. Ficticio 200'),
             peso_bruto=f'{PESO[cod] * n:.3f}', unidad_peso='KGM', vehiculo=dict(placa='ZZZ998'),
             conductor=dict(tipo_documento='1', documento='99000911', nombre='Carlos Ficticio Ramos', licencia='Q99000911'))
    m = dict(partida_almacen_id=AL, llegada_proyecto_id=RIO, vehiculo_id=V, conductor_id=C, peso='PRODUCTOS')
    return (h or hal).post(G, dict(clave_idempotencia=clave(), empresa_id=EMP, proyecto_id=RIO, fecha_traslado=HOY, detalles=[dict(producto_id=P[cod], cantidad=n)], traslado=t, maestros=m))


def aceptar(g, escenario='ACEPTACION'): return hal.post(f"{G}/{g['id']}/respuestas", dict(escenario=escenario, clave_idempotencia=clave()))
def ver(gid, h=None): return (h or hal).get(f'{G}/{gid}').json()
def salir(g, cod='MAT-CEM', n=1, h=None, k=None):
    return (h or hal).post('/api/entregas', dict(fecha=HOY, proyecto_id=RIO, detalles=[dict(producto_id=P[cod], cantidad=n)], clave_idempotencia=k or clave(), gre_simulada_id=g['id']))


def politica(h, pol, version, motivo='Cambio de ensayo UAT-007 con datos ficticios', responsable=None, k=None, **extra):
    return h.crudo('PUT', CFG, json.dumps(dict(politica=pol, motivo=motivo, responsable_id=responsable or UID['admin.uat'], version_esperada=version, confirmo=True,
                                              clave_idempotencia=k or clave(), **extra)).encode())


def operacion(mov): return q(f"SELECT politica_aprobacion||'@'||politica_version FROM entrega_operaciones WHERE movimiento_id={mov}")


# ---------------------------------------------------------------- A. históricos de UAT-005 tras la migración
h = {k: ver(v) for k, v in HI.items()}
caso('hist_h1_salida_registrada', h['H1']['flujo']['etapa'] == 'SALIDA_REGISTRADA' and h['H1']['aprobada_por_id'] == UID['admin.uat'] and not h['H1']['politica_anterior_a_uat007'] and h['H1']['politica_aprobacion'] == 'APROBACION_OBLIGATORIA', flujo=h['H1']['flujo'])  # DEV_UAT008: H1 creada con UAT-007
caso('hist_h2_sigue_pendiente_de_aprobacion', h['H2']['flujo']['etapa'] == 'PENDIENTE_APROBACION' and h['H2']['requiere_aprobacion'] and h['H2']['aprobable'] and not h['H2']['salida_disponible'], flujo=h['H2']['flujo'])
caso('hist_h3_aprobada_lista', h['H3']['flujo']['etapa'] == 'LISTA_PARA_SALIDA' and 'aprobada internamente' in h['H3']['flujo']['texto'] and h['H3']['salida_disponible'], flujo=h['H3']['flujo'])
caso('hist_h4_pendiente_respuesta', h['H4']['flujo']['etapa'] == 'PENDIENTE_RESPUESTA', flujo=h['H4']['flujo'])
caso('hist_h5_rechazada', h['H5']['flujo']['etapa'] == 'RECHAZADA' and not h['H5']['salida_disponible'], flujo=h['H5']['flujo'])
filas = {k: q(f"SELECT md5(to_jsonb(g)::text) FROM gre_simuladas g WHERE id={v}") for k, v in HI.items()}
caso('hist_filas_identicas', filas == previo['filas'], cambios=[k for k in filas if filas[k] != previo['filas'][k]])
caso('hist_pdf_identico', hashlib.sha256(hal.get(f"{G}/{HI['H1']}/pdf").body).hexdigest() == previo['pdf_h1_sha256'])
caso('hist_operacion_sin_politica_inventada', q(f"SELECT coalesce(politica_aprobacion,'NULA')||'@'||coalesce(politica_version::text,'-') FROM entrega_operaciones WHERE movimiento_id={previo['movimiento_h1']}") == 'APROBACION_OBLIGATORIA@0')  # DEV_UAT008: evaluada con UAT-007

# ---------------------------------------------------------------- B. configuración: lectura, permisos y validación
r = ha.get(CFG); c = r.json() if r.status_code == 200 else {}
caso('config_admin_lee_predeterminada', r.status_code == 200 and c['politica'] == OBL and c['version'] == 0 and c['predeterminada'] and c['historial'] == [] and c['puede_editar'] and c['ensayo_autorizado'], c={k: c.get(k) for k in ('politica', 'version', 'predeterminada', 'puede_editar')})
caso('config_pendientes_informadas', c.get('pendientes_de_aprobacion') == 1, pendientes=c.get('pendientes_de_aprobacion'))
caso('config_responsables_solo_admin', [x['id'] for x in c.get('responsables', [])] == [UID['admin.uat']], responsables=c.get('responsables'))
lect = {u: x.get(CFG).status_code for u, x in (('almacen', hal), ('jefe', hj), ('consulta', hco), ('contabilidad', hct), ('hse', hhs), ('proveedor', hpr))}
caso('config_lectura_solo_admin', set(lect.values()) == {403}, lect=lect)
esc = {u: politica(x, SIN, 0).status_code for u, x in (('almacen', hal), ('jefe', hj), ('consulta', hco), ('contabilidad', hct), ('hse', hhs), ('proveedor', hpr))}
caso('config_cambio_sin_permiso_403', set(esc.values()) == {403} and q('SELECT count(*) FROM politicas_aprobacion_entrega') == '0', esc=esc)
caso('config_sin_sesion_401', H().crudo('PUT', CFG, b'{}').status_code == 401 and H().get(CFG).status_code == 401)
inval = dict(politica_inexistente=politica(ha, 'APROBACION_AUTOMATICA', 0).status_code, motivo_corto=politica(ha, SIN, 0, motivo='corto').status_code,
             sin_confirmar=ha.crudo('PUT', CFG, json.dumps(dict(politica=SIN, motivo='Motivo suficientemente largo', responsable_id=UID['admin.uat'], version_esperada=0, confirmo=False, clave_idempotencia=clave())).encode()).status_code,
             organizacion_en_peticion=politica(ha, SIN, 0, tenant_id=999).status_code, responsable_no_admin=politica(ha, SIN, 0, responsable=UID['almacen.uat']).status_code,
             misma_politica=politica(ha, OBL, 0).status_code, version_vieja=politica(ha, SIN, 5).status_code)
caso('config_invalida_rechazada', inval == dict(politica_inexistente=422, motivo_corto=422, sin_confirmar=422, organizacion_en_peticion=422, responsable_no_admin=422, misma_politica=409, version_vieja=409)
     and q('SELECT count(*) FROM politicas_aprobacion_entrega') == '0', inval=inval)

# ---------------------------------------------------------------- C. MODO A (predeterminado): separación de funciones
ga = emitir('MAT-CEM', 2).json(); aceptar(ga); va = ver(ga['id'])
caso('a_instantanea_obligatoria', va['politica_aprobacion'] == OBL and va['politica_version'] == 0 and not va['politica_anterior_a_uat007'])
caso('a_mensaje_pendiente_aprobacion', va['flujo']['etapa'] == 'PENDIENTE_APROBACION' and va['flujo']['texto'] == 'GRE aceptada en simulación. Pendiente de aprobación del responsable.'
     and va['flujo']['documento'] == 'ACEPTACION_SIMULADA', flujo=va['flujo'])
st0 = stock(P['MAT-CEM'])
r = salir(ga, n=2); caso('a_salida_sin_aprobacion_409', r.status_code == 409 and 'pendiente de aprobación del responsable' in r.text and stock(P['MAT-CEM']) == st0, s=r.status_code, t=r.text[:160])
caso('a_almacenero_no_aprueba', hal.post(f"{G}/{ga['id']}/aprobar").status_code == 403)
gs = emitir('MAT-CEM', 1, ha).json(); hal.post(f"{G}/{gs['id']}/respuestas", dict(escenario='ACEPTACION', clave_idempotencia=clave()))
caso('a_sin_autoaprobacion', ha.post(f"{G}/{gs['id']}/aprobar").status_code == 403 and ver(gs['id'])['aprobada_por_id'] is None)
caso('a_responsable_aprueba', ha.post(f"{G}/{ga['id']}/aprobar").status_code == 200)
va = ver(ga['id'])
caso('a_mensaje_aprobada_lista', va['flujo']['etapa'] == 'LISTA_PARA_SALIDA' and 'aprobada internamente' in va['flujo']['texto'] and va['salida_disponible'], flujo=va['flujo'])
r = salir(ga, n=2, h=ha); caso('a_aprobador_no_ejecuta', r.status_code == 403 and stock(P['MAT-CEM']) == st0, s=r.status_code)
ka = clave(); r = salir(ga, n=2, k=ka)
caso('a_otro_usuario_confirma', r.status_code == 201 and stock(P['MAT-CEM']) == st0 - 2, s=r.status_code, t=r.text[:200])
mov_a = r.json().get('movimiento_id') if r.status_code == 201 else None
r2 = salir(ga, n=2, k=ka); caso('a_reintento_misma_clave_sin_doble_salida', r2.status_code in (200, 201) and r2.json().get('repetida') and stock(P['MAT-CEM']) == st0 - 2, s=r2.status_code)
caso('a_otra_clave_no_reutiliza_gre', salir(ga, n=2).status_code == 409 and stock(P['MAT-CEM']) == st0 - 2)
caso('a_operacion_guarda_politica', operacion(mov_a) == f'{OBL}@0', op=operacion(mov_a))
caso('a_mensaje_salida_registrada', ver(ga['id'])['flujo']['etapa'] == 'SALIDA_REGISTRADA')
caso('a_fifo_registrado', int(q(f"SELECT count(*) FROM consumos_fifo cf JOIN movimiento_detalles d ON d.id=cf.movimiento_detalle_id WHERE d.movimiento_id={mov_a}") or 0) >= 1)
gpa = emitir('MAT-CEM', 1).json(); aceptar(gpa)  # aceptada en modo A, sin aprobar: debe seguir pendiente tras cualquier cambio

# ---------------------------------------------------------------- D. cambio de política: auditoría, idempotencia, concurrencia
kb = clave(); r = politica(ha, SIN, 0, motivo='Ensayo del modo sin aprobación adicional', k=kb); c = r.json() if r.status_code == 200 else {}
caso('cambio_a_sin_aprobacion', r.status_code == 200 and c['politica'] == SIN and c['version'] == 1 and c['registrada']['politica_anterior'] == OBL and c['registrada']['ambito'] == 'ENSAYO_SINTETICO'
     and c['registrada']['establecida_por_id'] == UID['admin.uat'] and c['registrada']['motivo'] == 'Ensayo del modo sin aprobación adicional', s=r.status_code, t=r.text[:200])
r = politica(ha, SIN, 0, motivo='Ensayo del modo sin aprobación adicional', k=kb)
caso('cambio_reintento_misma_clave', r.status_code == 200 and r.json()['version'] == 1 and q('SELECT count(*) FROM politicas_aprobacion_entrega') == '1')
caso('cambio_misma_clave_otros_datos_409', politica(ha, SIN, 0, motivo='Otro motivo distinto para la misma clave', k=kb).status_code == 409)
aud = q("SELECT detalle FROM auditoria WHERE accion='CAMBIAR_POLITICA_APROBACION_ENTREGA' ORDER BY id DESC LIMIT 1") or ''
caso('cambio_auditado', all(x in aud for x in ('version=1', f'anterior={OBL}', f'nueva={SIN}', 'motivo=Ensayo del modo sin aprobación adicional', 'no modifica aprobaciones históricas')), aud=aud)
resultados = []
hilos = [threading.Thread(target=lambda m=m: resultados.append(politica(ha, OBL, 1, motivo=f'Vuelta concurrente {m} a la obligatoria').status_code)) for m in range(3)]
[x.start() for x in hilos]; [x.join() for x in hilos]
caso('cambio_concurrente_un_ganador', sorted(resultados) == [200, 409, 409] and q('SELECT max(version) FROM politicas_aprobacion_entrega') == '2', resultados=resultados)
r = politica(ha, SIN, 2, motivo='Segundo ensayo del modo sin aprobación'); caso('cambio_version_3', r.status_code == 200 and r.json()['version'] == 3)
hist = ha.get(CFG).json()['historial']
caso('historial_completo_ordenado', [(x['version'], x['politica_anterior'], x['politica']) for x in hist] == [(3, OBL, SIN), (2, SIN, OBL), (1, OBL, SIN)], hist=[x['version'] for x in hist])

# ---------------------------------------------------------------- E. operaciones pendientes: un cambio no aprueba nada
for nombre, gid in (('historica_h2', HI['H2']), ('modo_a_posterior', gpa['id'])):
    v = ver(gid); st = stock(P['MAT-CEM']); r = salir(dict(id=gid), n=1)
    caso(f'pendiente_{nombre}_sigue_exigiendo_aprobacion', v['requiere_aprobacion'] and v['flujo']['etapa'] == 'PENDIENTE_APROBACION' and v['aprobada_por_id'] is None
         and r.status_code == 409 and stock(P['MAT-CEM']) == st, flujo=v['flujo'], s=r.status_code)
caso('pendiente_aviso_de_regla_estricta', ver(gpa['id'])['politica_aprobacion'] == OBL and ver(gpa['id'])['politica_vigente'] == SIN)

# ---------------------------------------------------------------- F. MODO B (ensayo): sin aprobación adicional, con todos los demás controles
cap = hal.get(f'{G}/capacidad').json(); caso('b_capacidad_informa_politica', cap.get('politica_aprobacion') == SIN and cap['despacho_real'] is False and cap['sunat'] is False, cap=cap)
gb = emitir('MAT-CEM', 1).json(); vb = ver(gb['id'])
caso('b_instantanea', vb['politica_aprobacion'] == SIN and vb['politica_version'] == 3 and not vb['requiere_aprobacion'])
caso('b_mensaje_pendiente_respuesta', vb['flujo']['etapa'] == 'PENDIENTE_RESPUESTA' and vb['flujo']['aprobacion'] == 'NO_REQUERIDA', flujo=vb['flujo'])
st = stock(P['MAT-CEM']); caso('b_sin_respuesta_no_sale', salir(gb).status_code == 409 and stock(P['MAT-CEM']) == st)
aceptar(gb); vb = ver(gb['id'])
caso('b_mensaje_documento_validado', vb['flujo']['etapa'] == 'LISTA_PARA_SALIDA' and vb['flujo']['texto'] == 'Documento validado. Puede confirmar la salida de ensayo si dispone del permiso correspondiente.'
     and vb['salida_disponible'] and not vb['aprobable'], flujo=vb['flujo'])
caso('b_aprobacion_no_requerida_409', ha.post(f"{G}/{gb['id']}/aprobar").status_code == 409)
caso('b_consulta_sin_permiso_403', salir(gb, h=hco).status_code == 403 and stock(P['MAT-CEM']) == st)
caso('b_proveedor_sin_permiso_403', salir(gb, h=hpr).status_code == 403 and stock(P['MAT-CEM']) == st)
caso('b_documento_no_corresponde_409', salir(gb, n=3).status_code == 409 and stock(P['MAT-CEM']) == st)
lotes0 = q(f"SELECT string_agg(id||':'||cantidad_disponible::numeric(12,2), ',' ORDER BY id) FROM lotes WHERE producto_id={P['MAT-CEM']}")
kb2 = clave(); r = salir(gb, k=kb2)
caso('b_quien_prepara_confirma', r.status_code == 201 and stock(P['MAT-CEM']) == st - 1, s=r.status_code, t=r.text[:200])
mov_b = r.json().get('movimiento_id') if r.status_code == 201 else None
caso('b_fifo_por_via_unica', q(f"SELECT string_agg(id||':'||cantidad_disponible::numeric(12,2), ',' ORDER BY id) FROM lotes WHERE producto_id={P['MAT-CEM']}") != lotes0
     and int(q(f"SELECT count(*) FROM consumos_fifo cf JOIN movimiento_detalles d ON d.id=cf.movimiento_detalle_id WHERE d.movimiento_id={mov_b}") or 0) >= 1)
caso('b_reintento_sin_doble_salida', salir(gb, k=kb2).json().get('repetida') and stock(P['MAT-CEM']) == st - 1)
caso('b_operacion_guarda_politica', operacion(mov_b) == f'{SIN}@3', op=operacion(mov_b))
aud = q(f"SELECT detalle FROM auditoria WHERE accion='CONFIRMAR_SALIDA_FISICA' AND entidad_id={mov_b}") or ''
caso('b_auditoria_salida', f'politica_aprobacion={SIN}@v3' in aud and 'no es despacho real' in aud, aud=aud)
caso('b_mensaje_salida_registrada', ver(gb['id'])['flujo']['etapa'] == 'SALIDA_REGISTRADA')
grz = emitir('MAT-CEM', 1).json(); aceptar(grz, 'RECHAZO'); st = stock(P['MAT-CEM'])
caso('b_rechazo_bloquea', salir(grz).status_code == 409 and stock(P['MAT-CEM']) == st and ver(grz['id'])['flujo']['etapa'] == 'RECHAZADA')
disp = stock(P['MAT-CEM']); r = emitir('MAT-CEM', int(disp) + 5)
caso('b_stock_insuficiente_bloquea', r.status_code in (409, 422) and stock(P['MAT-CEM']) == disp, s=r.status_code, disp=str(disp))
gbp = emitir('MAT-CEM', 1).json(); aceptar(gbp)  # emitida en modo B, aceptada, sin salida

# ---------------------------------------------------------------- G. vuelta a la obligatoria: rige la más estricta
r = politica(ha, OBL, 3, motivo='Fin del ensayo sin aprobación adicional'); caso('cambio_vuelta_obligatoria', r.status_code == 200 and r.json()['version'] == 4)
v = ver(gbp['id']); st = stock(P['MAT-CEM']); r = salir(gbp)
caso('estricta_gre_modo_b_exige_aprobacion', v['politica_aprobacion'] == SIN and v['requiere_aprobacion'] and v['flujo']['etapa'] == 'PENDIENTE_APROBACION' and r.status_code == 409 and stock(P['MAT-CEM']) == st, flujo=v['flujo'])
caso('estricta_salidas_registradas_intactas', operacion(mov_b) == f'{SIN}@3' and operacion(mov_a) == f'{OBL}@0')
caso('estricta_aprobaciones_historicas_intactas', ver(HI['H1'])['aprobada_por_id'] == UID['admin.uat'] and ver(HI['H3'])['aprobada_por_id'] == UID['admin.uat'] and ver(HI['H2'])['aprobada_por_id'] is None)

# ---------------------------------------------------------------- H. integridad global
caso('sin_permisos_nuevos', q('SELECT count(DISTINCT codigo) FROM permisos') == '139' and q(ASIGNACIONES) == asignaciones0)
caso('stock_cuadra_con_movimientos', q("SELECT count(*) FROM gre_simuladas g JOIN movimientos m ON m.id=g.movimiento_id WHERE m.estado='CONFIRMADO'") == '3')
eventos = [json.loads(l) for l in (LOGS / 'red_api.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
externos = [e for e in eventos if not any(x in e['destino'] for x in ('127.0.0.1', "'localhost'", '::1'))]
caso('red_api_sin_destinos_externos', not externos and not any('sunat' in e['destino'].lower() for e in eventos), eventos=len(eventos), externos=externos[:5])

(RAIZ / 'resultados').mkdir(exist_ok=True); SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
