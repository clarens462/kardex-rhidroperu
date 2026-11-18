"""Datos 100 % ficticios por la API real de la DEMO (misma secuencia que la prueba del propietario, sembrar_uat.py).

Usuarios por rol, segunda empresa con su propia obra, transporte privado de ensayo, maestros, compras en distintas etapas, stock con
dos costos (FIFO) y EPP. Sin GRE externa: la organización usa la GRE integrada y el servidor no admite registrar externas. Sin GRE integrada emitida, sin credenciales SOL, sin SUNAT: el alta SUNAT DEMO de cada
empresa la hace el usuario desde «Conexión SUNAT GRE». Contraseñas generadas aquí y guardadas solo en KARDEX_DEMO_SALIDA (0600).
Uso: KARDEX_DEMO_API=http://api:8020 sembrar_demo.py
"""
from pathlib import Path
import datetime, json, os, secrets, sys, urllib.error, urllib.request, uuid
sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import AQUI, DATOS, secreto

API = os.environ.get('KARDEX_DEMO_API', 'http://api:8020').rstrip('/')
SALIDA = Path(os.environ.get('KARDEX_DEMO_SALIDA', '/salida'))
CFG = json.loads(Path(os.environ.get('KARDEX_DEMO_CONFIG', AQUI.parent / 'config' / 'organizacion_demo.json')).read_text(encoding='utf-8'))
MARCA = DATOS / 'SEMILLA_DEMO.json'
HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat(); R = {}
ADMIN = CFG['administrador']['usuario']; DEMO = CFG['demo']
DOCS = DATOS / 'documentos-ensayo'
AVISO = 'DOCUMENTO SINTETICO DE ENSAYO - NO EMITIDO NI VALIDADO POR SUNAT - SIN VALOR LEGAL'


class Resp:
    def __init__(self, s, b): self.status_code, self.body = s, b
    @property
    def text(self): return self.body.decode('utf-8', 'replace')
    def json(self): return json.loads(self.body)


class H:
    def __init__(self, token=None): self.token = token
    def crudo(self, m, ruta, datos=None, tipo='application/json'):
        q = urllib.request.Request(API + ruta, data=datos, method=m, headers={'Content-Type': tipo, **({'Authorization': 'Bearer ' + self.token} if self.token else {})})
        try:
            with urllib.request.urlopen(q, timeout=90) as x: return Resp(x.status, x.read())
        except urllib.error.HTTPError as e: return Resp(e.code, e.read())
    def get(self, r): return self.crudo('GET', r)
    def post(self, r, c=None): return self.crudo('POST', r, json.dumps(c if c is not None else {}).encode())
    def put(self, r, c=None): return self.crudo('PUT', r, json.dumps(c).encode())
    def patch(self, r, c=None): return self.crudo('PATCH', r, json.dumps(c).encode())
    def multipart(self, r, campos, contenido, nombre='ensayo.pdf', tipo='application/pdf'):
        b = 'DemoLimite'; d = b''
        for k, v in campos.items(): d += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        d += f'--{b}\r\nContent-Disposition: form-data; name="archivo"; filename="{nombre}"\r\nContent-Type: {tipo}\r\n\r\n'.encode() + contenido + f'\r\n--{b}--\r\n'.encode()
        return self.crudo('POST', r, d, 'multipart/form-data; boundary=' + b)


def pdf(texto): return f'%PDF-1.4\n% {AVISO}\n{texto}\n%%EOF\n'.encode('latin-1', 'replace')


CLAVES = {}
def clave(u):
    if u == ADMIN: return secreto('admin_demo')
    return CLAVES.setdefault(u, secrets.token_urlsafe(15))


def entrar(u):
    r = H().post('/api/auth/login', dict(username=u, password=clave(u))); assert r.status_code == 200, (u, r.status_code); return H(r.json()['access_token'])


def paso(n, r, *esp):
    c = r.status_code in (esp or (200, 201)); R[n] = dict(ok=c, estado=r.status_code, **({} if c else dict(detalle=r.text[:300]))); print('PASS' if c else 'FAIL', n, '' if c else (r.status_code, r.text[:300]), flush=True)
    return r.json() if c and r.body[:1] in b'{[' else None


def lista(x): return x if isinstance(x, list) else x.get('items', [])


