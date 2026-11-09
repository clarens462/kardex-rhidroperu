"""UAT-004: aceptación por API de la GRE simulada sobre la instancia DESECHABLE DEV_UAT004 (datos ficticios sembrados con sembrar_uat.py demo).
Verifica estados, idempotencia, concurrencia, permisos, FIFO, stock, anulación, auditoría e inmutabilidad en BD. SQL solo para leer, salvo los
intentos de alteración en BD, que van dentro de una transacción revertida y deben fallar. Resultado sin secretos: resultados/API_ACEPTACION.json."""
import datetime, json, sys, threading, urllib.error, urllib.request, uuid
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *


class Resp:
    def __init__(self, s, b): self.status_code, self.body = s, b
    @property
    def text(self): return self.body.decode('utf-8', 'replace')
    def json(self): return json.loads(self.body)


class H:
    """Cliente HTTP mínimo (como sembrar_uat.py, que no se importa porque su cuerpo siembra datos)."""
    def __init__(self, token=None): self.token = token
    def crudo(self, m, ruta, datos=None, tipo='application/json'):
        q = urllib.request.Request(f'http://127.0.0.1:{API}{ruta}', data=datos, method=m, headers={'Content-Type': tipo, **({'Authorization': 'Bearer ' + self.token} if self.token else {})})
        try:
            with urllib.request.urlopen(q, timeout=90) as x: return Resp(x.status, x.read())
        except urllib.error.HTTPError as e: return Resp(e.code, e.read())
    def get(self, r): return self.crudo('GET', r)
    def post(self, r, c=None): return self.crudo('POST', r, json.dumps(c if c is not None else {}).encode())


def entrar(u):
    r = H().post('/api/auth/login', dict(username=u, password=leer(u))); assert r.status_code == 200, (u, r.status_code); return H(r.json()['access_token'])

R = {}; SALIDA = RAIZ / 'resultados' / 'API_ACEPTACION.json'
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
G = '/api/gre-simulada'


def caso(nombre, ok, **detalle):
    R[nombre] = dict(ok=bool(ok), **detalle); print('PASS' if ok else 'FAIL', nombre, '' if ok else json.dumps(detalle, ensure_ascii=False)[:400], flush=True)


def q(sql):
    return psql(sql)


def stock(prod):
    return Decimal(q(f"SELECT coalesce(sum(s.cantidad),0) FROM stock_almacen s JOIN almacenes a ON a.id=s.almacen_id WHERE s.producto_id={prod} AND a.rol_operativo='PRINCIPAL'") or '0')


def lotes(prod):
    return q(f"SELECT string_agg(l.id||':'||l.cantidad_disponible::numeric(12,2)||'@'||l.costo_unitario::numeric(12,2), ',' ORDER BY l.id) FROM lotes l JOIN almacenes a ON a.id=l.almacen_id WHERE l.producto_id={prod} AND a.rol_operativo='PRINCIPAL'")


def clave(): return str(uuid.uuid4())


ha, hal, hj, hco, hcon = entrar('admin.uat'), entrar('almacen.uat'), entrar('jefe.uat'), entrar('consulta.uat'), entrar('contabilidad.uat')
P = {c: int(q(f"SELECT id FROM productos WHERE codigo='{c}'")) for c in ('MAT-CEM', 'MAT-GUA', 'MAT-FIE', 'MAT-CLA')}
obra = int(q("SELECT id FROM proyectos WHERE nombre='Obra Ficticia Río Claro'"))
EMP = int(q("SELECT id FROM empresas_gestionadas WHERE tipo='PRINCIPAL'")); RUC = q(f'SELECT ruc FROM empresas_gestionadas WHERE id={EMP}'); RAZON = q(f'SELECT razon_social FROM empresas_gestionadas WHERE id={EMP}')
TRASLADO = dict(motivo='13', motivo_descripcion='Traslado de materiales a obra propia (ensayo)', modalidad='02', destinatario=dict(tipo_documento='6', documento=RUC, nombre=RAZON),
                partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110'), llegada=dict(ubigeo='150132', direccion='Jr. Ficticio 200'), peso_bruto='1250.000', unidad_peso='KGM',
                vehiculo=dict(placa='ZZZ999'), conductor=dict(tipo_documento='1', documento='99000901', nombre='Conductor Ficticio UAT', licencia='Q99000901'))


def gre(prod, cant, **cambios):
    t = dict(TRASLADO, **cambios.pop('traslado', {}))
    return dict(dict(clave_idempotencia=clave(), empresa_id=EMP, proyecto_id=obra, fecha_traslado=HOY, observacion='Ensayo UAT-004', detalles=[dict(producto_id=P[prod], cantidad=cant)], traslado=t), **cambios)


