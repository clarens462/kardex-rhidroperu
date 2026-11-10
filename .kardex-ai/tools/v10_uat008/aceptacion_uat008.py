"""UAT-008: aceptación por API sobre la instancia DESECHABLE DEV_UAT008 restaurada a la sembrada (semilla demo + UAT-005 + históricos H1..H5 de UAT-007, migrada).
Escenarios A..G del pedido (04 entre establecimientos propios, obra de cliente sin código, exigencia que se mantiene, 13 con sustento, varios puntos de recepción,
autocompletado, cambio de destino fiscal a operativo), maestros (condición fiscal, código solo si es propio, permisos, auditoría), vista previa (mismas
comprobaciones, no guarda nada, número previsto), PDF nuevo con la estructura de la vista previa y PDF histórico idéntico. SQL solo para leer.
Resultado sin secretos: resultados/API_ACEPTACION_UAT008.json."""
import hashlib, json, sys, uuid
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar

R = {}; SALIDA = RAIZ / 'resultados' / 'API_ACEPTACION_UAT008.json'; G = '/api/gre-simulada'; MG = '/api/maestros-gre/proyectos'
HOY = psql("SELECT (now() AT TIME ZONE 'America/Lima')::date")


def caso(nombre, ok, **detalle):
    R[nombre] = dict(ok=bool(ok), **detalle); print('PASS' if ok else 'FAIL', nombre, '' if ok else json.dumps(detalle, ensure_ascii=False, default=str)[:400], flush=True)


q = psql
assert q('SELECT version_num FROM alembic_version') == 'b9d0e1f2a3b4' and q('SELECT count(*) FROM proyectos WHERE clasificacion_ubicacion IS NOT NULL') == '0', 'RESTAURAR_LA_SEMBRADA_ANTES'
ha, hal, hco = entrar('admin.uat'), entrar('almacen.uat'), entrar('consulta.uat')
previo = json.loads((RAIZ / 'resultados' / 'historico_previo' / 'huellas.json').read_text(encoding='utf-8'))
P = int(q("SELECT id FROM productos WHERE codigo='MAT-CEM'"))
PR = {n: int(q(f"SELECT id FROM proyectos WHERE nombre='{n}'")) for n in ('Obra Ficticia Río Claro', 'Obra Ficticia Cerro Azul', 'Cerro Azul · Frente Norte', 'Cerro Azul · Torre A')}
RIO, CERRO, NORTE, TORRE = PR.values()
EMP = int(q("SELECT id FROM empresas_gestionadas WHERE tipo='PRINCIPAL'")); RUC, RAZON = q(f'SELECT ruc FROM empresas_gestionadas WHERE id={EMP}'), q(f'SELECT razon_social FROM empresas_gestionadas WHERE id={EMP}')
AL = int(q("SELECT id FROM almacenes WHERE codigo='ALM-GEN'")); V = int(q("SELECT id FROM vehiculos WHERE placa='ZZZ998'")); C = int(q("SELECT id FROM conductores WHERE numero_documento='99000911'"))
CARLOS = dict(tipo_documento='1', documento='99000911', nombre='Carlos Ficticio Ramos', licencia='Q99000911')
CLIENTE = dict(tipo_documento='6', documento='20999999990', nombre='Cliente Ficticio de Obra SAC')
LLEGADA = {RIO: dict(ubigeo='150132', direccion='Jr. Ficticio 200'), CERRO: dict(ubigeo='150101', direccion='Jr. Ficticio 300'), NORTE: dict(ubigeo='150101', direccion='Jr. Ficticio 310 (frente norte)')}


def cuerpo(proyecto=RIO, nodo=None, motivo='13', descripcion='Materiales propios para ejecución de obra', destinatario=None, llegada_est=None, partida_est=None, maestros=True, proyecto_entrega=None):
    nodo = nodo or proyecto
    ll = dict(LLEGADA[nodo], **({'establecimiento': llegada_est} if llegada_est else {}))
    t = dict(motivo=motivo, motivo_descripcion=descripcion, modalidad='02', destinatario=destinatario or dict(tipo_documento='6', documento=RUC, nombre=RAZON),
             partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110', **({'establecimiento': partida_est} if partida_est else {})), llegada=ll,
             peso_bruto='42.750', unidad_peso='KGM', vehiculo=dict(placa='ZZZ998'), conductor=CARLOS)
    t = {k: v for k, v in t.items() if v is not None}
    d = dict(clave_idempotencia=str(uuid.uuid4()), empresa_id=EMP, proyecto_id=proyecto_entrega or proyecto, fecha_traslado=HOY, detalles=[dict(producto_id=P, cantidad=1)], traslado=t)
    if maestros:
        d['maestros'] = dict(partida_almacen_id=AL, llegada_proyecto_id=nodo, vehiculo_id=V, conductor_id=C, peso='PRODUCTOS')
    return d


