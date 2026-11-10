"""UAT-005: aceptación por API del autocompletado de la GRE simulada sobre la instancia DESECHABLE DEV_UAT005 (semilla demo + sembrar_uat005.py).
Cubre maestros (almacén, proyecto con uno o varios destinos o sin ubigeo, transporte, pesos), matriz por motivo y modalidad, origen decidido
por el servidor, ediciones manuales, instantánea inmutable, permisos, idempotencia y el flujo completo de UAT-004 (aceptación, aprobación,
salida por la vía única, rechazo que bloquea). SQL solo para leer. Resultado sin secretos: resultados/API_ACEPTACION_UAT005.json."""
import datetime, hashlib, json, sys, uuid
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from uat import *
from cliente_http import entrar, lista

R = {}; SALIDA = RAIZ / 'resultados' / 'API_ACEPTACION_UAT005.json'; G = '/api/gre-simulada'
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()


def caso(nombre, ok, **detalle):
    R[nombre] = dict(ok=bool(ok), **detalle); print('PASS' if ok else 'FAIL', nombre, '' if ok else json.dumps(detalle, ensure_ascii=False, default=str)[:400], flush=True)


def q(sql): return psql(sql)
def clave(): return str(uuid.uuid4())
def stock(prod): return Decimal(q(f"SELECT coalesce(sum(s.cantidad),0) FROM stock_almacen s JOIN almacenes a ON a.id=s.almacen_id WHERE s.producto_id={prod} AND a.rol_operativo='PRINCIPAL'") or '0')


ha, hal, hco = entrar('admin.uat'), entrar('almacen.uat'), entrar('consulta.uat')
GRE0 = q('SELECT count(*) FROM gre_simuladas')
P = {c: int(q(f"SELECT id FROM productos WHERE codigo='{c}'")) for c in ('MAT-CEM', 'MAT-ARE', 'MAT-FIE', 'MAT-CLA', 'MAT-GUA')}
PR = {n: int(q(f"SELECT id FROM proyectos WHERE nombre='{n}'")) for n in ('Obra Ficticia Río Claro', 'Obra Ficticia Cerro Azul', 'Cerro Azul · Frente Norte', 'Cerro Azul · Torre A', 'Obra Ficticia Sin Ubicación')}
RIO, CERRO, NORTE, TORRE, SIN = PR.values()
AL = {c: int(q(f"SELECT id FROM almacenes WHERE codigo='{c}'")) for c in ('ALM-GEN', 'ALM-PAT')}
EMP = int(q("SELECT id FROM empresas_gestionadas WHERE tipo='PRINCIPAL'")); RUC = q(f'SELECT ruc FROM empresas_gestionadas WHERE id={EMP}'); RAZON = q(f'SELECT razon_social FROM empresas_gestionadas WHERE id={EMP}')
C = {d: int(q(f"SELECT id FROM conductores WHERE numero_documento='{d}'")) for d in ('99000911', '99000912', '99000913')}
V = {p: int(q(f"SELECT id FROM vehiculos WHERE placa='{p}'")) for p in ('ZZZ998', 'ZZZ997')}
TR = int(q("SELECT p.id FROM proveedores p JOIN proveedores_oferta_categorias c ON c.proveedor_id=p.id WHERE c.categoria='TRANSPORTE' LIMIT 1")); TR_RUC = q(f'SELECT ruc FROM proveedores WHERE id={TR}')
TR_NOMBRE = q(f'SELECT razon_social FROM proveedores WHERE id={TR}')
CARLOS = dict(tipo_documento='1', documento='99000911', nombre='Carlos Ficticio Ramos', licencia='Q99000911')


def auto(proyecto, lineas, h=None):
    return (h or hal).post(f'{G}/autocompletar', dict(proyecto_id=proyecto, detalles=[dict(producto_id=P[c], cantidad=n) for c, n in lineas]))