def entrega(g, prod, cant, k=None, h=None, **extra):
    return (h or hal).post('/api/entregas', dict(fecha=HOY, proyecto_id=obra, detalles=[dict(producto_id=P[prod], cantidad=cant)], clave_idempotencia=k or clave(), gre_simulada_id=g, **extra))


# 1. Capacidad y permisos de lectura
c_al, c_ad, c_co = hal.get(f'{G}/capacidad').json(), ha.get(f'{G}/capacidad').json(), hco.get(f'{G}/capacidad').json()
caso('capacidad_almacen', c_al == dict(habilitado=True, puede_emitir=True, puede_aprobar=False, despacho_real=False, sunat=False), r=c_al)
caso('capacidad_admin_aprueba', c_ad['habilitado'] and c_ad['puede_aprobar'], r=c_ad)
caso('capacidad_consulta_cerrada', c_co['habilitado'] is False and not c_co['puede_emitir'], r=c_co)
caso('consulta_sin_contexto', hco.get(f'{G}/contexto').status_code == 403)
caso('consulta_no_emite', hco.post(G, gre('MAT-GUA', 1)).status_code == 403)
ctx = hal.get(f'{G}/contexto').json()
caso('contexto_catalogo_oficial', ctx['catalogo']['version'] == 'GRE_EXT_CATALOGO_V1' and ctx['almacen']['partida']['ubigeo'] == '150101' and ctx['numeracion'] == 'ENSAYO-SIM-NNNNNN',
     motivos_bloqueados=[m['codigo'] for m in ctx['catalogo']['motivos'] if not m['registro']])
caso('catalogo_bloquea_08_09_19', {m['codigo'] for m in ctx['catalogo']['motivos'] if not m['registro']} >= {'08', '09', '19'})

# 2. Validación del traslado (nada se registra)
antes = int(q('SELECT count(*) FROM gre_simuladas'))
for mot in ('08', '09', '19', '99'):
    r = hal.post(G, gre('MAT-GUA', 1, traslado=dict(motivo=mot))); caso(f'motivo_{mot}_rechazado', r.status_code == 422, estado=r.status_code, detalle=r.text[:160])
sin_salida = [m['codigo'] for m in ctx['catalogo']['motivos'] if m['registro'] and not m['salida']]
if sin_salida:
    r = hal.post(G, gre('MAT-GUA', 1, traslado=dict(motivo=sin_salida[0]))); caso('motivo_sin_salida_rechazado', r.status_code == 422, motivo=sin_salida[0], estado=r.status_code, detalle=r.text[:160])
for nombre, cambio in (('ubigeo_inexistente', dict(traslado=dict(llegada=dict(ubigeo='999999', direccion='Jr. Ficticio 200')))),
                       ('ruc_destinatario_invalido', dict(traslado=dict(destinatario=dict(tipo_documento='6', documento='20000000000', nombre='X')))),
                       ('fecha_pasada', dict(fecha_traslado='2020-01-01')), ('sin_conductor', dict(traslado=dict(conductor=None))),
                       ('campo_extra', dict(numero_oficial='T001-1')), ('excede_stock', dict(detalles=[dict(producto_id=P['MAT-GUA'], cantidad=999999)]))):
    r = hal.post(G, gre('MAT-GUA', 1, **cambio)); caso(f'valida_{nombre}', r.status_code in (400, 409, 422), estado=r.status_code, detalle=r.text[:160])
caso('validaciones_sin_registros', int(q('SELECT count(*) FROM gre_simuladas')) == antes)

# 3. Emisión, numeración, idempotencia
s0, l0 = stock(P['MAT-CEM']), lotes(P['MAT-CEM'])
cuerpo = gre('MAT-CEM', 120)
r1 = hal.post(G, cuerpo); g1 = r1.json()
caso('emitir_201', r1.status_code == 201 and g1['estado'] == 'SIMULADA_PREPARADA' and g1['numero'].startswith('ENSAYO-SIM-') and g1['simulada'] and g1['validez_tributaria'] is False and g1['emitida_por_sunat'] is False, r=r1.status_code, numero=g1.get('numero'))
caso('emitir_no_mueve_stock', stock(P['MAT-CEM']) == s0 and lotes(P['MAT-CEM']) == l0)
r = hal.post(G, cuerpo); caso('emitir_misma_clave_200', r.status_code == 200 and r.json()['id'] == g1['id'])
r = hal.post(G, dict(cuerpo, observacion='otra')); caso('emitir_misma_clave_otros_datos_409', r.status_code == 409)
caso('emision_unica', int(q(f"SELECT count(*) FROM gre_simuladas WHERE clave_idempotencia='{cuerpo['clave_idempotencia']}'")) == 1)