def emitir(d, h=None): return (h or hal).post(G, d)
def previa(d, h=None): return (h or hal).post(f'{G}/vista-previa', d)
def recepcion(pid, clase, codigo=None, punto=None, h=None): return (h or ha).put(f'{MG}/{pid}/recepcion', dict(clasificacion_ubicacion=clase, codigo_establecimiento_sunat=codigo, punto_recepcion=punto))


def destinos(proyecto):
    return {d['proyecto_id']: d for d in hal.post(f'{G}/autocompletar', dict(proyecto_id=proyecto, detalles=[dict(producto_id=P, cantidad=1)])).json()['destinos']}


# ---------------------------------------------------------------- maestros: condición fiscal y punto de recepción
caso('maestro_consulta_sin_permiso', recepcion(CERRO, 'OBRA_CLIENTE', h=hco).status_code == 403)
caso('maestro_codigo_en_obra_de_cliente_rechazado', recepcion(CERRO, 'OBRA_CLIENTE', '0009').status_code == 422)
caso('maestro_clasificacion_invalida', recepcion(CERRO, 'ANEXO').status_code == 422)
caso('maestro_codigo_sin_ubicacion_propia', recepcion(TORRE, 'ESTABLECIMIENTO_PROPIO', '0007').status_code == 422)
r = recepcion(RIO, 'ESTABLECIMIENTO_PROPIO', '0002', 'Almacén de obra Río Claro')
caso('maestro_establecimiento_propio', r.status_code == 200 and r.json()['clasificacion_ubicacion'] == 'ESTABLECIMIENTO_PROPIO' and r.json()['codigo_establecimiento_sunat'] == '0002', s=r.status_code, t=r.text[:200])
r = recepcion(CERRO, 'OBRA_CLIENTE', None, 'Espacio asignado en obra del cliente')
caso('maestro_obra_de_cliente', r.status_code == 200 and r.json()['clasificacion_ubicacion'] == 'OBRA_CLIENTE' and r.json()['codigo_establecimiento_sunat'] is None)
caso('maestro_punto_operativo_hijo', recepcion(NORTE, 'PUNTO_OPERATIVO', None, 'Frente norte · almacén temporal').status_code == 200)
caso('maestro_endpoint_uat005_respeta_clasificacion', ha.put(f'{MG}/{CERRO}/establecimiento', dict(codigo_establecimiento_sunat='0009')).status_code == 422
     and q(f'SELECT codigo_establecimiento_sunat IS NULL FROM proyectos WHERE id={CERRO}') == 't')
aud = q("SELECT count(*) FROM auditoria WHERE accion='ACTUALIZAR_RECEPCION_PROYECTO'")
caso('maestro_auditado', aud == '3', aud=aud)

# ---------------------------------------------------------------- E/F. varios puntos de recepción y autocompletado
D = destinos(CERRO)
caso('E_varios_puntos_de_recepcion', set(D) >= {CERRO, NORTE} and D[CERRO]['clasificacion'] == 'OBRA_CLIENTE' and D[NORTE]['clasificacion'] == 'PUNTO_OPERATIVO'
     and D[NORTE]['punto_recepcion'] == 'Frente norte · almacén temporal', d={k: (v['clasificacion'], v['punto_recepcion']) for k, v in D.items()})
caso('F_obra_de_cliente_sin_codigo_propuesto', D[CERRO]['establecimiento'] is None and D[NORTE]['establecimiento'] is None)
DT = destinos(TORRE)
caso('F_torre_hereda_condicion_del_lugar', DT[TORRE]['clasificacion'] == 'OBRA_CLIENTE' and DT[TORRE]['heredada_de'] == 'Obra Ficticia Cerro Azul', d=DT[TORRE])
DR = destinos(RIO)
caso('F_establecimiento_propio_propone_codigo', DR[RIO]['establecimiento'] == '0002' and DR[RIO]['clasificacion'] == 'ESTABLECIMIENTO_PROPIO' and DR[RIO]['punto_recepcion'] == 'Almacén de obra Río Claro')