def cuerpo(lineas=(('MAT-CEM', 2),), proyecto=RIO, traslado=None, maestros=None, **extra):
    t = dict(motivo='13', motivo_descripcion='Traslado a obra propia (UAT-005)', modalidad='02', destinatario=dict(tipo_documento='6', documento=RUC, nombre=RAZON),
             partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110'), llegada=dict(ubigeo='150132', direccion='Jr. Ficticio 200'),
             peso_bruto='85.500', unidad_peso='KGM', vehiculo=dict(placa='ZZZ998'), conductor=CARLOS)
    t.update(traslado or {}); t = {k: v for k, v in t.items() if v is not None}
    m = dict(partida_almacen_id=AL['ALM-GEN'], llegada_proyecto_id=proyecto, vehiculo_id=V['ZZZ998'], conductor_id=C['99000911'], peso='PRODUCTOS')
    if maestros is not False:
        m.update(maestros or {})
    d = dict(clave_idempotencia=clave(), empresa_id=EMP, proyecto_id=proyecto, fecha_traslado=HOY, detalles=[dict(producto_id=P[c], cantidad=n) for c, n in lineas], traslado=t, **extra)
    if maestros is not False:
        d['maestros'] = m
    return d


def emitir(d, h=None): return (h or hal).post(G, d)
def fuentes(v): return {k: x['fuente'] for k, x in (v['traslado'].get('origen_datos') or {}).get('campos', {}).items()}


# ---------------------------------------------------------------- A. autocompletado desde maestros
a = auto(RIO, [('MAT-CEM', 5)]); A = a.json() if a.status_code == 200 else {}
gen = next((o for o in A.get('origenes', []) if o['codigo'] == 'ALM-GEN'), {}); pat = next((o for o in A.get('origenes', []) if o['codigo'] == 'ALM-PAT'), {})
caso('auto_almacen_fiscal_completo', gen.get('principal') and gen.get('ubigeo') == '150101' and gen.get('direccion') == 'Av. Ficticia de Prueba 110' and gen.get('establecimiento') == '0001', gen=gen)
caso('auto_almacen_sin_establecimiento', pat.get('establecimiento') is None and pat.get('ubigeo') == '150103' and not pat.get('principal'), pat=pat)
caso('auto_stock_sale_del_principal', A.get('almacen_stock', {}).get('codigo') == 'ALM-GEN')
caso('auto_empresa_desde_proyecto', A.get('empresa', {}).get('ruc') == RUC and A['empresa']['fuente'] == 'PROYECTO', empresa=A.get('empresa'))
caso('auto_proyecto_una_direccion', [(d['nombre'], d['ubigeo'], d['establecimiento']) for d in A.get('destinos', [])] == [('Obra Ficticia Río Claro', '150132', '0002')], destinos=A.get('destinos'))
b = auto(CERRO, [('MAT-CEM', 1)]).json()
caso('auto_proyecto_varios_destinos', [d['nombre'] for d in b['destinos']] == ['Obra Ficticia Cerro Azul', 'Cerro Azul · Frente Norte'] and b['destinos'][1]['direccion'] == 'Jr. Ficticio 310 (frente norte)', destinos=b['destinos'])
b = auto(TORRE, [('MAT-CEM', 1)]).json()
caso('auto_punto_heredado', b['destinos'][0]['heredada_de'] == 'Obra Ficticia Cerro Azul' and b['destinos'][0]['direccion'] == 'Jr. Ficticio 300' and b['destinos'][0]['establecimiento'] is None, destinos=b['destinos'])
b = auto(SIN, [('MAT-CEM', 1)]).json()
caso('auto_proyecto_sin_ubigeo', b['destinos'][0]['ubigeo'] is None and b['destinos'][0]['faltantes'] == ['dirección y ubigeo'], destinos=b['destinos'])
t = A.get('transporte', {})
pedro = next((c for c in t.get('conductores', []) if c['documento'] == '99000913'), {})
caso('auto_transporte_desde_maestro', t.get('acceso') and len(t['conductores']) == 3 and pedro.get('faltantes') and len(t['vehiculos']) == 2
     and next(v for v in t['vehiculos'] if v['placa'] == 'ZZZ998')['conductor_habitual_id'] == C['99000911'] and [x['ruc'] for x in t['transportistas']] == [TR_RUC], transporte=t)