# 4. PDF (UAT-001/UAT-002): inline, íntegro, determinista; descarga explícita con nombre
p1 = hal.crudo('GET', f"{G}/{g1['id']}/pdf"); p2 = hal.crudo('GET', f"{G}/{g1['id']}/pdf?descargar=true")
caso('pdf_valido', p1.status_code == 200 and p1.body.startswith(b'%PDF-') and b'%%EOF' in p1.body[-2048:] and len(p1.body) > 2000, tam=len(p1.body))
caso('pdf_determinista_descarga_igual', p1.body == p2.body)
caso('pdf_consulta_403', hco.crudo('GET', f"{G}/{g1['id']}/pdf").status_code == 403)
caso('pdf_inexistente_404', hal.crudo('GET', f'{G}/999999/pdf').status_code == 404)

# 5. Salida antes de la respuesta, con error técnico, reintento seguro
r = entrega(g1['id'], 'MAT-CEM', 120); caso('salida_sin_respuesta_409', r.status_code == 409 and stock(P['MAT-CEM']) == s0, detalle=r.text[:160])
ke = clave(); r = hal.post(f"{G}/{g1['id']}/respuestas", dict(escenario='ERROR_TECNICO', clave_idempotencia=ke))
caso('error_tecnico_simulado', r.status_code == 201 and r.json()['estado'] == 'SIMULADA_ERROR_TECNICO' and r.json()['reintentable'])
r = hal.post(f"{G}/{g1['id']}/respuestas", dict(escenario='ERROR_TECNICO', clave_idempotencia=ke)); caso('error_reintento_misma_clave_200', r.status_code == 200)
r = hal.post(f"{G}/{g1['id']}/respuestas", dict(escenario='ACEPTACION', clave_idempotencia=ke)); caso('misma_clave_otro_escenario_409', r.status_code == 409)
r = entrega(g1['id'], 'MAT-CEM', 120); caso('salida_con_error_409', r.status_code == 409 and stock(P['MAT-CEM']) == s0)
ka = clave(); r = hal.post(f"{G}/{g1['id']}/respuestas", dict(escenario='ACEPTACION', clave_idempotencia=ka))
caso('aceptacion_simulada', r.status_code == 201 and r.json()['estado'] == 'SIMULADA_ACEPTADA' and r.json()['respuestas'][-1]['origen'] == 'SIMULADOR_LOCAL')
r = hal.post(f"{G}/{g1['id']}/respuestas", dict(escenario='ACEPTACION', clave_idempotencia=ka)); caso('aceptacion_reintento_200', r.status_code == 200)
r = hal.post(f"{G}/{g1['id']}/respuestas", dict(escenario='RECHAZO', clave_idempotencia=clave())); caso('final_no_cambia_409', r.status_code == 409)
caso('respuestas_sin_duplicar', q(f"SELECT count(*) FROM gre_simulada_respuestas WHERE gre_simulada_id={g1['id']}") == '2')

# 6. Aprobación de ensayo
r = entrega(g1['id'], 'MAT-CEM', 120); caso('salida_sin_aprobacion_409', r.status_code == 409 and stock(P['MAT-CEM']) == s0)
caso('aprueba_almacen_403', hal.post(f"{G}/{g1['id']}/aprobar").status_code == 403)
caso('aprueba_jefe_almacen_403', hj.post(f"{G}/{g1['id']}/aprobar").status_code == 403)
caso('aprueba_consulta_403', hco.post(f"{G}/{g1['id']}/aprobar").status_code == 403)
r = ha.post(f"{G}/{g1['id']}/aprobar"); caso('aprueba_admin', r.status_code == 200 and r.json()['aprobada_por_id'] is not None and r.json()['salida_disponible'])
caso('aprueba_dos_veces_409', ha.post(f"{G}/{g1['id']}/aprobar").status_code == 409)