def main():
    if MARCA.exists():
        print('YA_SEMBRADA', MARCA); return
    SALIDA.mkdir(parents=True, exist_ok=True); DOCS.mkdir(parents=True, exist_ok=True)
    h = entrar(ADMIN)
    obras = lista(h.get('/api/proyectos').json()); obra = obras[0]['id']; obra2 = obras[1]['id'] if len(obras) > 1 else obra
    area_org = lista(h.get('/api/usuarios').json())[0]['area_organizacional_id']

    # Segunda empresa ficticia de la organización, con su obra (la empresa emisora de una GRE es la de la obra).
    b = DEMO['empresa_b']
    eb = paso('empresa_b', h.post('/api/empresas-gestionadas/guardar-con-ruc', dict(nombre=b['nombre'], codigo=b['codigo'], tipo='VINCULADA', ruc=b['ruc'], razon_social=b['razon_social'],
                                                                                    domicilio_fiscal=b['domicilio_fiscal'], direccion_documentos=b['direccion_documentos'])))
    ob = paso('obra_empresa_b', h.post('/api/proyectos', dict(nombre=b['proyecto']['nombre'], direccion=b['proyecto']['direccion'], ubigeo=b['proyecto']['ubigeo'], empresa_id=eb['id'])))
    # Transporte privado de ensayo (maestros GRE).
    co = paso('conductor', h.post('/api/gre/conductores', DEMO['conductor']))
    paso('vehiculo', h.post('/api/gre/vehiculos', dict(DEMO['vehiculo'], conductor_habitual_id=co['id'])))

    USUARIOS = {ADMIN: 'ADMIN — administrador de la organización'}
    pv1 = paso('proveedor_1', h.post('/api/compras/catalogos/proveedores', dict(razon_social=DEMO['proveedores'][0][0], ruc=DEMO['proveedores'][0][1])))
    pv2 = paso('proveedor_2', h.post('/api/compras/catalogos/proveedores', dict(razon_social=DEMO['proveedores'][1][0], ruc=DEMO['proveedores'][1][1])))
    for nom, rol, desc in (('almacen', 'ALMACEN', 'ALMACEN — opera almacén y entregas con GRE DEMO'), ('jefe', 'ALMACEN', 'ALMACEN — responsable de almacén'),
                           ('contabilidad', 'CONTABILIDAD', 'CONTABILIDAD — compras y pagos'), ('hse', 'HSE', 'HSE — EPP y seguridad'), ('consulta', 'CONSULTA', 'CONSULTA — solo lectura'),
                           ('proveedor', 'PROVEEDOR', 'PROVEEDOR — portal de proveedores (/proveedor)')):
        u = f'{nom}.demo'
        x = paso(f'usuario_{nom}', h.post('/api/usuarios', dict(username=u, nombre=f'{nom.capitalize()} DEMO (ficticio)', password=clave(u), rol=rol, area_organizacional_id=area_org, exigir_cambio_clave=False,
                                                               **(dict(proveedor_id=pv1['id']) if rol == 'PROVEEDOR' else {}))))
        if x:
            USUARIOS[u] = desc
            for o in {obra, obra2, ob['id']}: paso(f'asigna_{nom}_{o}', h.put(f'/api/proyectos/{o}/usuarios/{x["id"]}', dict(activo=True)))
    destino = SALIDA / 'usuarios_demo.json'
    fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump({u: dict(rol=d, clave=clave(u)) for u, d in USUARIOS.items() if u != ADMIN}, f, ensure_ascii=False, indent=1)

    prods = {}
    for cod, des, und in (('MAT-CEM', 'Cemento ficticio 42.5 kg', 'BLS'), ('MAT-TUB', 'Tubería PVC ficticia 2 pulg', 'UND'), ('MAT-GUA', 'Guantes de trabajo ficticios', 'PAR'),
                          ('MAT-CAB', 'Cable ficticio N.° 12', 'M'), ('MAT-PIN', 'Pintura ficticia blanca', 'GLN'), ('MAT-CLA', 'Clavos ficticios 2 pulg', 'KG'),
                          ('MAT-VAL', 'Válvula ficticia 1 pulg', 'UND'), ('MAT-LIJ', 'Lija ficticia N.° 80', 'UND'), ('MAT-ARE', 'Arena gruesa ficticia', 'M3'), ('MAT-FIE', 'Fierro corrugado ficticio 1/2', 'UND')):
        p = paso(f'producto_{cod}', h.post('/api/compras/catalogos/productos', dict(codigo=cod, descripcion=des, unidad=und, marca='FICTICIA')))
        if p: prods[cod] = p['id']
    hp = entrar('proveedor.demo')

    def requerimiento(prod, cant, enviar=True):
        rq = paso(f'rq_{prod}', h.post('/api/requerimientos', dict(area_codigo='ALMACEN', almacen_codigo='ALM-GEN', fecha=HOY, proyecto_id=obra, detalles=[dict(producto_id=prods[prod], cantidad=cant)])))
        if enviar and rq: paso(f'rq_enviar_{prod}', h.post(f"/api/requerimientos/{rq['id']}/enviar", dict()))
        return rq

    def cotizar(rq, cant, precio, n):
        co = paso(f'cot_{n}', h.post(f"/api/requerimientos/{rq['id']}/cotizaciones", dict(proveedor_id=pv1['id'], numero=f'COT-FICT-{n}', fecha=HOY, detalles=[dict(requerimiento_detalle_id=rq['detalles'][0]['id'], cantidad=cant, precio_unitario=precio)])))
        paso(f'cot_archivo_{n}', h.multipart(f"/api/cotizaciones/{co['id']}/archivo", {}, pdf(f'COTIZACION FICTICIA {n}'))); co.setdefault('requerimiento_id', rq['id']); return co

    empresa_a = next(e for e in lista(h.get('/api/empresas-gestionadas').json()) if e['tipo'] == 'PRINCIPAL')['id']
    def orden(co, cant, n):
        paso(f'cot_revision_{n}', h.post(f"/api/requerimientos/{co['requerimiento_id']}/cotizaciones/enviar-revision", dict())); paso(f'cot_aprobar_{n}', h.post(f"/api/cotizaciones/{co['id']}/aprobar-pago", dict()))
        return paso(f'oc_{n}', h.post(f"/api/cotizaciones/{co['id']}/orden-compra", dict(fecha_emision=HOY, empresa_compradora_id=empresa_a, igv_porcentaje=18, datos_pdf={}, detalles=[dict(cotizacion_detalle_id=co['detalles'][0]['id'], cantidad=cant)], condiciones_pago='Crédito 30 días (ficticio)')))

    def aceptada(oc, n):
        for acc in ('enviar-aprobacion', 'aprobar', 'enviar-proveedor'): paso(f'oc_{acc}_{n}', h.post(f"/api/ordenes-compra/{oc['id']}/{acc}", dict()))
        paso(f'oc_ver_{n}', hp.post(f"/api/proveedor/ordenes-compra/{oc['id']}/ver", dict())); paso(f'oc_acepta_{n}', hp.post(f"/api/proveedor/ordenes-compra/{oc['id']}/responder", dict(accion='ACEPTAR', comentario='Aceptación ficticia')))

    # A. Ciclo completo: requerimiento → cotización → orden → aceptación → pago → recepción.
    rq = requerimiento('MAT-CEM', 100); co = cotizar(rq, 100, '25.50', 'A'); oc = orden(co, 100, 'A'); aceptada(oc, 'A')
    pago = paso('pago_A', h.multipart(f"/api/ordenes-compra/{oc['id']}/pagos", dict(fecha=HOY, medio_pago='TRANSFERENCIA', numero_operacion='OP-FICT-A', detalles_json=json.dumps([dict(cotizacion_detalle_id=co['detalles'][0]['id'], cantidad=100)])), pdf('VOUCHER FICTICIO A')))
    paso('recepcion_A', h.post(f"/api/compras/desde-pago/{pago['movimiento']['id']}", dict(fecha=HOY, tipo_documento='FACTURA', numero_documento='F-FICT-A1')))
    # B. Orden aceptada sin pagar. C. Orden pendiente de aprobación. D. Cotización en revisión. E. Requerimiento enviado sin cotizar. F. Borrador.
    rq = requerimiento('MAT-TUB', 40); co = cotizar(rq, 40, '12.00', 'B'); oc = orden(co, 40, 'B'); aceptada(oc, 'B')
    rq = requerimiento('MAT-CAB', 200); co = cotizar(rq, 200, '2.40', 'C'); orden(co, 200, 'C')
    rq = requerimiento('MAT-PIN', 15); cotizar(rq, 15, '48.00', 'D'); paso('cot_revision_D', h.post(f"/api/requerimientos/{rq['id']}/cotizaciones/enviar-revision", dict()))
    requerimiento('MAT-VAL', 12); requerimiento('MAT-LIJ', 50, enviar=False)

    # Inventario sintético y segundo lote a otro costo (FIFO).
    paso('compra_cemento_2', h.post('/api/compras', dict(fecha=HOY, proveedor_id=pv2['id'], almacen_codigo='ALM-GEN', tipo_documento='FACTURA', numero_documento='F-FICT-B1', detalles=[dict(producto_id=prods['MAT-CEM'], cantidad=50, costo_unitario='27.00')])))
    paso('compra_varios', h.post('/api/compras', dict(fecha=HOY, proveedor_id=pv2['id'], almacen_codigo='ALM-GEN', tipo_documento='FACTURA', numero_documento='F-FICT-B2',
                                                      detalles=[dict(producto_id=prods[c], cantidad=q, costo_unitario=u) for c, q, u in (('MAT-GUA', 200, '5.00'), ('MAT-CLA', 80, '8.00'), ('MAT-VAL', 30, '35.00'), ('MAT-ARE', 20, '60.00'), ('MAT-FIE', 150, '28.00'))])))
    paso('entrega_excepcion_ensayo', h.post('/api/entregas', dict(fecha=HOY, proyecto_id=obra, detalles=[dict(producto_id=prods['MAT-GUA'], cantidad=20)], clave_idempotencia=str(uuid.uuid4()),
                                                                  excepcion_gre=dict(codigo='SIN_TRASLADO_EXTERNO', motivo='Entrega en el mismo local (ensayo DEMO)'))), 201)
    paso('devolucion', h.post('/api/devoluciones', dict(fecha=HOY, proyecto_id=obra, tipo_documento='GUIA_INGRESO', numero_documento='DEV-FICT-1', detalles=[dict(producto_id=prods['MAT-GUA'], cantidad=3)])))

    # EPP y trabajadores ficticios.
    tipo = paso('epp_tipo', h.post('/api/epp/tipos', dict(codigo='CASCO', nombre='Casco de seguridad')))
    tipo2 = paso('epp_tipo2', h.post('/api/epp/tipos', dict(codigo='LENTES', nombre='Lentes de seguridad')))
    ep = paso('epp_producto', h.post('/api/epp/productos', dict(codigo='EPP-CAS', descripcion='Casco ficticio', unidad='UND', tipo_epp_id=tipo['id'], stock_minimo=5)))
    ep2 = paso('epp_producto2', h.post('/api/epp/productos', dict(codigo='EPP-LEN', descripcion='Lentes ficticios', unidad='UND', tipo_epp_id=tipo2['id'], stock_minimo=5)))
    paso('epp_compra', h.post('/api/compras', dict(fecha=HOY, proveedor_id=pv2['id'], almacen_codigo='ALM-EPP', tipo_documento='FACTURA', numero_documento='F-FICT-E1',
                                                   detalles=[dict(producto_id=ep['producto_id'], cantidad=30, costo_unitario='20.00'), dict(producto_id=ep2['producto_id'], cantidad=30, costo_unitario='9.00')])))
    cargo = paso('epp_cargo', h.post('/api/epp/cargos', dict(nombre='Operario (ficticio)')))
    paso('epp_matriz', h.post('/api/epp/matrices', dict(cargo_id=cargo['id'], nombre='Matriz Operario (ficticia)', vigencia_desde=HOY, detalles=[dict(tipo_epp_id=tipo['id'], cantidad_requerida=1), dict(tipo_epp_id=tipo2['id'], cantidad_requerida=1)])))
    trab = [paso(f'trabajador_{i}', h.post('/api/epp/trabajadores', dict(documento=f'9900000{i}', nombre_completo=f'Trabajador Ficticio DEMO {i}', cargo_id=cargo['id']))) for i in (1, 2, 3)]
    paso('epp_entrega', h.post('/api/epp/entregas', dict(fecha=HOY, trabajador_id=trab[0]['id'], proyecto_id=obra, tipo_documento='VALE', numero_documento='VALE-FICT-1', detalles=[dict(producto_epp_id=ep['producto_epp_id'], cantidad=1)])))

    fallos = [k for k, v in R.items() if not v.get('ok')]
    MARCA.write_text(json.dumps(dict(fecha=HOY, pasos=len(R), fallos=fallos, empresa_b=eb['id'], obra_b=ob['id']), ensure_ascii=False, indent=1), encoding='utf-8')
    print('SIEMBRA', len(R) - len(fallos), '/', len(R), 'FALLOS', fallos, flush=True)
    if fallos: raise SystemExit(1)


if __name__ == '__main__':
    main()