caso('auto_peso_kgm', A.get('peso', {}).get('calculable') and A['peso']['totales'] == {'KGM': '213.750', 'TNE': '0.214'}, peso=A.get('peso'))
b = auto(RIO, [('MAT-ARE', 2), ('MAT-FIE', 10)]).json()['peso']
caso('auto_peso_unidades_no_kg', b['calculable'] and b['totales'] == {'KGM': '3289.000', 'TNE': '3.289'} and {x['codigo']: x['subtotal_kgm'] for x in b['lineas']} == {'MAT-ARE': '3200.000', 'MAT-FIE': '89.000'}, peso=b)
b = auto(RIO, [('MAT-CEM', 1), ('MAT-CLA', 3)]).json()['peso']
caso('auto_peso_desconocido_pide_confirmacion', not b['calculable'] and b['totales'] == {} and [x['codigo'] for x in b['faltantes']] == ['MAT-CLA'] and b['faltantes'][0]['unidad'] == 'KG', peso=b)
M = A.get('matrices', {})
caso('auto_matriz_04_establecimientos', M.get('04|02|0', {}).get('partida_establecimiento') == 'OBLIGATORIO' and M['04|02|0']['llegada_establecimiento'] == 'OBLIGATORIO')
caso('auto_matriz_otros_sin_establecimiento', all(M[k]['partida_establecimiento'] == 'OPCIONAL' for k in M if not k.startswith('04|')), claves=sorted(M))
caso('auto_matriz_condicionales', M['18|02|0']['llegada'] == 'NO_APLICA' and M['03|02|0']['comprador'] == 'OBLIGATORIO' and M['13|01|0']['transportista'] == 'OBLIGATORIO'
     and M['13|01|0']['vehiculo'] == 'NO_APLICA' and M['13|02|1']['vehiculo'] == 'NO_APLICA' and M['13|02|0']['conductor'] == 'OBLIGATORIO' and M['13|01|1']['transportista'] == 'OPCIONAL')
caso('auto_matriz_sin_08_09_19', not any(k.split('|')[0] in ('08', '09', '19') for k in M))
caso('auto_permiso_consulta', auto(RIO, [('MAT-CEM', 1)], hco).status_code == 403)
caso('auto_no_mueve_stock_ni_emite', q('SELECT count(*) FROM gre_simuladas') == GRE0)  # DEV_UAT007: la semilla trae históricos; se compara con el inicio

# ---------------------------------------------------------------- B. emisión: el servidor decide el origen
s0 = {c: stock(P[c]) for c in P}
r = emitir(cuerpo())
v1 = r.json() if r.status_code == 201 else {}
caso('emitir_desde_maestros', r.status_code == 201 and fuentes(v1) == dict(fecha_traslado='ENTREGA', materiales='ENTREGA', partida='ALMACEN', llegada='PROYECTO', destinatario='EMPRESA',
     vehiculo='MAESTRO_TRANSPORTE', conductor='MAESTRO_TRANSPORTE', peso='PRODUCTOS'), estado=r.status_code, fuentes=fuentes(v1), detalle=r.text[:300] if r.status_code != 201 else '')