# ---------------------------------------------------------------- A/C. motivo 04
r = emitir(cuerpo(RIO, motivo='04', descripcion=None, partida_est='0001', llegada_est='0002'))
f = r.json()['traslado']['origen_datos']['campos'] if r.status_code == 201 else {}
caso('A_04_entre_establecimientos_propios', r.status_code == 201 and f['llegada_establecimiento']['fuente'] == 'PROYECTO' and f['llegada']['clasificacion'] == 'ESTABLECIMIENTO_PROPIO', s=r.status_code, t=r.text[:200])
r = emitir(cuerpo(RIO, motivo='04', descripcion=None, partida_est='0001'))
caso('C_04_sigue_exigiendo_codigo', r.status_code == 422 and 'establecimiento' in r.text and 'llegada' in r.text, t=r.text[:200])
r = emitir(cuerpo(CERRO, motivo='04', descripcion=None, partida_est='0001', llegada_est='0009'))
caso('C_04_hacia_obra_de_cliente_rechazado', r.status_code == 422 and 'solo corresponde a traslados entre establecimientos' in r.text and 'obra o ubicación de cliente' in r.text, t=r.text[:220])
r = emitir(cuerpo(CERRO, motivo='04', descripcion=None, partida_est='0001'))
caso('C_04_obra_cliente_sin_codigo_motivo_real', r.status_code == 422 and 'solo corresponde a traslados entre establecimientos' in r.text and 'requiere el código' not in r.text, t=r.text[:220])
r = emitir(cuerpo(CERRO, motivo='04', descripcion=None, partida_est='0001', llegada_est='0009', maestros=False))
caso('C_04_llegada_escrita_igual_a_obra_de_cliente', r.status_code == 422 and 'obra o ubicación de cliente' in r.text, t=r.text[:200])

# ---------------------------------------------------------------- B/D. obra de cliente y motivo 13
r = emitir(cuerpo(CERRO, destinatario=CLIENTE)); g_b = r.json() if r.status_code == 201 else {}
f = g_b.get('traslado', {}).get('origen_datos', {}).get('campos', {})
caso('B_obra_de_cliente_sin_codigo', r.status_code == 201 and 'establecimiento' not in g_b['traslado']['llegada'] or (r.status_code == 201 and not g_b['traslado']['llegada'].get('establecimiento')), s=r.status_code, t=r.text[:200])
caso('B_instantanea_de_clasificacion', f.get('llegada', {}).get('clasificacion') == 'OBRA_CLIENTE' and f['llegada'].get('punto_recepcion') == 'Espacio asignado en obra del cliente')
r = emitir(cuerpo(CERRO, llegada_est='0009'))
caso('B_codigo_en_obra_de_cliente_rechazado', r.status_code == 422 and 'no se consigna código de establecimiento' in r.text, t=r.text[:200])
caso('D_13_hacia_obra_de_cliente_propia_empresa', emitir(cuerpo(CERRO)).status_code == 201)
r = emitir(cuerpo(CERRO, descripcion='Otros'))
caso('D_13_sin_sustento_rechazado', r.status_code == 422 and 'sustento' in r.text, t=r.text[:200])
r = emitir(cuerpo(RIO))
caso('D_13_no_sustituye_a_04_entre_propios', r.status_code == 422 and 'corresponde el motivo 04' in r.text, t=r.text[:200])
caso('D_13_a_propio_con_otro_destinatario', emitir(cuerpo(RIO, destinatario=CLIENTE)).status_code == 201)
caso('E_punto_operativo_hijo', emitir(cuerpo(CERRO, nodo=NORTE)).status_code == 201)

# ---------------------------------------------------------------- G. cambio de destino fiscal a operativo
a = previa(cuerpo(RIO, motivo='04', descripcion=None, partida_est='0001', llegada_est='0002'))
b = previa(cuerpo(CERRO, motivo='04', descripcion=None, partida_est='0001', llegada_est='0002', proyecto_entrega=CERRO))
c = previa(cuerpo(CERRO, proyecto_entrega=CERRO))
caso('G_cambio_fiscal_a_operativo', a.status_code == 200 and b.status_code == 422 and c.status_code == 200 and c.json()['traslado']['origen_datos']['campos']['llegada']['clasificacion'] == 'OBRA_CLIENTE',
     s=[a.status_code, b.status_code, c.status_code])

