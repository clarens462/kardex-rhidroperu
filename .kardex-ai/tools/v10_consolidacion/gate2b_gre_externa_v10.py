"""Gate 2B: cierre de brechas de GRE externa sobre instalaciones limpias F9 desechables (A principal, B aislamiento). API, PostgreSQL e interfaz.
Datos sintéticos; la API y PostgreSQL solo preparan maestros (usuarios, producto, stock, empresa vinculada, contrato de módulo por el CLI del operador)
y verifican invariantes. Termina con el respaldo y la restauración oficiales (backup.sh/restore.sh) y la verificación de adjuntos.
Ejecutar con certificacion_redirigir_v10.py y CERT_V10_OUT."""
import asyncio, hashlib, importlib.util, json, os, secrets, shutil, subprocess, sys, tempfile, threading, time, traceback, urllib.request, uuid
from decimal import Decimal
from pathlib import Path

BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'; CERT = Path(os.environ['CERT_V10_OUT']); X = CERT / 'gate2b'; X.mkdir(parents=True, exist_ok=True)
CABEZA = 'f9a0b1c2d3e4'
driver = H / 'instalacion_limpia_v10.py'; sys.argv = [str(driver), 'gate2b-gre-externa']
spec = importlib.util.spec_from_file_location('g2b', driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = CABEZA; os.environ.update(m.ENV0)
ns = {'__name__': 'g2b_adapter'}; exec(compile((m.H / 'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0], str(m.H / 'ab_v10.py'), 'exec'), ns); a9 = ns['a9']
from certificacion_circuitos_v10 import boton, PUERTO_UI
R = dict(head=subprocess.check_output(['git', '-C', str(BASE), 'rev-parse', 'HEAD'], text=True).strip(), checks=[], ids={}, etapas={})
def check(name, value, detail=None):
    R['checks'].append(dict(name=name, passed=bool(value), **({'detail': str(detail)[:500]} if detail is not None and not value else {}))); print('PASS' if value else 'FAIL', name, flush=True)
def guardar():
    R.update(PASS=sum(x['passed'] for x in R['checks']), FAIL=sum(not x['passed'] for x in R['checks'])); (X / 'GATE2B.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
def data(r):
    assert r.status_code in (200, 201), (r.status_code, r.text[:500]); return r.json()
def etapa(nombre, fn):
    try: fn(); R['etapas'][nombre] = 'COMPLETADA'
    except BaseException as e: R['etapas'][nombre] = 'ERROR: ' + repr(e)[:400]; R.setdefault('trazas', {})[nombre] = traceback.format_exc()[-2000:]
    print('ETAPA', nombre, R['etapas'][nombre][:120], flush=True); guardar()
PY = sys.executable; BACK = BASE / 'backend'; E = '/api/gre-externas'; PDF = b'%PDF-1.4\nGUIA SINTETICA GATE 2B\n%%EOF\n'; CONS = b'%PDF-1.4\nCONSTANCIA SINTETICA DE CONSULTA\n%%EOF\n'


def xml_gre(ruc, serie, num, fecha, dest, motivo, modalidad, inicio, peso, unidad, partida, llegada, lineas, placa=None, conductor=None, transportista=None, extra=''):
    trans = f'<cac:CarrierParty><cac:PartyIdentification><cbc:ID schemeID="6">{transportista}</cbc:ID></cac:PartyIdentification></cac:CarrierParty>' if transportista else ''
    driver_ = f'<cac:DriverPerson><cbc:ID schemeID="1">{conductor}</cbc:ID></cac:DriverPerson>' if conductor else ''
    equipo = f'<cac:TransportHandlingUnit><cac:TransportEquipment><cbc:ID>{placa}</cbc:ID></cac:TransportEquipment></cac:TransportHandlingUnit>' if placa else ''
    items = ''.join(f'<cac:DespatchLine><cbc:ID>{i}</cbc:ID><cbc:DeliveredQuantity unitCode="NIU">{c}</cbc:DeliveredQuantity><cac:Item><cbc:Description>Bien {k}</cbc:Description><cac:SellersItemIdentification><cbc:ID>{k}</cbc:ID></cac:SellersItemIdentification></cac:Item></cac:DespatchLine>' for i, (k, c) in enumerate(lineas, 1))
    return (f'<?xml version="1.0" encoding="UTF-8"?>{extra}<DespatchAdvice xmlns="urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2" '
            'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
            f'<cbc:UBLVersionID>2.1</cbc:UBLVersionID><cbc:ID>{serie}-{num}</cbc:ID><cbc:IssueDate>{fecha}</cbc:IssueDate><cbc:DespatchAdviceTypeCode>09</cbc:DespatchAdviceTypeCode>'
            f'<cac:DespatchSupplierParty><cac:Party><cac:PartyIdentification><cbc:ID schemeID="6">{ruc}</cbc:ID></cac:PartyIdentification></cac:Party></cac:DespatchSupplierParty>'
            f'<cac:DeliveryCustomerParty><cac:Party><cac:PartyIdentification><cbc:ID schemeID="{dest[0]}">{dest[1]}</cbc:ID></cac:PartyIdentification><cac:PartyLegalEntity><cbc:RegistrationName>{dest[2]}</cbc:RegistrationName></cac:PartyLegalEntity></cac:Party></cac:DeliveryCustomerParty>'
            f'<cac:Shipment><cbc:ID>1</cbc:ID><cbc:HandlingCode>{motivo}</cbc:HandlingCode><cbc:GrossWeightMeasure unitCode="{unidad}">{peso}</cbc:GrossWeightMeasure>'
            f'<cac:ShipmentStage><cbc:TransportModeCode>{modalidad}</cbc:TransportModeCode><cac:TransitPeriod><cbc:StartDate>{inicio}</cbc:StartDate></cac:TransitPeriod>{trans}{driver_}</cac:ShipmentStage>'
            f'<cac:Delivery><cac:DeliveryAddress><cbc:ID>{llegada}</cbc:ID></cac:DeliveryAddress><cac:Despatch><cac:DespatchAddress><cbc:ID>{partida}</cbc:ID></cac:DespatchAddress></cac:Despatch></cac:Delivery>'
            f'{equipo}</cac:Shipment>{items}</DespatchAdvice>').encode()


c = cb = None; ctx = {}
try:
    for n in ('a', 'b'): assert not m.raiz(n).exists() and not m.abierto(m.PUERTO[n]) and not m.abierto(8041 if n == 'a' else 8042), 'DISPOSABLE_BUSY'
    for n in ('a', 'b'): assert m.instalar(n), 'INSTALLATION_FAILED_' + n
    check('instalacion_limpia_a_cabeza_f9', m.q('a', 'SELECT version_num FROM alembic_version') == CABEZA)
    check('instalacion_limpia_b_cabeza_f9', m.q('b', 'SELECT version_num FROM alembic_version') == CABEZA)
    check('tablas_nuevas_vacias_y_permisos_139', all(m.q('a', f'SELECT count(*) FROM {t}') == '0' for t in ('gre_externa_documentos', 'gre_externa_eventos', 'gre_externa_habilitaciones')) and m.q('a', 'SELECT count(*) FROM permisos') == '139')
    c = a9.Cliente('a'); cb = a9.Cliente('b'); tenant = c.q('SELECT id FROM tenants'); url = f"postgresql+psycopg://postgres:{c.leer('su.txt')}@127.0.0.1:{c.pg}/{c.db}"
    r = subprocess.run([PY, 'scripts/modulos_organizacion.py', '--tenant-id', tenant, '--modulo', 'gre', '--expected-db', c.db, '--retirar', '--operador', 'gate2b', '--motivo', 'Ensayo GRE externa sin GRE integrada'], cwd=str(BACK), env=dict(c.entorno(), KARDEX_INSTALL_DATABASE_URL=url), capture_output=True, text=True, encoding='utf-8', timeout=120)
    check('operador_retira_gre_integrada', r.returncode == 0, r.stderr[-200:])
    base_entorno = c.entorno; c.entorno = lambda **k: base_entorno(KARDEX_GRE_EXTERNA_ENSAYO='1', KARDEX_GRE_EXTERNA_MAX_MB='1', **k)
    c.arrancar(); h = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt')); cb.arrancar(); hb = a9.entrar(cb.api, cb.cfg['administrador']['usuario'], cb.leer('admin.txt'))
    ruc = c.cfg['organizacion']['ruc']; principal = next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo'] == 'PRINCIPAL'); hoy = a9.HOY
    proyecto = data(h.get('/api/proyectos'))[0]['id']; org = int(c.q('SELECT min(id) FROM areas_organizacionales')); clave = secrets.token_urlsafe(18); U = {}
    for nombre, rol in (('registra', 'ALMACEN'), ('jefe', 'ALMACEN'), ('conta', 'CONTABILIDAD'), ('consulta', 'CONSULTA')):
        u = data(h.post('/api/usuarios', dict(username=f'g2b.{nombre}', nombre=f'Gate2B {nombre}', password=clave, rol=rol, area_organizacional_id=org)))
        data(h.put(f'/api/proyectos/{proyecto}/usuarios/{u["id"]}', dict(activo=True))); U[nombre] = dict(id=u['id'], h=a9.entrar(c.api, f'g2b.{nombre}', clave))
    pref = '20997' + str(int(time.time()) % 100000).zfill(5); ruc_prov = next(pref + str(i) for i in range(10) if c.q(f"SELECT kardex_ruc_valido('{pref}{i}')") == 't')
    prov = data(h.post('/api/compras/catalogos/proveedores', dict(razon_social='Proveedor Gate2B', ruc=ruc_prov)))
    prod = data(h.post('/api/compras/catalogos/productos', dict(codigo='G2B-01', descripcion='Material sintético GRE externa', unidad='UND')))
    data(h.post('/api/compras', dict(fecha=hoy, proveedor_id=prov['id'], almacen_codigo=principal, tipo_documento='FACTURA', numero_documento='G2B-STOCK', detalles=[dict(producto_id=prod['id'], cantidad=20, costo_unitario=5)])))
    stock = lambda: Decimal(c.q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={prod['id']}"))
    R['ids'].update(tenant=tenant, proyecto=proyecto, producto=prod['id'], usuarios={k: v['id'] for k, v in U.items()})
    hr, hj, hc, hq = U['registra']['h'], U['jefe']['h'], U['conta']['h'], U['consulta']['h']
    TR = dict(motivo='13', motivo_descripcion='Traslado a obra propia', modalidad='02', destinatario=dict(tipo_documento='6', documento=ruc, nombre=c.cfg['organizacion']['razon_social']),
              partida=dict(ubigeo='150101', direccion='Almacén central sintético'), llegada=dict(ubigeo='150132', direccion='Obra sintética Gate 2B'), peso_bruto='12.500', unidad_peso='KGM',
              vehiculo=dict(placa='ABC123'), conductor=dict(tipo_documento='1', documento='45678912', nombre='Conductor Sintético', licencia='Q45678912'))
    def cuerpo(n, cantidad=1, traslado=TR, **k):
        return {**dict(ruc_emisor=ruc, serie='EG02', correlativo=n, fecha_emision=hoy, fecha_traslado=hoy, proyecto_id=proyecto, detalles=[dict(producto_id=prod['id'], cantidad=cantidad)], **({'traslado': traslado} if traslado else {})), **k}
    def xml(n, cantidad=1, **cambios):
        p = dict(ruc=ruc, serie='EG02', num=n, fecha=hoy, dest=('6', ruc, c.cfg['organizacion']['razon_social']), motivo='13', modalidad='02', inicio=hoy, peso='12.500', unidad='KGM',
                 partida='150101', llegada='150132', lineas=[('G2B-01', cantidad)], placa='ABC123', conductor='45678912'); p.update(cambios)
        return xml_gre(**p)
    def verificada(n, cantidad=1, doc=None):
        g = data(hr.post(E, cuerpo(n, cantidad)))['id']; data(hr.multipart(f'{E}/{g}/evidencia', {}, doc or xml(n, cantidad))); data(hr.post(f'{E}/{g}/solicitar-verificacion'))
        data(hc.multipart(f'{E}/{g}/verificar', dict(resultado='VALIDA', observacion='Consulta sintética en SUNAT: válida', fecha_consulta=hoy, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true'), CONS + str(n).encode()))
        return g
    salida = lambda s, g, k=None, cantidad=1: s.post('/api/entregas', dict(fecha=hoy, proyecto_id=proyecto, detalles=[dict(producto_id=prod['id'], cantidad=cantidad)], clave_idempotencia=k or str(uuid.uuid4()), gre_externa_id=g))
    env_cli = dict(c.entorno(), DATABASE_URL=url, JWT_SECRET_KEY=c.leer('jwt.txt'), KARDEX_STORAGE_ROOT=str(c.raiz / 'storage'), KARDEX_ENSAYO_RECIBO=str(c.raiz / 'recibo.json'))
    (X / 'facultad.pdf').write_bytes(b'%PDF-1.4\nPODER SINTETICO DEL REPRESENTANTE LEGAL\n%%EOF\n')
    def habilitar(*responsables, modo='ENSAYO', hasta=None):
        args = [PY, 'scripts/habilitacion_gre_externa.py', 'otorgar', '--organizacion', c.cfg['organizacion']['codigo'], '--ruc', ruc, '--modo', modo, '--representante-nombre', 'Representante Sintético',
                '--representante-documento', '40000001', '--representante-cargo', 'Gerente general (poder sintético)', '--facultad', str(X / 'facultad.pdf'), '--vigente-hasta', hasta or '2027-06-30', '--operador', 'Operador Gate2B']
        for u in responsables: args += ['--responsable', u]
        return subprocess.run(args, cwd=str(BACK), env=env_cli, capture_output=True, text=True, encoding='utf-8', timeout=120)
    ctx.update(locals())

    def brecha2_datos_traslado():
        r = hr.post(E, cuerpo(1, traslado=None)); check('api_registro_sin_traslado_compatible', r.status_code == 201 and r.json()['datos_traslado_completos'] is False, r.text[:200]); R['ids']['sin_traslado'] = r.json()['id']
        casos = {'publico_sin_transportista': {**TR, 'modalidad': '01', 'vehiculo': None, 'conductor': None}, 'privado_sin_vehiculo': {**TR, 'vehiculo': None, 'conductor': None},
                 'motivo_no_soportado': {**TR, 'motivo': '99'}, 'venta_a_si_mismo': {**TR, 'motivo': '01'}, 'privado_con_transportista': {**TR, 'transportista': dict(ruc=ruc_prov, razon_social='X')},
                 'motivo_13_sin_descripcion': {**TR, 'motivo_descripcion': None}, 'ubigeo_invalido': {**TR, 'partida': dict(ubigeo='15A101', direccion='Partida')}, 'licencia_invalida': {**TR, 'conductor': {**TR['conductor'], 'licencia': 'X1'}},
                 'campo_desconocido': {**TR, 'inventado': 'x'}}
        for nombre, t in casos.items():
            r = hr.post(E, cuerpo(900 + len(R['checks']), traslado=t)); check('traslado_rechaza_' + nombre, r.status_code == 422, (r.status_code, r.text[:160]))
        r = hr.post(E, cuerpo(2, traslado={**TR, 'vehiculo': None, 'conductor': None, 'vehiculo_m1_l': True})); check('traslado_privado_m1l_sin_vehiculo_admitido', r.status_code == 201, r.text[:200])
        r = hr.post(E, cuerpo(3, traslado={**TR, 'modalidad': '01', 'vehiculo': None, 'conductor': None, 'transportista': dict(ruc=ruc_prov, razon_social='Transportes Sintéticos SAC')}))
        check('traslado_publico_con_transportista_admitido', r.status_code == 201 and r.json()['traslado']['transportista']['ruc'] == ruc_prov, r.text[:200])
        check('traslado_snapshot_completo', r.json()['datos_traslado_completos'] and r.json()['traslado']['partida']['ubigeo'] == '150101')
        check('registro_ruc_ajeno_422', hr.post(E, cuerpo(4, ruc_emisor='20400000019')).status_code == 422)
        check('registro_fecha_traslado_anterior_422', hr.post(E, cuerpo(5, fecha_traslado='2020-01-01')).status_code == 422)
        try:
            c.q(f"UPDATE gre_externas SET peso_bruto=99 WHERE id={r.json()['id']}"); inmutable = False
        except (RuntimeError, subprocess.CalledProcessError) as e:
            inmutable = 'GRE_EXTERNA_REGISTRO_INMUTABLE' in (str(e) + str(getattr(e, 'stderr', '')))
        check('db_registro_inmutable_trigger', inmutable)

    def brecha3_documentos():
        g = data(hr.post(E, cuerpo(10)))['id']
        r = hr.multipart(f'{E}/{g}/evidencia', {}, xml(10)); cot = data(hr.get(f'{E}/{g}/historial'))['documentos'][-1]['cotejo']
        check('xml_coincidente_cotejo_coincide', r.status_code == 200 and cot['resultado'] == 'COINCIDE' and cot['naturaleza'] == 'COTEJO_LOCAL_NO_OFICIAL', (r.status_code, cot and cot.get('discrepancias'), cot and cot.get('no_verificados')))
        sha = c.q(f'SELECT sha256 FROM gre_externa_documentos WHERE gre_externa_id={g} ORDER BY id DESC LIMIT 1')
        check('hash_sha256_registrado', sha == hashlib.sha256(xml(10)).hexdigest())
        check('documento_bajo_carpeta_de_su_organizacion', c.q(f'SELECT ruta FROM gre_externa_documentos WHERE gre_externa_id={g}').startswith(f'gre_externas/{tenant}/{g}/'))
        g2 = data(hr.post(E, cuerpo(11, cantidad=2)))['id']
        data(hr.multipart(f'{E}/{g2}/evidencia', {}, xml(11, cantidad=3, peso='99.000', ruc='20400000019')))
        cot2 = data(hr.get(f'{E}/{g2}/historial'))['documentos'][-1]['cotejo']
        check('xml_discrepante_lista_campos', cot2['resultado'] == 'DISCREPA' and {'ruc_emisor', 'peso_bruto', 'lineas'} <= set(cot2['discrepancias']), cot2['discrepancias'])
        data(hr.post(f'{E}/{g2}/solicitar-verificacion'))
        r = hc.multipart(f'{E}/{g2}/verificar', dict(resultado='VALIDA', observacion='Consulta sintética en SUNAT: válida', fecha_consulta=hoy, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true'), CONS + b'x')
        check('discrepancia_impide_verificar_valida', r.status_code == 422 and c.q(f'SELECT estado FROM gre_externas WHERE id={g2}') == 'PENDIENTE_VERIFICACION', (r.status_code, r.text[:160]))
        data(hc.multipart(f'{E}/{g2}/verificar', dict(resultado='INCIERTA', observacion='Datos del archivo no coinciden con lo registrado', fecha_consulta=hoy, consulta_propia='true'), CONS + b'y'))
        data(hr.multipart(f'{E}/{g2}/evidencia', {}, xml(11, cantidad=2)))
        check('nueva_version_corrige_y_conserva_anterior', c.q(f"SELECT count(*) FROM gre_externa_documentos WHERE gre_externa_id={g2} AND tipo='GUIA'") == '2' and data(hr.get(f'{E}/{g2}/historial'))['documentos'][-1]['cotejo']['resultado'] == 'COINCIDE')
        g3 = data(hr.post(E, cuerpo(12)))['id']; data(hr.multipart(f'{E}/{g3}/evidencia', {}, PDF))
        cot3 = data(hr.get(f'{E}/{g3}/historial'))['documentos'][-1]['cotejo']
        check('pdf_campos_no_verificados', cot3['resultado'] == 'NO_VERIFICADO' and len(cot3['no_verificados']) >= 10 and not cot3['discrepancias'])
        data(hr.post(f'{E}/{g3}/solicitar-verificacion'))
        data(hc.multipart(f'{E}/{g3}/verificar', dict(resultado='VALIDA', observacion='Consulta sintética en SUNAT: válida', fecha_consulta=hoy, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true'), CONS + b'z'))
        check('no_verificados_revisados_por_otra_persona_auditado', 'revisados_manualmente=' in c.q(f"SELECT detalle FROM auditoria WHERE accion='VERIFICAR_GRE_EXTERNA' AND entidad_id={g3} ORDER BY id DESC LIMIT 1") and 'lineas' in c.q(f"SELECT detalle FROM auditoria WHERE accion='VERIFICAR_GRE_EXTERNA' AND entidad_id={g3} ORDER BY id DESC LIMIT 1"))
        g4 = data(hr.post(E, cuerpo(13)))['id']; antes = c.q('SELECT count(*) FROM gre_externa_documentos')
        xxe = xml(13, extra='<!DOCTYPE d [<!ENTITY x SYSTEM "file:///c:/windows/win.ini">]>')
        check('xml_con_dtd_entidad_rechazado', hr.multipart(f'{E}/{g4}/evidencia', {}, xxe).status_code == 422 and c.q('SELECT count(*) FROM gre_externa_documentos') == antes)
        check('xml_que_no_es_gre_rechazado', hr.multipart(f'{E}/{g4}/evidencia', {}, b'<?xml version="1.0"?><Invoice/>').status_code == 422)
        check('contenido_no_reconocido_415', hr.multipart(f'{E}/{g4}/evidencia', {}, b'MZ\x90\x00 ejecutable disfrazado').status_code == 415)
        check('pdf_truncado_rechazado', hr.multipart(f'{E}/{g4}/evidencia', {}, b'%PDF-1.4\nsin final').status_code == 422)
        grande = b'%PDF-1.4\n' + b'0' * (1024 * 1024 + 100) + b'\n%%EOF\n'
        check('tamano_maximo_configurable', hr.multipart(f'{E}/{g4}/evidencia', {}, grande).status_code == 422 and c.q('SELECT count(*) FROM gre_externa_documentos') == antes)
        try:
            c.q('UPDATE gre_externa_documentos SET sha256=sha256 WHERE id=(SELECT min(id) FROM gre_externa_documentos)'); fijo = False
        except (RuntimeError, subprocess.CalledProcessError) as e:
            fijo = 'GRE_EXTERNA_HISTORIAL_INMUTABLE' in (str(e) + str(getattr(e, 'stderr', '')))
        try:
            c.q('DELETE FROM gre_externa_documentos WHERE id=(SELECT min(id) FROM gre_externa_documentos)'); fijo = False
        except (RuntimeError, subprocess.CalledProcessError) as e:
            fijo = fijo and 'GRE_EXTERNA_HISTORIAL_INMUTABLE' in (str(e) + str(getattr(e, 'stderr', '')))
        check('documentos_solo_insercion_en_bd', fijo)
        r = h.get(f'{E}/{g}/documentos/{c.q(f"SELECT id FROM gre_externa_documentos WHERE gre_externa_id={g} LIMIT 1")}')
        check('documento_descargable_integro', r.status_code == 200 and hashlib.sha256(r.body).hexdigest() == sha)
        check('consulta_no_lee_documentos', hq.get(f'{E}/{g}/historial').status_code == 403 and hq.get(f'{E}/{g}/documentos/1').status_code == 403)
        ctx.update(g_coincide=g, g_pdf=g3)

    def brecha4_autorizacion():
        g = verificada(20)
        r = hj.post(f'{E}/{g}/aprobar-salida'); check('sin_habilitacion_no_aprueba', r.status_code == 409, (r.status_code, r.text[:160]))
        hab = data(h.get(f'{E}/habilitacion')); check('estado_sin_habilitacion_visible', hab['empresa_emisora']['ruc'] == ruc and hab['despacho_real_habilitable'] is False and not hab['habilitaciones'])
        r = habilitar('g2b.jefe', modo='REAL'); check('cli_modo_real_no_habilitable', r.returncode != 0 and 'MODO_REAL_NO_HABILITABLE' in (r.stderr + r.stdout) and c.q('SELECT count(*) FROM gre_externa_habilitaciones') == '0', (r.returncode, r.stderr[-200:]))
        r = habilitar('g2b.jefe', hasta='2030-12-31'); check('cli_vigencia_maxima', r.returncode != 0 and 'VIGENCIA_INVALIDA' in r.stderr + r.stdout)
        r = habilitar('g2b.jefe'); check('cli_otorga_habilitacion_ensayo_firmada', r.returncode == 0, r.stderr[-300:]); hid = int(json.loads(r.stdout.strip().splitlines()[-1])['habilitacion_id'])
        check('habilitacion_auditada_con_evidencia', c.q(f"SELECT count(*) FROM auditoria WHERE accion='OTORGAR_HABILITACION_GRE_EXTERNA' AND entidad_id={hid}") == '1' and len(c.q(f'SELECT facultad_sha256 FROM gre_externa_habilitaciones WHERE id={hid}')) == 64)
        check('registrador_no_aprueba_403', hr.post(f'{E}/{g}/aprobar-salida').status_code == 403)
        check('no_responsable_no_aprueba_403', hc.post(f'{E}/{g}/aprobar-salida').status_code == 403)
        check('consulta_no_aprueba_403', hq.post(f'{E}/{g}/aprobar-salida').status_code == 403)
        check('gre_sin_datos_traslado_no_se_aprueba', hj.post(f"{E}/{R['ids']['sin_traslado']}/aprobar-salida").status_code == 409)
        r = hj.post(f'{E}/{g}/aprobar-salida'); check('responsable_aprueba_salida', r.status_code == 200 and r.json()['salida_aprobada_por_id'] == U['jefe']['id'], r.text[:200])
        check('segunda_aprobacion_409', hj.post(f'{E}/{g}/aprobar-salida').status_code == 409)
        s0 = stock(); r = salida(hj, g); check('aprobador_no_ejecuta_salida_403', r.status_code == 403 and stock() == s0, (r.status_code, r.text[:160]))
        k = str(uuid.uuid4()); r1 = salida(h, g, k); r2 = salida(h, g, k)
        check('salida_ensayo_unica_e_idempotente', r1.status_code == 201 and r2.status_code == 200 and stock() == s0 - 1, (r1.status_code, r2.status_code, r1.text[:160]))
        check('segunda_salida_misma_gre_409', salida(h, g).status_code == 409 and stock() == s0 - 1)
        g2 = verificada(21); data(hj.post(f'{E}/{g2}/aprobar-salida')); s1 = stock(); res = []
        hilos = [threading.Thread(target=lambda: res.append(salida(h, g2).status_code)) for _ in range(4)]; [t.start() for t in hilos]; [t.join() for t in hilos]
        check('concurrencia_una_sola_salida', sorted(res).count(201) == 1 and stock() == s1 - 1, res)
        try:
            c.q(f"UPDATE gre_externa_habilitaciones SET responsables='[{U['conta']['id']}]' WHERE id={hid}"); bloqueado = False
        except (RuntimeError, subprocess.CalledProcessError) as e:
            bloqueado = 'GRE_EXTERNA_HABILITACION_INMUTABLE' in (str(e) + str(getattr(e, 'stderr', '')))
        check('habilitacion_no_editable_en_bd', bloqueado)
        g3 = verificada(22); data(hj.post(f'{E}/{g3}/aprobar-salida'))
        c.q('ALTER TABLE gre_externa_habilitaciones DISABLE TRIGGER trg_gre_externa_habilitacion_guard')
        try:
            c.q(f"UPDATE gre_externa_habilitaciones SET vigente_hasta='2027-12-31' WHERE id={hid}")
        finally:
            c.q('ALTER TABLE gre_externa_habilitaciones ENABLE TRIGGER trg_gre_externa_habilitacion_guard')
        s2 = stock(); r = salida(h, g3); hab = data(h.get(f'{E}/habilitacion'))
        check('alteracion_directa_invalida_firma_y_bloquea', r.status_code == 409 and stock() == s2 and hab['habilitaciones'][0]['motivo'] == 'FIRMA_INVALIDA', (r.status_code, hab['habilitaciones'][0]))
        r = habilitar('g2b.jefe'); hid2 = int(json.loads(r.stdout.strip().splitlines()[-1])['habilitacion_id'])
        r = subprocess.run([PY, 'scripts/habilitacion_gre_externa.py', 'revocar', '--id', str(hid2), '--operador', 'Operador Gate2B', '--motivo', 'Revocación sintética de prueba'], cwd=str(BACK), env=env_cli, capture_output=True, text=True, encoding='utf-8')
        g4 = verificada(23); check('revocada_no_aprueba', r.returncode == 0 and hj.post(f'{E}/{g4}/aprobar-salida').status_code == 409)
        check('revocacion_irreversible', subprocess.run([PY, 'scripts/habilitacion_gre_externa.py', 'revocar', '--id', str(hid2), '--operador', 'x', '--motivo', 'Segunda revocación'], cwd=str(BACK), env=env_cli, capture_output=True, text=True).returncode != 0)
        r = habilitar('g2b.jefe'); ctx['hid_vigente'] = int(json.loads(r.stdout.strip().splitlines()[-1])['habilitacion_id'])
        # Emisor ambiguo: una segunda empresa activa sin habilitación propia; la habilitación vigente sigue designando el RUC.
        g6 = verificada(28); data(hj.post(f'{E}/{g6}/aprobar-salida'))
        data(h.post('/api/empresas-gestionadas', dict(nombre='Empresa vinculada sintética', tipo='VINCULADA')))
        hab = data(h.get(f'{E}/habilitacion')); check('habilitacion_designa_emisor_con_dos_empresas', hab['empresa_emisora']['ruc'] == ruc)
        c.q('ALTER TABLE gre_externa_habilitaciones DISABLE TRIGGER trg_gre_externa_habilitacion_guard')
        try:
            c.q("UPDATE gre_externa_habilitaciones SET revocada_en=now(), revocada_por='prueba', revocacion_motivo='Simula ausencia de habilitacion vigente' WHERE revocada_en IS NULL")
        finally:
            c.q('ALTER TABLE gre_externa_habilitaciones ENABLE TRIGGER trg_gre_externa_habilitacion_guard')
        r = hr.post(E, cuerpo(24)); s3 = stock(); r2 = salida(h, g6)
        check('emisor_ambiguo_bloquea_registro_y_salida', r.status_code == 409 and r2.status_code == 409 and stock() == s3, (r.status_code, r.text[:120]))
        r = habilitar('g2b.jefe'); ctx['hid_vigente'] = int(json.loads(r.stdout.strip().splitlines()[-1])['habilitacion_id'])
        check('nueva_habilitacion_resuelve_emisor', hr.post(E, cuerpo(25)).status_code == 201)
        g5 = verificada(27); reiniciar(ensayo=False)
        check('sin_modo_ensayo_no_se_aprueba_ni_sale', hj.post(f'{E}/{g5}/aprobar-salida').status_code == 409)
        reiniciar(ensayo=True)

    def reiniciar(ensayo=True):
        global h, hr, hj, hc, hq
        c.parar(); c.entorno = (lambda **k: base_entorno(KARDEX_GRE_EXTERNA_ENSAYO='1', KARDEX_GRE_EXTERNA_MAX_MB='1', **k)) if ensayo else (lambda **k: base_entorno(KARDEX_GRE_EXTERNA_MAX_MB='1', **k)); c.arrancar()
        h = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt'))
        for k in U: U[k]['h'] = a9.entrar(c.api, f'g2b.{k}', clave)
        hr, hj, hc, hq = U['registra']['h'], U['jefe']['h'], U['conta']['h'], U['consulta']['h']

    BAJA_PDF = b'%PDF-1.4\nCONSTANCIA SINTETICA DE BAJA EN SOL\n%%EOF\n'; NC_PDF = b'%PDF-1.4\nCOMUNICACION SINTETICA DE NO CONFORMIDAD\n%%EOF\n'; REG_PDF = b'%PDF-1.4\nSUSTENTO SINTETICO DE REGULARIZACION\n%%EOF\n'
    def baja(s, g, motivo='ANTES_INICIO_TRASLADO', fecha=None, doc=BAJA_PDF):
        return s.multipart(f'{E}/{g}/baja', dict(motivo_codigo=motivo, fecha_evento=fecha or hoy, motivo='Baja sintética registrada tras efectuarse en SOL', responsable_externo='Usuario SOL sintético'), doc)
    def nc(s, g, alcance='PARCIAL', campos='BIENES'):
        return s.multipart(f'{E}/{g}/no-conformidad', dict(alcance=alcance, campos=campos, fecha_evento=hoy, motivo='El destinatario objetó datos de la guía', responsable_externo='Destinatario sintético'), NC_PDF)
    def regularizar(s, g, tipo, ref=None, doc=REG_PDF):
        return s.multipart(f'{E}/{g}/regularizacion', dict(tipo=tipo, motivo='Regularización sintética trazable del evento', **({'referencia_id': ref} if ref else {})), doc)
    evento = lambda g, tipo: c.q(f"SELECT situacion_stock||'|'||coalesce(movimiento_id::text,'')||'|'||coalesce(operacion_pendiente_id::text,'') FROM gre_externa_eventos WHERE gre_externa_id={g} AND tipo='{tipo}'")

    def brecha1_baja_no_conformidad():
        g = verificada(30); s0 = stock(); r = baja(hr, g)
        check('baja_antes_traslado_sin_salida', r.status_code == 200 and r.json()['situacion_fiscal'] == 'DADA_DE_BAJA' and not r.json()['pendiente_regularizacion'] and stock() == s0 and evento(g, 'BAJA').startswith('SIN_SALIDA'), (r.status_code, r.text[:200]))
        check('baja_duplicada_409', baja(hr, g).status_code == 409)
        check('baja_no_se_aprueba_ni_sale', hj.post(f'{E}/{g}/aprobar-salida').status_code == 409 and salida(h, g).status_code == 409 and stock() == s0)
        try:
            c.q(f"UPDATE gre_externas SET situacion_fiscal='VIGENTE' WHERE id={g}"); irreversible = False
        except (RuntimeError, subprocess.CalledProcessError) as e:
            irreversible = 'GRE_EXTERNA_BAJA_IRREVERSIBLE' in (str(e) + str(getattr(e, 'stderr', '')))
        check('baja_irreversible_en_bd', irreversible)
        g1 = verificada(34)
        check('baja_motivo_invalido_422', baja(hr, g1, motivo='OTRO').status_code == 422)
        check('baja_fecha_futura_422', baja(hr, g1, fecha='2099-01-01').status_code == 422)
        check('baja_consulta_403', baja(hq, g1).status_code == 403)
        # Salida en cola por inventario abierto: la baja cancela la operación pendiente; el cierre no la aplica.
        g2 = verificada(31); data(hj.post(f'{E}/{g2}/aprobar-salida'))
        inv = data(h.post('/api/inventarios-fisicos', dict(almacen_codigo=principal, fecha_ajuste=hoy, responsable_nombre='Responsable sintético')))['id']; data(h.post(f'/api/inventarios-fisicos/{inv}/iniciar'))
        s1 = stock(); r = salida(h, g2); op = c.q(f'SELECT operacion_pendiente_id FROM entrega_operaciones WHERE gre_externa_id={g2}')
        check('salida_en_cola_no_mueve_stock', r.status_code in (200, 201, 202) and op.isdigit() and c.q(f'SELECT estado FROM operaciones_pendientes_inventario WHERE id={op}') == 'PENDIENTE' and stock() == s1, (r.status_code, r.text[:160], op))
        r = baja(hr, g2); ctx['g_cola'] = g2
        check('baja_cancela_salida_en_cola', r.status_code == 200 and c.q(f'SELECT estado FROM operaciones_pendientes_inventario WHERE id={op}') == 'CANCELADO' and evento(g2, 'BAJA').startswith('SALIDA_EN_COLA_CANCELADA') and stock() == s1, (r.status_code, r.text[:160]))
        det = data(h.get(f'/api/inventarios-fisicos/{inv}'))['detalles']
        data(h.put(f'/api/inventarios-fisicos/{inv}/conteos', dict(detalles=[dict(detalle_id=d['id'], conteo_fisico=d['stock_sistema']) for d in det])))
        data(h.post(f'/api/inventarios-fisicos/{inv}/analizar')); data(h.post(f'/api/inventarios-fisicos/{inv}/cerrar', dict(fecha=hoy)))
        check('cierre_inventario_no_aplica_cola_cancelada', c.q(f'SELECT estado FROM inventarios_fisicos WHERE id={inv}') == 'CERRADO' and stock() == s1 and c.q(f'SELECT movimiento_id IS NULL FROM gre_externas WHERE id={g2}') == 't' and c.q(f'SELECT estado FROM operaciones_pendientes_inventario WHERE id={op}') == 'CANCELADO')
        # Cambio de destinatario con salida registrada: la salida se conserva, sin restitución; se exige regularización trazable y segregada.
        g3 = verificada(32); data(hj.post(f'{E}/{g3}/aprobar-salida')); s2 = stock(); data(salida(h, g3)); mov = c.q(f'SELECT movimiento_id FROM gre_externas WHERE id={g3}')
        r = baja(h, g3, motivo='CAMBIO_DESTINATARIO')
        check('baja_con_salida_conserva_salida_sin_restituir', r.status_code == 200 and r.json()['pendiente_regularizacion'] and stock() == s2 - 1 and c.q(f'SELECT estado FROM movimientos WHERE id={mov}') == 'CONFIRMADO' and evento(g3, 'BAJA').startswith('SALIDA_REGISTRADA'), (r.status_code, r.text[:160]))
        check('regularizacion_por_quien_registro_baja_403', regularizar(h, g3, 'DOCUMENTADA').status_code == 403)
        check('regularizacion_sin_permiso_403', regularizar(hr, g3, 'DOCUMENTADA').status_code == 403)
        compra = c.q("SELECT id FROM movimientos WHERE tipo='COMPRA' ORDER BY id LIMIT 1")
        check('regularizacion_referencia_invalida_422', regularizar(hc, g3, 'DEVOLUCION', compra).status_code == 422)
        dev = data(h.post('/api/devoluciones', dict(fecha=hoy, proyecto_id=proyecto, tipo_documento='GUIA', numero_documento='DEV-G2B-32', observacion='Retorno por cambio de destinatario', detalles=[dict(producto_id=prod['id'], cantidad=1)])))
        dev_id = dev.get('movimiento_id') or dev.get('id')
        r = regularizar(hc, g3, 'DEVOLUCION', dev_id)
        check('regularizacion_con_devolucion_trazable', r.status_code == 200 and not r.json()['pendiente_regularizacion'] and stock() == s2 and c.q(f"SELECT referencia_tipo||'|'||referencia_id FROM gre_externa_eventos WHERE gre_externa_id={g3} AND tipo='REGULARIZACION'") == f'DEVOLUCION|{dev_id}', (r.status_code, r.text[:160]))
        check('regularizacion_duplicada_409', regularizar(hc, g3, 'DOCUMENTADA').status_code == 409)
        # No conformidad: distinta de la baja; bloquea salidas; se regulariza con otra GRE o con tratamiento documentado.
        g4 = verificada(33)
        check('nc_total_con_campos_422', nc(hr, g4, 'TOTAL', 'BIENES').status_code == 422)
        check('nc_parcial_sin_campos_422', nc(hr, g4, 'PARCIAL', '').status_code == 422)
        check('nc_campo_desconocido_422', nc(hr, g4, 'PARCIAL', 'PRECIO').status_code == 422)
        r = nc(hr, g4, 'PARCIAL', 'BIENES,REMITENTE')
        check('nc_registrada_no_es_baja', r.status_code == 200 and r.json()['situacion_fiscal'] == 'VIGENTE' and r.json()['pendiente_regularizacion'], (r.status_code, r.text[:160]))
        check('nc_duplicada_409', nc(hr, g4).status_code == 409)
        check('nc_bloquea_aprobacion', hj.post(f'{E}/{g4}/aprobar-salida').status_code == 409)
        r = regularizar(hc, g4, 'NUEVA_GRE', ctx['g_coincide'])
        check('nc_regularizada_con_nueva_gre', r.status_code == 200 and not r.json()['pendiente_regularizacion'])
        check('nc_regularizada_sigue_sin_sustentar_salida', hj.post(f'{E}/{g4}/aprobar-salida').status_code == 409)
        g5 = verificada(35); data(hj.post(f'{E}/{g5}/aprobar-salida')); s3 = stock(); data(salida(h, g5))
        r = nc(hr, g5, 'TOTAL', '')
        check('nc_tras_salida_sin_restitucion', r.status_code == 200 and stock() == s3 - 1 and evento(g5, 'NO_CONFORMIDAD').startswith('SALIDA_REGISTRADA'))
        check('regularizacion_documentada_no_referencia_422', regularizar(hc, g5, 'DOCUMENTADA', ctx['g_coincide']).status_code == 422)
        check('regularizacion_documentada', regularizar(hc, g5, 'DOCUMENTADA').status_code == 200)
        try:
            c.q('UPDATE gre_externa_eventos SET motivo=motivo WHERE id=(SELECT min(id) FROM gre_externa_eventos)'); fijo = False
        except (RuntimeError, subprocess.CalledProcessError) as e:
            fijo = 'GRE_EXTERNA_HISTORIAL_INMUTABLE' in (str(e) + str(getattr(e, 'stderr', '')))
        check('eventos_solo_insercion_en_bd', fijo)
        check('eventos_auditados', all(int(c.q(f"SELECT count(*) FROM auditoria WHERE accion='{a}'")) >= 1 for a in ('REGISTRAR_BAJA_GRE_EXTERNA', 'REGISTRAR_NO_CONFORMIDAD_GRE_EXTERNA', 'REGULARIZAR_GRE_EXTERNA', 'APROBAR_SALIDA_GRE_EXTERNA')))
        ctx.update(g_baja=g, g_nc=g4)

    def aislamiento_e_integridad():
        g = ctx['g_coincide']
        check('token_de_b_rechazado_en_a', a9.H(c.api, hb.token).get(f'{E}/{g}/historial').status_code == 401)
        check('token_de_a_rechazado_en_b', a9.H(cb.api, h.token).get(E).status_code == 401)
        r = hb.post(E, dict(ruc_emisor=cb.cfg['organizacion']['ruc'], serie='EG02', correlativo=1, fecha_emision=hoy, fecha_traslado=hoy, proyecto_id=data(hb.get('/api/proyectos'))[0]['id'], detalles=[dict(producto_id=1, cantidad=1)]))
        check('b_con_gre_integrada_no_usa_camino_externo', r.status_code == 409)
        check('b_sin_filas_gre_externa', all(cb.q(f'SELECT count(*) FROM {t}') == '0' for t in ('gre_externas', 'gre_externa_documentos', 'gre_externa_eventos', 'gre_externa_habilitaciones')))
        check('documentos_y_eventos_del_tenant_de_su_gre', c.q('SELECT count(*) FROM gre_externa_documentos d JOIN gre_externas g ON g.id=d.gre_externa_id WHERE d.tenant_id<>g.tenant_id') == '0' and c.q('SELECT count(*) FROM gre_externa_eventos e JOIN gre_externas g ON g.id=e.gre_externa_id WHERE e.tenant_id<>g.tenant_id') == '0')
        check('stock_concilia_con_lotes', c.q('SELECT count(*) FROM stock_almacen s WHERE s.cantidad <> coalesce((SELECT sum(l.cantidad_disponible) FROM lotes l WHERE l.almacen_id=s.almacen_id AND l.producto_id=s.producto_id),0)') == '0')
        check('cola_cancelada_no_figura_como_salida_registrada', not next(x for x in data(h.get(E)) if x['id'] == ctx['g_cola'])['salida_registrada'])
        check('salidas_gre_unicas_y_vinculadas', c.q('SELECT count(*) FROM gre_externas g JOIN entrega_operaciones o ON o.gre_externa_id=g.id WHERE g.movimiento_id IS DISTINCT FROM o.movimiento_id AND o.movimiento_id IS NOT NULL') == '0')
        check('despacho_real_bloqueado', c.q("SELECT count(*) FROM entrega_operaciones WHERE modo_documental='GRE_EXTERNA'") == '0' and c.q("SELECT count(*) FROM gre_externa_habilitaciones WHERE modo='REAL'") == '0')

    def interfaz():
        spec2 = importlib.util.spec_from_file_location('g2b_cdp', 'D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py'); cdp = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(cdp)
        cfg = X / 'vite.g2b.mjs'; cfg.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:" + str(PUERTO_UI) + ",strictPort:true,proxy:{'/api':'http://127.0.0.1:" + str(c.api) + "'}}};", encoding='utf-8')
        log = (X / 'VITE.log').open('w'); proc = subprocess.Popen(['node', str(BASE / 'frontend/node_modules/vite/bin/vite.js'), 'preview', '--config', str(cfg)], cwd=BASE / 'frontend', stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        Uu = f'http://127.0.0.1:{PUERTO_UI}'
        campo = lambda t, scope='document': f"[...{scope}.querySelectorAll('label.erp-field')].find(e=>e.querySelector('.erp-field-label')?.innerText.trim().startsWith({json.dumps(t)}))?.querySelector('input,select,textarea')"
        g_ui = verificada(41); xml_ui = X / 'gre-ui.xml'; xml_ui.write_bytes(xml(40))
        for nombre, contenido in (('baja-ui.pdf', BAJA_PDF),): (X / nombre).write_bytes(contenido)
        async def archivo(p, finder, ruta):
            r = await p.send('Runtime.evaluate', dict(expression=finder, returnByValue=False)); await p.send('DOM.setFileInputFiles', dict(files=[str(ruta)], objectId=r['result']['objectId']))
        async def entrar(p, u, pw):
            await p.goto(Uu + '/login'); await p.eval('localStorage.clear();sessionStorage.clear()'); await p.goto(Uu + '/login'); await p.wait("!!document.querySelector('#login-username')", timeout=20)
            await p.type("document.querySelector('#login-username')", u); await p.type("document.querySelector('#login-password')", pw); await p.click("document.querySelector('button[type=submit]')"); await p.wait("location.pathname!='/login'", timeout=20)
        texto = lambda p, t, timeout=20: p.wait(f'document.body.innerText.includes({json.dumps(t)})', timeout=timeout)
        async def correr():
            b = None
            for _ in range(3):
                b = cdp.Browser(X / 'descargas')
                try: await b.start(); break
                except PermissionError:
                    try: b.proc.kill()
                    except Exception: pass
                    b = None; await asyncio.sleep(1)
            p = await b.new_page(); await p.viewport(1440, 900, False)
            try:
                await entrar(p, 'g2b.registra', clave); await p.goto(Uu + '/almacen/gre-externas'); await p.wait('!!' + boton('Registrar GRE'), timeout=25)
                await p.wait("document.body.innerText.includes('Empresa emisora') && !document.body.innerText.includes('Cargando guías')", timeout=30)
                await p.eval('window.scrollTo(0,0)'); await p.screenshot(X / 'ui-banner-1440.png')
                check('ui_banner_empresa_emisora_y_habilitacion', await p.eval(f"document.body.innerText.includes('RUC {ruc}') && document.body.innerText.includes('Vigente')"))
                await p.click(boton('Registrar GRE')); await p.wait('!!' + campo('Serie'))
                for t, v in (('Serie', 'EG02'), ('Número', '40'), ('Cantidad', '1'), ('Descripción del motivo', 'Traslado a obra propia'), ('Documento del destinatario', ruc), ('Nombre o razón social del destinatario', c.cfg['organizacion']['razon_social']),
                             ('Ubigeo de partida', '150101'), ('Dirección de partida', 'Almacén central sintético'), ('Ubigeo de llegada', '150132'), ('Dirección de llegada', 'Obra sintética Gate 2B'), ('Peso bruto total', '12.500'),
                             ('Placa del vehículo', 'ABC123'), ('Documento del conductor', '45678912'), ('Nombre del conductor', 'Conductor Sintético'), ('Licencia del conductor', 'Q45678912')):
                    await p.type(campo(t), v)
                await p.wait(campo('Proyecto') + '.options.length>1&&' + campo('Producto') + '.options.length>1', timeout=20)
                await p.select(campo('Proyecto'), str(proyecto)); await p.select(campo('Producto'), str(prod['id']))
                check('ui_formulario_traslado_sin_desborde_1440', not (await p.overflow())['over']); await p.screenshot(X / 'ui-registro-traslado-1440.png')
                await p.click(boton('Guardar GRE')); await texto(p, 'GRE registrada')
                gid = int(c.q("SELECT id FROM gre_externas WHERE serie='EG02' AND correlativo=40"))
                check('ui_registro_con_datos_traslado', c.q(f'SELECT datos_traslado_version||modalidad_traslado||vehiculo_placa FROM gre_externas WHERE id={gid}') == '102ABC123')
                fila = "[...document.querySelectorAll('tr')].find(e=>e.innerText.includes('EG02-40'))"
                await p.wait('!!' + fila, timeout=20); await archivo(p, f'{fila}.querySelector("input[type=file]")', xml_ui)
                await texto(p, 'revisa el cotejo en el detalle'); await texto(p, 'Coincide')
                check('ui_xml_cotejo_coincide_visible', await p.eval("document.body.innerText.includes('Cotejo local (no oficial)')") and c.q(f"SELECT cotejo->>'resultado' FROM gre_externa_documentos WHERE gre_externa_id={gid}") == 'COINCIDE')
                for w in (1440, 375):
                    await p.viewport(w, 900 if w == 1440 else 812, w == 375); await p.screenshot(X / f'ui-detalle-cotejo-{w}.png'); check(f'ui_detalle_sin_desborde_{w}', not (await p.overflow())['over'])
                await p.viewport(1440, 900, False)
                await p.click(boton('Registrar baja')); await p.wait('!!' + campo('Quién efectuó la baja en SOL'))
                await p.type(campo('Quién efectuó la baja en SOL'), 'Usuario SOL sintético'); await p.type(campo('Detalle'), 'Baja efectuada en SOL antes del traslado')
                await archivo(p, campo('Documento de respaldo'), X / 'baja-ui.pdf'); await p.screenshot(X / 'ui-baja-1440.png')
                await p.click(boton('Registrar')); await texto(p, 'Evento registrado')
                check('ui_baja_registrada', c.q(f'SELECT situacion_fiscal FROM gre_externas WHERE id={gid}') == 'DADA_DE_BAJA' and await p.eval("document.body.innerText.includes('Dada de baja')"))
                await entrar(p, 'g2b.jefe', clave); await p.goto(Uu + '/almacen/gre-externas')
                fila2 = f"[...document.querySelectorAll('tr')].find(e=>e.innerText.includes('EG02-41'))"
                await p.wait(f'!!{fila2}&&[...{fila2}.querySelectorAll("button")].some(b=>b.innerText.trim()==="Aprobar salida")', timeout=25)
                await p.viewport(375, 812, True); await p.click(f'[...{fila2}.querySelectorAll("button")].find(b=>b.innerText.trim()==="Aprobar salida")')
                for _ in range(80):
                    if c.q(f'SELECT salida_aprobada_por_id FROM gre_externas WHERE id={g_ui}') == str(U['jefe']['id']): break
                    await asyncio.sleep(.25)
                await texto(p, 'Salida aprobada. La ejecuta otra persona')
                check('ui_movil_responsable_aprueba_salida', c.q(f'SELECT salida_aprobada_por_id FROM gre_externas WHERE id={g_ui}') == str(U['jefe']['id']))
                await p.screenshot(X / 'ui-aprobacion-375.png'); check('ui_movil_sin_desborde_375', not (await p.overflow())['over'])
                check('ui_sin_excepciones_ni_5xx', not p.exceptions and all(s < 500 for s, _ in p.responses), (p.exceptions[:3], [x for x in p.responses if x[0] >= 500][:3]))
            except BaseException as e:
                (X / 'UI_ERROR.json').write_text(json.dumps(dict(error=repr(e)[:600], texto=(await p.eval('document.body.innerText'))[:3000]), ensure_ascii=False, indent=1), encoding='utf-8'); await p.screenshot(X / 'ui-error.png'); raise
            finally:
                await b.close()
        try:
            for _ in range(80):
                try:
                    with urllib.request.urlopen(Uu, timeout=1): break
                except OSError: time.sleep(.25)
            asyncio.run(correr())
        finally:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True); proc.wait(timeout=20); log.close()

    def respaldo_y_restauracion():
        BASH = 'C:/Program Files/Git/bin/bash.exe'; PGB = 'C:/Program Files/PostgreSQL/18/bin'; trabajo = X / 'respaldo'; trabajo.mkdir(exist_ok=True)
        msys = lambda q: '/' + Path(q).resolve().as_posix()[0].lower() + Path(q).resolve().as_posix()[2:]  # gpg/tar de Git Bash solo entienden /d/...
        gnupg = trabajo / 'gnupg'; shutil.rmtree(gnupg, ignore_errors=True); gnupg.mkdir()
        base_env = dict(os.environ, GNUPGHOME=msys(gnupg), PGHOST='127.0.0.1', PGPORT=str(c.pg), PGUSER='postgres', PGPASSWORD=c.leer('su.txt'), PG_DUMP=f'{PGB}/pg_dump.exe', PG_RESTORE=f'{PGB}/pg_restore.exe', PSQL=f'{PGB}/psql.exe', PYTHON=PY)
        try:
            r = subprocess.run(['gpg', '--batch', '--passphrase', '', '--quick-gen-key', 'Kardex G2B sintetico <g2b@example.invalid>', 'default', 'default', 'never'], env=base_env, capture_output=True, text=True, timeout=120)
            fpr = next(l.split(':')[9] for l in subprocess.run(['gpg', '--batch', '--with-colons', '--list-keys'], env=base_env, capture_output=True, text=True).stdout.splitlines() if l.startswith('fpr'))
            orig = subprocess.run([PY, 'scripts/verificar_adjuntos.py', '--salida', str(trabajo / 'ADJUNTOS_ORIGEN.json')], cwd=str(BACK), env=dict(c.entorno(), DATABASE_URL=url), capture_output=True, text=True, encoding='utf-8')
            informe0 = json.loads((trabajo / 'ADJUNTOS_ORIGEN.json').read_text(encoding='utf-8'))
            check('adjuntos_origen_integros', orig.returncode == 0 and informe0['resultado'] == 'PASS' and informe0['tablas']['gre_externa_documentos.ruta']['registros'] >= 20, (orig.stdout[-200:], orig.stderr[-200:]))
            env_b = dict(base_env, KARDEX_DB=c.db, KARDEX_BACKUP_DIR=msys(trabajo / 'copias'), KARDEX_STORAGE_ROOT=msys(c.raiz / 'storage'), KARDEX_BACKUP_RECIPIENT=fpr)
            r = subprocess.run([BASH, str(BASE / 'deploy/scripts/backup.sh')], env=env_b, capture_output=True, text=True, encoding='utf-8', timeout=600)
            (trabajo / 'BACKUP.log').write_text(r.stdout + r.stderr, encoding='utf-8'); copia = next((l.split(' ', 1)[1] for l in r.stdout.splitlines() if l.startswith('BACKUP_OK')), None)
            nativa = lambda q: q[1].upper() + ':' + q[2:] if q and q.startswith('/') and q[2:3] == '/' else q
            check('backup_oficial_bd_y_storage_cifrado', r.returncode == 0 and copia and Path(nativa(copia)).stat().st_size > 0, r.stderr[-300:])
            destino = msys(trabajo / 'storage-restaurado'); nueva = 'kardex_g2b_restaurada'
            r = subprocess.run([BASH, str(BASE / 'deploy/scripts/restore.sh'), copia, nueva, destino], env=base_env, capture_output=True, text=True, encoding='utf-8', timeout=600)
            (trabajo / 'RESTORE.log').write_text(r.stdout + r.stderr, encoding='utf-8')
            check('restore_oficial_en_base_nueva', r.returncode == 0 and 'RESTORE_OK' in r.stdout, r.stderr[-300:])
            raiz_rest = trabajo / 'storage-restaurado' / 'storage'; url_rest = url.rsplit('/', 1)[0] + '/' + nueva
            res = subprocess.run([PY, 'scripts/verificar_adjuntos.py', '--salida', str(trabajo / 'ADJUNTOS_RESTAURADO.json')], cwd=str(BACK), env=dict(c.entorno(), DATABASE_URL=url_rest, KARDEX_STORAGE_ROOT=str(raiz_rest)), capture_output=True, text=True, encoding='utf-8')
            informe = json.loads((trabajo / 'ADJUNTOS_RESTAURADO.json').read_text(encoding='utf-8'))
            check('restauracion_sin_referencias_rotas_y_hashes_iguales', res.returncode == 0 and informe['resultado'] == 'PASS' and informe['tablas'] == informe0['tablas'] and informe['referenciados'] == informe0['referenciados'], (res.stdout[-200:], informe.get('problemas', [])[:3]))
            check('restore_rechaza_base_existente', subprocess.run([BASH, str(BASE / 'deploy/scripts/restore.sh'), copia, nueva, msys(trabajo / 'otro')], env=base_env, capture_output=True, text=True).returncode == 3)
            check('restore_rechaza_storage_existente', subprocess.run([BASH, str(BASE / 'deploy/scripts/restore.sh'), copia, 'kardex_g2b_otra', destino], env=base_env, capture_output=True, text=True).returncode == 3)
            prog = ("import os,sys;sys.path.insert(0,'.');from datetime import date;from sqlalchemy import create_engine,select;from sqlalchemy.orm import Session;"
                    "from app.models.gre_externa import GreExternaHabilitacion as Hb;from app.services.gre_externa_habilitacion import motivo_invalidez;"
                    "e=create_engine(os.environ['DATABASE_URL']);s=Session(e);print(','.join(sorted({str(motivo_invalidez(s,x,date.today())) for x in s.scalars(select(Hb))})))")
            mot = subprocess.run([PY, '-c', prog], cwd=str(BACK), env=dict(c.entorno(), DATABASE_URL=url_rest), capture_output=True, text=True, encoding='utf-8').stdout.strip()
            check('copia_restaurada_no_hereda_habilitacion', 'None' not in mot.split(',') and 'ENTORNO_DISTINTO' in mot, mot)
            doc = informe0 and json.loads((trabajo / 'ADJUNTOS_RESTAURADO.json').read_text(encoding='utf-8'))
            rel = c.q('SELECT ruta FROM gre_externa_documentos ORDER BY id LIMIT 1'); rel2 = c.q('SELECT ruta FROM gre_externa_documentos ORDER BY id DESC LIMIT 1')
            (raiz_rest / rel).unlink(); (raiz_rest / rel2).write_bytes((raiz_rest / rel2).read_bytes() + b'alterado')
            res = subprocess.run([PY, 'scripts/verificar_adjuntos.py', '--salida', str(trabajo / 'ADJUNTOS_NEGATIVO.json')], cwd=str(BACK), env=dict(c.entorno(), DATABASE_URL=url_rest, KARDEX_STORAGE_ROOT=str(raiz_rest)), capture_output=True, text=True, encoding='utf-8')
            neg = json.loads((trabajo / 'ADJUNTOS_NEGATIVO.json').read_text(encoding='utf-8')); problemas = {x['problema'] for x in neg['problemas']}
            check('verificador_detecta_ausente_y_alterado', res.returncode == 1 and {'ARCHIVO_AUSENTE', 'HASH_DISTINTO'} <= problemas, problemas)
            m.q('a', f'DROP DATABASE IF EXISTS {nueva} WITH (FORCE)', 'postgres')
        finally:
            for d in ('storage-restaurado', 'copias', 'gnupg'):
                shutil.rmtree(trabajo / d, ignore_errors=True)

    etapa('brecha2_datos_traslado', brecha2_datos_traslado)
    etapa('brecha3_documentos_cotejo', brecha3_documentos)
    etapa('brecha4_autorizacion_empresarial', brecha4_autorizacion)
    etapa('brecha1_baja_no_conformidad', brecha1_baja_no_conformidad)
    etapa('aislamiento_e_integridad', aislamiento_e_integridad)
    etapa('interfaz', interfaz)
    etapa('brecha5_respaldo_restauracion', respaldo_y_restauracion)
    guardar()
except BaseException as e:
    R['error'] = repr(e)[:600]; R['traza'] = traceback.format_exc()[-2000:]
finally:
    (X / 'CONTEXTO.json').write_text(json.dumps({k: v for k, v in R['ids'].items()}, default=str), encoding='utf-8')
    if '--conservar' not in sys.argv:
        for cli in (c, cb):
            try:
                if cli: cli.parar()
            except Exception: pass
        for n in ('a', 'b'):
            try: R.setdefault('limpieza', {})[n] = m.detener_y_borrar(n)
            except BaseException as e: R.setdefault('limpieza', {})[n] = 'FALLO ' + repr(e)[:200]
    guardar(); print('GATE2B', R.get('PASS'), R.get('FAIL'), R.get('etapas'), R.get('limpieza'), flush=True)