caso('emitir_peso_trazable', v1 and v1['traslado']['origen_datos']['campos']['peso']['lineas'][0]['peso_unitario'] == '42.75' and v1['traslado']['peso_bruto'] == '85.500')
r = emitir(cuerpo(traslado=dict(partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110, puerta 2'))))
x = r.json()['traslado']['origen_datos']['campos']['partida'] if r.status_code == 201 else {}
caso('edicion_manual_direccion', x.get('fuente') == 'MANUAL' and x.get('valor_maestro', {}).get('direccion') == 'Av. Ficticia de Prueba 110' and x['ref']['codigo'] == 'ALM-GEN', partida=x)
r = emitir(cuerpo(traslado=dict(motivo='04', motivo_descripcion=None, partida=dict(ubigeo='150101', direccion='Av. Ficticia de Prueba 110', establecimiento='0001'),
                                llegada=dict(ubigeo='150132', direccion='Jr. Ficticio 200', establecimiento='0002'))))
f = fuentes(r.json()) if r.status_code == 201 else {}
caso('motivo04_establecimientos_desde_maestros', r.status_code == 201 and f.get('partida_establecimiento') == 'ALMACEN' and f.get('llegada_establecimiento') == 'PROYECTO', estado=r.status_code, f=f, d=r.text[:200])
r = emitir(cuerpo(traslado=dict(motivo='04', motivo_descripcion=None)))
caso('motivo04_sin_establecimiento_rechazado', r.status_code == 422 and 'establecimiento' in r.text, estado=r.status_code, d=r.text[:200])
r = emitir(cuerpo(traslado=dict(motivo='04', motivo_descripcion=None, partida=dict(ubigeo='150103', direccion='Av. Ficticia de Prueba 130', establecimiento='0003'),
                                llegada=dict(ubigeo='150132', direccion='Jr. Ficticio 200', establecimiento='0002')), maestros=dict(partida_almacen_id=AL['ALM-PAT'])))
f = fuentes(r.json()) if r.status_code == 201 else {}
caso('motivo04_almacen_sin_codigo_ingreso_manual', r.status_code == 201 and f.get('partida') == 'ALMACEN' and f.get('partida_establecimiento') == 'MANUAL', estado=r.status_code, f=f, d=r.text[:200])
caso('otros_motivos_no_exigen_establecimiento', emitir(cuerpo()).status_code == 201 and emitir(cuerpo(traslado=dict(motivo='01', motivo_descripcion=None,
     destinatario=dict(tipo_documento='1', documento='99000555', nombre='Cliente Ficticio UAT')))).status_code == 201)
r = emitir(cuerpo(traslado=dict(motivo='01', motivo_descripcion=None, destinatario=dict(tipo_documento='1', documento='99000556', nombre='Cliente Ficticio Dos'))))
caso('destinatario_tercero_manual', r.status_code == 201 and fuentes(r.json())['destinatario'] == 'MANUAL')
r = emitir(cuerpo(traslado=dict(modalidad='01', vehiculo=None, conductor=None, transportista=dict(ruc=TR_RUC, razon_social=TR_NOMBRE)),
                  maestros=dict(vehiculo_id=None, conductor_id=None, transportista_id=TR)))
caso('transporte_publico_desde_proveedores', r.status_code == 201 and fuentes(r.json()).get('transportista') == 'PROVEEDOR', estado=r.status_code, d=r.text[:200])
r = emitir(cuerpo(traslado=dict(modalidad='01', vehiculo=None, conductor=None), maestros=dict(vehiculo_id=None, conductor_id=None)))
caso('transporte_publico_sin_transportista_rechazado', r.status_code == 422, estado=r.status_code)
r = emitir(cuerpo(traslado=dict(modalidad='01', transportista=dict(ruc=TR_RUC, razon_social=TR_NOMBRE)), maestros=dict(transportista_id=TR)))
caso('transporte_publico_con_vehiculo_rechazado', r.status_code == 422, estado=r.status_code)
r = emitir(cuerpo(traslado=dict(vehiculo_m1_l=True)))
caso('m1l_con_vehiculo_rechazado', r.status_code == 422 and 'M1/L' in r.text, estado=r.status_code, d=r.text[:200])
r = emitir(cuerpo(traslado=dict(vehiculo_m1_l=True, vehiculo=None, conductor=None), maestros=dict(vehiculo_id=None, conductor_id=None)))
caso('m1l_sin_vehiculo', r.status_code == 201 and 'vehiculo' not in fuentes(r.json()), estado=r.status_code, d=r.text[:200])
r = emitir(cuerpo(traslado=dict(peso_bruto='90.000')))
caso('peso_productos_alterado_rechazado', r.status_code == 409 and '85.500' in r.text, estado=r.status_code, d=r.text[:200])
r = emitir(cuerpo(lineas=(('MAT-CLA', 3),), traslado=dict(peso_bruto='3.300'), maestros=dict(peso='MANUAL')))
caso('peso_manual_sin_confirmar_rechazado', r.status_code == 422 and 'Confirma' in r.text, estado=r.status_code)
r = emitir(cuerpo(lineas=(('MAT-CLA', 3),), traslado=dict(peso_bruto='3.300'), maestros=dict(peso='MANUAL', peso_confirmado=True)))
p = r.json()['traslado']['origen_datos']['campos']['peso'] if r.status_code == 201 else {}
caso('peso_manual_confirmado', r.status_code == 201 and p.get('fuente') == 'MANUAL' and p.get('sin_peso') == ['MAT-CLA'] and p.get('confirmado_por_id'), peso=p, d=r.text[:200])
r = emitir(cuerpo(lineas=(('MAT-CLA', 3),), traslado=dict(peso_bruto='3.300')))
caso('peso_productos_no_calculable_rechazado', r.status_code == 422, estado=r.status_code)
r = emitir(cuerpo(traslado=dict(motivo='03', motivo_descripcion=None, destinatario=dict(tipo_documento='1', documento='99000557', nombre='Destinatario Ficticio'))))
caso('motivo03_sin_comprador_rechazado', r.status_code == 422 and 'comprador' in r.text, estado=r.status_code)
r = emitir(cuerpo(traslado=dict(motivo='03', motivo_descripcion=None, destinatario=dict(tipo_documento='1', documento='99000557', nombre='Destinatario Ficticio'),
                                comprador=dict(tipo_documento='1', documento='99000558', nombre='Comprador Ficticio'))))
caso('motivo03_con_comprador', r.status_code == 201, estado=r.status_code, d=r.text[:200])
r = emitir(cuerpo(traslado=dict(motivo='18', motivo_descripcion=None, llegada=None), maestros=dict(llegada_proyecto_id=None)))
caso('motivo18_sin_llegada', r.status_code == 201 and r.json()['traslado']['llegada'] is None, estado=r.status_code, d=r.text[:200])
# El navegador no puede atribuir un dato a un maestro: el servidor compara con el registro elegido.
r = emitir(cuerpo(traslado=dict(vehiculo=dict(placa='ABC123'))))
x = r.json()['traslado']['origen_datos']['campos']['vehiculo'] if r.status_code == 201 else {}
caso('origen_no_lo_decide_el_navegador', x.get('fuente') == 'MANUAL' and x.get('valor_maestro') == 'ZZZ998', vehiculo=x)
caso('vehiculo_inexistente_rechazado', emitir(cuerpo(maestros=dict(vehiculo_id=999999))).status_code == 422)
caso('llegada_proyecto_ajeno_rechazado', emitir(cuerpo(maestros=dict(llegada_proyecto_id=CERRO))).status_code == 422)
r = emitir(cuerpo(traslado=dict(conductor=dict(tipo_documento='1', documento='99000913', nombre='Pedro Ficticio Soto', licencia='L-12345')), maestros=dict(conductor_id=C['99000913'])))
caso('conductor_licencia_no_gre_rechazado', r.status_code == 422, estado=r.status_code)
d = cuerpo(); r1, r2 = emitir(d), emitir(d)
caso('idempotencia_misma_clave', r1.status_code == 201 and r2.status_code == 200 and r1.json()['id'] == r2.json()['id'])
d2 = dict(d, maestros=dict(d['maestros'], partida_almacen_id=None))
caso('idempotencia_otros_maestros_rechazada', emitir(d2).status_code == 409)
r = emitir(cuerpo(maestros=False))
caso('cliente_uat004_sin_maestros', r.status_code == 201 and set(fuentes(r.json()).values()) <= {'MANUAL', 'ENTREGA'}, estado=r.status_code, f=fuentes(r.json()) if r.status_code == 201 else None)
caso('emision_no_mueve_stock', {c: stock(P[c]) for c in P} == s0)

# ---------------------------------------------------------------- C. instantánea inmutable frente a cambios del maestro
pdf0 = hal.get(f"{G}/{v1['id']}/pdf").body; vista0 = hal.get(f"{G}/{v1['id']}").json()
g = next(x for x in ha.get('/api/almacenes').json() if x['codigo'] == 'ALM-GEN')
cambio = ha.crudo('PATCH', f"/api/almacenes/{g['id']}", json.dumps(dict(codigo=g['codigo'], nombre=g['nombre'], rol_operativo=g['rol_operativo'], direccion='Av. Ficticia Mudada 999', ubigeo='150101',
                                                                        codigo_establecimiento_sunat='0001', actualizado_en=g['actualizado_en'])).encode())
ha.put(f"/api/maestros-gre/productos/{P['MAT-CEM']}/peso", dict(peso_bruto_unitario='50', unidad_peso_bruto='KGM'))
pdf1 = hal.get(f"{G}/{v1['id']}/pdf").body; vista1 = hal.get(f"{G}/{v1['id']}").json()
caso('instantanea_inmutable_ante_cambios_de_maestro', cambio.status_code == 200 and pdf0 == pdf1 and vista0['traslado'] == vista1['traslado'] and vista1['traslado']['partida']['direccion'] == 'Av. Ficticia de Prueba 110')
caso('autocompletar_refleja_maestro_nuevo', auto(RIO, [('MAT-CEM', 2)]).json()['peso']['totales']['KGM'] == '100.000')
g = next(x for x in ha.get('/api/almacenes').json() if x['codigo'] == 'ALM-GEN')
ha.crudo('PATCH', f"/api/almacenes/{g['id']}", json.dumps(dict(codigo=g['codigo'], nombre=g['nombre'], rol_operativo=g['rol_operativo'], direccion='Av. Ficticia de Prueba 110', ubigeo='150101',
                                                             codigo_establecimiento_sunat='0001', actualizado_en=g['actualizado_en'])).encode())
ha.put(f"/api/maestros-gre/productos/{P['MAT-CEM']}/peso", dict(peso_bruto_unitario='42.75', unidad_peso_bruto='KGM'))
# DEV_UAT007: el histórico de esta instancia es H1 (emitida, aprobada y con salida con el código de UAT-005); se excluyen las columnas nulas de UAT-007.
h0 = json.loads((RAIZ / 'resultados' / 'historico_previo' / 'huellas.json').read_text(encoding='utf-8')); h1 = h0['ids']['H1']
caso('historico_uat004_intacto', hashlib.sha256(hal.get(f"{G}/{h1}/pdf").body).hexdigest() == h0['pdf_h1_sha256']
     and q(f"SELECT md5((to_jsonb(g) - 'politica_aprobacion' - 'politica_version')::text) FROM gre_simuladas g WHERE id={h1}") == h0['filas']['H1'])
caso('pdf_integro', pdf0[:5] == b'%PDF-' and pdf0.rstrip().endswith(b'%%EOF'))

# ---------------------------------------------------------------- D. maestros: permisos y auditoría
caso('peso_producto_consulta_sin_permiso', hco.put(f"/api/maestros-gre/productos/{P['MAT-CLA']}/peso", dict(peso_bruto_unitario='1', unidad_peso_bruto='KGM')).status_code == 403)
caso('peso_producto_unidad_invalida', ha.put(f"/api/maestros-gre/productos/{P['MAT-CLA']}/peso", dict(peso_bruto_unitario='1', unidad_peso_bruto='M3')).status_code == 422
     and ha.put(f"/api/maestros-gre/productos/{P['MAT-CLA']}/peso", dict(peso_bruto_unitario='1')).status_code == 422
     and ha.put(f"/api/maestros-gre/productos/{P['MAT-CLA']}/peso", dict(peso_bruto_unitario='0', unidad_peso_bruto='KGM')).status_code == 422)
caso('peso_producto_lectura', ha.get(f"/api/maestros-gre/productos/{P['MAT-ARE']}/peso").json() == dict(producto_id=P['MAT-ARE'], codigo='MAT-ARE', unidad='M3', unidad_peso_bruto='TNE', peso_bruto_unitario='1.6'))
caso('establecimiento_proyecto_sin_ubicacion_propia', ha.put(f'/api/maestros-gre/proyectos/{TORRE}/establecimiento', dict(codigo_establecimiento_sunat='0005')).status_code == 422)
caso('establecimiento_proyecto_formato', ha.put(f'/api/maestros-gre/proyectos/{NORTE}/establecimiento', dict(codigo_establecimiento_sunat='ABCD')).status_code == 422)
caso('establecimiento_proyecto_consulta_sin_permiso', hco.put(f'/api/maestros-gre/proyectos/{NORTE}/establecimiento', dict(codigo_establecimiento_sunat='0005')).status_code == 403)
caso('establecimiento_proyecto_en_respuesta', next(p for p in lista(ha.get('/api/proyectos').json()) if p['id'] == RIO).get('codigo_establecimiento_sunat') == '0002')
r = ha.post(f'{G}/maestro/conductores', dict(tipo_documento='1', numero_documento='99000911', nombres='Carlos', apellidos='Duplicado', licencia='Q99000911'))
caso('conductor_maestro_duplicado', r.status_code == 409)
caso('conductor_maestro_consulta_sin_permiso', hco.post(f'{G}/maestro/conductores', dict(tipo_documento='1', numero_documento='99000966', nombres='X', apellidos='Y', licencia='Q99000966')).status_code == 403)
aud = q("SELECT string_agg(accion, ',' ORDER BY id) FROM auditoria WHERE accion IN ('ACTUALIZAR_PESO_BRUTO_PRODUCTO','ACTUALIZAR_ESTABLECIMIENTO_PROYECTO','GUARDAR_CONDUCTOR','GUARDAR_VEHICULO')") or ''
caso('auditoria_maestros', all(a in aud for a in ('ACTUALIZAR_PESO_BRUTO_PRODUCTO', 'ACTUALIZAR_ESTABLECIMIENTO_PROYECTO', 'GUARDAR_CONDUCTOR', 'GUARDAR_VEHICULO')))
caso('sin_permisos_nuevos', q('SELECT count(DISTINCT codigo) FROM permisos') == '139')

# ---------------------------------------------------------------- E. flujo de UAT-004 con una GRE autocompletada
lotes0 = q(f"SELECT string_agg(id||':'||cantidad_disponible::numeric(12,2), ',' ORDER BY id) FROM lotes WHERE producto_id={P['MAT-CEM']}")
r = emitir(cuerpo(lineas=(('MAT-CEM', 4),), traslado=dict(peso_bruto='171.000'))); g1 = r.json()
hal.post(f"{G}/{g1['id']}/respuestas", dict(escenario='ACEPTACION', clave_idempotencia=clave())); ap = ha.post(f"{G}/{g1['id']}/aprobar")
st0 = stock(P['MAT-CEM'])
sal = hal.post('/api/entregas', dict(fecha=HOY, proyecto_id=RIO, detalles=[dict(producto_id=P['MAT-CEM'], cantidad=4)], clave_idempotencia=clave(), gre_simulada_id=g1['id']))
caso('flujo_aceptada_aprobada_salida', r.status_code == 201 and ap.status_code == 200 and sal.status_code == 201 and stock(P['MAT-CEM']) == st0 - 4, emitir=r.status_code, aprobar=ap.status_code, salida=sal.status_code, d=sal.text[:200])
caso('flujo_fifo_por_via_unica', q(f"SELECT string_agg(id||':'||cantidad_disponible::numeric(12,2), ',' ORDER BY id) FROM lotes WHERE producto_id={P['MAT-CEM']}") != lotes0
     and hal.get(f"{G}/{g1['id']}").json()['salida'] == 'SALIDA_CONFIRMADA')
r = emitir(cuerpo(lineas=(('MAT-CEM', 1),), traslado=dict(peso_bruto='42.750'))); g2 = r.json()
hal.post(f"{G}/{g2['id']}/respuestas", dict(escenario='RECHAZO', clave_idempotencia=clave())); st1 = stock(P['MAT-CEM'])
sal = hal.post('/api/entregas', dict(fecha=HOY, proyecto_id=RIO, detalles=[dict(producto_id=P['MAT-CEM'], cantidad=1)], clave_idempotencia=clave(), gre_simulada_id=g2['id']))
caso('rechazo_bloquea_salida', sal.status_code == 409 and stock(P['MAT-CEM']) == st1, salida=sal.status_code)

# ---------------------------------------------------------------- F. red
eventos = [json.loads(l) for l in (LOGS / 'red_api.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
externos = [e for e in eventos if not any(h in e['destino'] for h in ('127.0.0.1', "'localhost'", '::1'))]
caso('red_api_sin_destinos_externos', not externos and not any('sunat' in e['destino'].lower() for e in eventos), eventos=len(eventos), externos=externos[:5])

SALIDA.parent.mkdir(exist_ok=True); SALIDA.write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
fallos = [k for k, v in R.items() if not v['ok']]
print('TOTAL', len(R), 'PASS', len(R) - len(fallos), 'FAIL', len(fallos), fallos)