# 7. Salida: segregación, correspondencia, concurrencia, FIFO
r = entrega(g1['id'], 'MAT-CEM', 120, h=ha); caso('aprobador_no_ejecuta_403', r.status_code == 403 and stock(P['MAT-CEM']) == s0)
r = entrega(g1['id'], 'MAT-CEM', 119); caso('materiales_distintos_409', r.status_code == 409 and stock(P['MAT-CEM']) == s0)
r = hco.post('/api/entregas', dict(fecha=HOY, proyecto_id=obra, detalles=[dict(producto_id=P['MAT-CEM'], cantidad=120)], clave_idempotencia=clave(), gre_simulada_id=g1['id']))
caso('consulta_no_ejecuta_403', r.status_code == 403)
r = entrega(g1['id'], 'MAT-CEM', 120, excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='doble documento de prueba'))
caso('dos_documentos_422', r.status_code == 422)
movs0 = int(q('SELECT count(*) FROM movimientos')); ka1, ka2 = clave(), clave(); res = []
def disparar(k): res.append((k, entrega(g1['id'], 'MAT-CEM', 120, k=k)))
hilos = [threading.Thread(target=disparar, args=(k,)) for k in (ka1, ka2, ka1, ka2, ka1)]
[t.start() for t in hilos]; [t.join() for t in hilos]
estados = sorted(r.status_code for _, r in res); creadas = [r for _, r in res if r.status_code == 201]
caso('concurrencia_una_sola_salida', len(creadas) == 1 and int(q('SELECT count(*) FROM movimientos')) == movs0 + 1 and stock(P['MAT-CEM']) == s0 - 120, estados=estados)
mov = creadas[0].json()['movimiento_id'] if creadas else None; ganadora = next((k for k, r in res if r.status_code == 201), None)
caso('concurrencia_perdedora_sin_stock', all(r.status_code in (200, 201, 409) for _, r in res), estados=estados)
r = entrega(g1['id'], 'MAT-CEM', 120, k=ganadora); caso('reintento_misma_clave_repetida', r.status_code == 200 and r.json().get('repetida') and r.json()['movimiento_id'] == mov)
r = entrega(g1['id'], 'MAT-CEM', 120); caso('gre_no_reutilizable_409', r.status_code == 409 and stock(P['MAT-CEM']) == s0 - 120)
fifo = q(f"SELECT string_agg(c.lote_id||':'||c.cantidad_consumida::numeric(12,2)||'@'||c.costo_unitario_real::numeric(12,2), ',' ORDER BY c.lote_id) FROM consumos_fifo c JOIN movimiento_detalles d ON d.id=c.movimiento_detalle_id WHERE d.movimiento_id={mov}")
caso('fifo_dos_lotes_en_orden', fifo is not None and fifo.count(',') == 1 and fifo.split(',')[0].split(':')[1].startswith('100.00') and fifo.split(',')[1].split(':')[1].startswith('20.00'), fifo=fifo, lotes_antes=l0, lotes_despues=lotes(P['MAT-CEM']))
op = q(f"SELECT modo_documental||'|'||gre_simulada_id||'|'||movimiento_id FROM entrega_operaciones WHERE gre_simulada_id={g1['id']}")
caso('operacion_rotulada_ensayo', op == f"GRE_SIMULADA_ENSAYO|{g1['id']}|{mov}", op=op)
v = hal.get(f"{G}/{g1['id']}").json(); caso('consulta_posterior', v['movimiento_id'] == mov and v['salida'] == 'SALIDA_CONFIRMADA' and v['salida_disponible'] is False)

# 8. Rechazo simulado: no sale stock
sg = stock(P['MAT-GUA']); g2 = hal.post(G, gre('MAT-GUA', 5)).json()
r = hal.post(f"{G}/{g2['id']}/respuestas", dict(escenario='RECHAZO', clave_idempotencia=clave())); caso('rechazo_simulado', r.status_code == 201 and r.json()['estado'] == 'SIMULADA_RECHAZADA')
caso('rechazo_no_aprobable_409', ha.post(f"{G}/{g2['id']}/aprobar").status_code == 409)
r = entrega(g2['id'], 'MAT-GUA', 5); caso('rechazo_no_sale_stock_409', r.status_code == 409 and stock(P['MAT-GUA']) == sg)
caso('rechazo_no_reintentable', hal.post(f"{G}/{g2['id']}/respuestas", dict(escenario='ACEPTACION', clave_idempotencia=clave())).status_code == 409)

# 9. Anulación oficial: stock y lotes restaurados, GRE usada
r = ha.post(f'/api/entregas/{mov}/anular', dict(motivo='Anulación de ensayo UAT-004'))
caso('anulacion_restaura_stock_y_lotes', r.status_code == 200 and stock(P['MAT-CEM']) == s0 and lotes(P['MAT-CEM']) == l0, estado=r.status_code, lotes=lotes(P['MAT-CEM']))
v = hal.get(f"{G}/{g1['id']}").json(); caso('gre_queda_revertida', v['salida'] == 'SALIDA_REVERTIDA')
r = entrega(g1['id'], 'MAT-CEM', 120); caso('gre_anulada_no_reutilizable_409', r.status_code == 409 and stock(P['MAT-CEM']) == s0)