# ---------------------------------------------------------------- vista previa
n0, a0 = q('SELECT count(*) FROM gre_simuladas'), q("SELECT count(*) FROM auditoria WHERE accion='EMITIR_GRE_SIMULADA'")
d = cuerpo(CERRO, destinatario=CLIENTE); r = previa(d); v = r.json() if r.status_code == 200 else {}
caso('previa_muestra_la_guia', r.status_code == 200 and v['vista_previa'] is True and v['numero'] is None and v['numero_previsto'].startswith('ENSAYO-SIM-')
     and v['traslado']['destinatario']['documento'] == CLIENTE['documento'] and v['materiales_detalle'][0]['codigo'] == 'MAT-CEM' and v['leyendas'][1] == 'NO EMITIDO POR SUNAT', s=r.status_code, t=r.text[:200])
caso('previa_no_guarda_nada', q('SELECT count(*) FROM gre_simuladas') == n0 and q("SELECT count(*) FROM auditoria WHERE accion='EMITIR_GRE_SIMULADA'") == a0)
caso('previa_repetible', previa(d).json().get('numero_previsto') == v.get('numero_previsto'))
r = emitir(d)
caso('previa_coincide_con_emision', r.status_code == 201 and r.json()['numero'] == v['numero_previsto'] and r.json()['traslado'] == v['traslado'] and r.json()['materiales_detalle'] == v['materiales_detalle'],
     s=r.status_code)
g_previa = r.json()
caso('previa_de_clave_usada_devuelve_la_emitida', previa(d).json().get('vista_previa') is False)
caso('previa_valida_igual_que_emitir', previa(cuerpo(CERRO, motivo='04', descripcion=None, partida_est='0001')).status_code == 422)
caso('previa_consulta_sin_permiso', previa(cuerpo(CERRO), hco).status_code == 403)

# ---------------------------------------------------------------- PDF
pdf = hal.get(f"{G}/{g_previa['id']}/pdf").body
caso('pdf_nuevo_con_estructura_de_guia', pdf[:5] == b'%PDF-' and b'Kardex UAT-008' in pdf and hal.get(f"{G}/{g_previa['id']}/pdf").body == pdf)
h1 = previo['ids']['H1']
caso('pdf_historico_identico', hashlib.sha256(hal.get(f'{G}/{h1}/pdf').body).hexdigest() == previo['pdf_h1_sha256'])
# Los históricos de esta instancia se crearon con el código de UAT-007 (ya con las columnas de política): se compara la fila completa.
caso('historicos_sin_cambios', all(q(f"SELECT md5(to_jsonb(g)::text) FROM gre_simuladas g WHERE id={i}") == previo['filas'][k] for k, i in previo['ids'].items()))

# ---------------------------------------------------------------- flujo completo con la guía nueva (UAT-004/007 intactos)
hal.post(f"{G}/{g_previa['id']}/respuestas", dict(escenario='ACEPTACION', clave_idempotencia=str(uuid.uuid4())))
ap = ha.post(f"{G}/{g_previa['id']}/aprobar")
sal = hal.post('/api/entregas', dict(fecha=HOY, proyecto_id=CERRO, detalles=[dict(producto_id=P, cantidad=1)], clave_idempotencia=str(uuid.uuid4()), gre_simulada_id=g_previa['id']))
caso('flujo_aprobacion_y_salida', ap.status_code == 200 and sal.status_code == 201, ap=ap.status_code, sal=sal.status_code, t=sal.text[:200])
caso('sin_permisos_nuevos', q('SELECT count(DISTINCT codigo) FROM permisos') == '139')
eventos = [json.loads(l) for l in (LOGS / 'red_api.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
externos = [e for e in eventos if not any(x in e['destino'] for x in ('127.0.0.1', "'localhost'", '::1'))]
caso('red_api_sin_destinos_externos', not externos, externos=externos[:5])

(RAIZ / 'resultados').mkdir(exist_ok=True); SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