# 10. Auditoría
aud = q("SELECT string_agg(accion||'#'||coalesce(detalle,''), '\n' ORDER BY id) FROM auditoria WHERE entidad IN ('GRE_SIMULADA','MOVIMIENTO','ENTORNO') AND fecha_hora > now() - interval '1 hour'") or ''
caso('auditoria_emision', 'EMITIR_GRE_SIMULADA#' in aud and 'origen=SIMULADOR_LOCAL; motivo=13' in aud and 'no enviada a SUNAT' in aud)
caso('auditoria_respuestas_locales', aud.count('SIMULAR_RESPUESTA_GRE#') == 3 and 'generada localmente, sin contacto con SUNAT; no es CDR' in aud)
caso('auditoria_aprobacion', 'APROBAR_ENSAYO_GRE_SIMULADA#' in aud)
caso('auditoria_salida_ensayo', f'movimiento={mov}; modo=GRE_SIMULADA_ENSAYO; gre_simulada={g1["id"]}' in aud)
caso('nunca_aceptada_por_sunat', 'ACEPTADA POR SUNAT' not in aud.upper().replace('_', ' ') and q("SELECT count(*) FROM gre_simuladas WHERE estado NOT LIKE 'SIMULADA_%'") == '0')
caso('sin_guias_oficiales_ni_externas_nuevas', q("SELECT count(*) FROM guias_remision") == '0' and q("SELECT count(*) FROM entrega_operaciones WHERE gre_simulada_id IS NOT NULL AND (guia_id IS NOT NULL OR gre_externa_id IS NOT NULL)") == '0')

# 11. La base impide convertir o alterar la simulación (cada intento en su propia transacción revertida)
def falla_sql(nombre, sql, codigo):
    try:
        psql(f'BEGIN; {sql}; ROLLBACK;'); caso(nombre, False, motivo='la BD lo aceptó')
    except SystemExit as e:
        caso(nombre, codigo in str(e), error=str(e)[:160])
g3 = hal.post(G, gre('MAT-FIE', 1)).json()  # queda preparada: ahí decide el CHECK de estado, no el trigger de respuesta final
falla_sql('bd_estado_oficial', f"UPDATE gre_simuladas SET estado='ACEPTADA' WHERE id={g3['id']}", 'ck_gre_simuladas_estado')
falla_sql('bd_estado_oficial_tras_final', f"UPDATE gre_simuladas SET estado='ACEPTADA' WHERE id={g1['id']}", 'GRE_SIMULADA_RESPUESTA_FINAL')
falla_sql('bd_respuesta_final_inmutable', f"UPDATE gre_simuladas SET estado='SIMULADA_PREPARADA' WHERE id={g1['id']}", 'GRE_SIMULADA_RESPUESTA_FINAL')
falla_sql('bd_origen_inmutable', f"UPDATE gre_simuladas SET origen='SUNAT' WHERE id={g1['id']}", 'GRE_SIMULADA_REGISTRO_INMUTABLE')
falla_sql('bd_numero_inmutable', f"UPDATE gre_simuladas SET numero_ensayo=99 WHERE id={g1['id']}", 'GRE_SIMULADA_REGISTRO_INMUTABLE')
falla_sql('bd_no_se_borra', f"DELETE FROM gre_simuladas WHERE id={g2['id']}", 'GRE_SIMULADA_HISTORIAL_INMUTABLE')
falla_sql('bd_respuesta_no_se_edita', f"UPDATE gre_simulada_respuestas SET escenario='ACEPTACION' WHERE gre_simulada_id={g2['id']}", 'GRE_SIMULADA_RESPUESTA_INMUTABLE')
falla_sql('bd_aprobacion_inmutable', f"UPDATE gre_simuladas SET aprobada_por_id=emitida_por_id WHERE id={g1['id']}", 'GRE_SIMULADA_APROBACION_INMUTABLE')
falla_sql('bd_modo_real_inexistente', f"UPDATE entrega_operaciones SET modo_documental='GRE' WHERE gre_simulada_id={g1['id']}", 'ck_entrega_operaciones_documento')

# 12. Integridad del Kardex tras salida y anulación
r = ha.get('/api/integridad'); x = r.json() if r.status_code == 200 else {}
caso('integridad_kardex', r.status_code == 200 and x.get('estado') == 'OK', estado=x.get('estado'), resumen={k: v for k, v in x.items() if not isinstance(v, list)}, problemas=[p for k, v in x.items() if isinstance(v, list) for p in v][:5])

SALIDA.parent.mkdir(exist_ok=True)
SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
