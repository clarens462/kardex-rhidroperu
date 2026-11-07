"""Certificación V10, recorridos por interfaz pendientes del Gate 1 sobre una instalación E8 nueva de la empresa B (sin portal de proveedores).
Compras: requerimiento → envío → cotización + archivo → revisión → aprobación → orden → aprobación/envío/aceptación (375 px) → pago con comprobante.
GRE externa: registro por formulario, validaciones, documento, solicitud, verificación por otra persona, permisos y ausencia de salida real.
API/PostgreSQL solo para preparar maestros sintéticos (proveedor, producto, usuarios, contrato de módulo por el CLI del operador) y verificar invariantes.
Ejecutar con certificacion_redirigir_v10.py y CERT_V10_OUT."""
import asyncio, importlib.util, json, os, secrets, subprocess, sys, time, traceback, urllib.request
from decimal import Decimal
from pathlib import Path

BASE = Path('D:/KardexIntegracionV10'); H = BASE / '.kardex-ai/tools/v10_consolidacion'; CERT = Path(os.environ['CERT_V10_OUT']); X = CERT / 'ui-final'; X.mkdir(parents=True, exist_ok=True)
driver = H / 'instalacion_limpia_v10.py'; sys.argv = [str(driver), 'certificacion-ui-final']
spec = importlib.util.spec_from_file_location('cert_ui', driver); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.ENV0['KARDEX_CABEZA'] = 'e8f9a0b1c2d3'; os.environ.update(m.ENV0)
ns = {'__name__': 'cert_ui_adapter'}; exec(compile((m.H / 'ab_v10.py').read_text(encoding='utf-8').split('accion = sys.argv[1]')[0], str(m.H / 'ab_v10.py'), 'exec'), ns); a9 = ns['a9']
from certificacion_circuitos_v10 import boton, PUERTO_UI
R = dict(head=subprocess.check_output(['git', '-C', str(BASE), 'rev-parse', 'HEAD'], text=True).strip(), checks=[], ids={}, circuitos={})
def check(name, value, detail=None):
    R['checks'].append(dict(name=name, passed=bool(value), **({'detail': str(detail)[:400]} if detail is not None and not value else {}))); print('PASS' if value else 'FAIL', name, flush=True)
def guardar():
    R.update(PASS=sum(x['passed'] for x in R['checks']), FAIL=sum(not x['passed'] for x in R['checks'])); (X / 'CERT_UI_FINAL.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
def data(r): assert r.status_code in (200, 201), (r.status_code, r.text[:400]); return r.json()
def campo(t, scope='document'): return f"[...{scope}.querySelectorAll('label.erp-field')].find(e=>e.querySelector('.erp-field-label')?.innerText.trim().startsWith({json.dumps(t)}))?.querySelector('input,select,textarea')"
DLG = "document.querySelector('dialog[open]')"
for nombre, contenido in (('cotizacion.pdf', b'%PDF-1.4\nCOTIZACION SINTETICA CERTIFICACION V10\n%%EOF'), ('comprobante.pdf', b'%PDF-1.4\nCOMPROBANTE SINTETICO DE PAGO\n%%EOF'), ('guia.pdf', b'%PDF-1.4\nGUIA EXTERNA SINTETICA\n%%EOF'), ('constancia.pdf', b'%PDF-1.4\nCONSTANCIA DE CONSULTA SINTETICA\n%%EOF')):
    (X / nombre).write_bytes(contenido)

c = None; proc = None
try:
    assert not m.raiz('b').exists() and not m.abierto(55482) and not m.abierto(8042), 'DISPOSABLE_BUSY'
    assert m.instalar('b'), 'INSTALLATION_FAILED'
    c = a9.Cliente('b'); c.arrancar(); h = a9.entrar(c.api, c.cfg['administrador']['usuario'], c.leer('admin.txt'))
    check('instalacion_b_e8', c.q('SELECT version_num FROM alembic_version') == 'e8f9a0b1c2d3')
    # Preparación de maestros sintéticos (no son los pasos de negocio certificados).
    prefijo = '20995' + str(int(time.time()) % 100000).zfill(5); ruc = next(prefijo + str(i) for i in range(10) if c.q(f"SELECT kardex_ruc_valido('{prefijo}{i}')") == 't')
    prov = data(h.post('/api/compras/catalogos/proveedores', dict(razon_social='Proveedor UI certificación V10', ruc=ruc)))
    prod = data(h.post('/api/compras/catalogos/productos', dict(codigo='UI-COMPRA-01', descripcion='Material sintético compra por interfaz', unidad='UND')))
    proyecto = data(h.get('/api/proyectos'))[0]; org = int(c.q('SELECT min(id) FROM areas_organizacionales')); clave = secrets.token_urlsafe(18); usuarios = {}
    for rol in ('CONTABILIDAD', 'CONSULTA', 'ALMACEN'):
        u = data(h.post('/api/usuarios', dict(username=f'cert.{rol.lower()}', nombre=f'Certificación {rol}', password=clave, rol=rol, area_organizacional_id=org)))
        data(h.put(f"/api/proyectos/{proyecto['id']}/usuarios/{u['id']}", dict(activo=True))); usuarios[rol] = u
    R['ids'].update(proveedor=prov['id'], producto=prod['id'], proyecto=proyecto['id'], usuarios={k: v['id'] for k, v in usuarios.items()})
    stock = lambda: Decimal(c.q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={prod['id']}"))

    spec2 = importlib.util.spec_from_file_location('cert_cdp', 'D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py'); cdp = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(cdp)
    cfg = X / 'vite.ui.mjs'; cfg.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:" + str(PUERTO_UI) + ",strictPort:true,proxy:{'/api':'http://127.0.0.1:" + str(c.api) + "'}}};", encoding='utf-8')
    log = (X / 'VITE.log').open('w'); proc = subprocess.Popen(['node', str(BASE / 'frontend/node_modules/vite/bin/vite.js'), 'preview', '--config', str(cfg)], cwd=BASE / 'frontend', stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    (X / 'FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid, port=PUERTO_UI, dist=str(BASE / 'frontend/dist'), head=R['head'])), encoding='utf-8')
    U = f'http://127.0.0.1:{PUERTO_UI}'
    for _ in range(80):
        try:
            with urllib.request.urlopen(U, timeout=1): break
        except OSError: time.sleep(.25)

    async def archivo(p, finder, ruta):
        r = await p.send('Runtime.evaluate', dict(expression=finder, returnByValue=False))
        await p.send('DOM.setFileInputFiles', dict(files=[str(ruta)], objectId=r['result']['objectId']))
    async def entrar(p, usuario, pw):
        await p.goto(U + '/login'); await p.eval('localStorage.clear();sessionStorage.clear()'); await p.goto(U + '/login'); await p.wait("!!document.querySelector('#login-username')", timeout=20)
        await p.type("document.querySelector('#login-username')", usuario); await p.type("document.querySelector('#login-password')", pw)
        await p.click("document.querySelector('button[type=submit]')"); await p.wait("location.pathname!='/login'", timeout=20)
    async def captura(p, nombre, ancho=1440):
        await p.viewport(ancho, 900 if ancho == 1440 else 812, ancho == 375); await p.screenshot(X / f'{nombre}-{ancho}.png'); return not (await p.overflow())['over']
    async def texto(p, t, timeout=20): await p.wait(f"document.body.innerText.includes({json.dumps(t)})", timeout=timeout)
    async def visible_en_movil(p, finder): return await p.eval(f"(()=>{{const e={finder};if(!e)return false;e.scrollIntoView({{block:'center'}});const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=window.innerWidth+1}})()")

    async def compras(p):
        await entrar(p, c.cfg['administrador']['usuario'], c.leer('admin.txt'))
        # 1-2. Requerimiento por formulario real.
        await p.goto(U + '/almacen/compras?seccion=requerimientos'); await p.wait('!!' + boton('Nuevo requerimiento'), timeout=25); await p.click(boton('Nuevo requerimiento'))
        await p.wait(campo('Área') + '?.options.length>1', timeout=25); await p.select(campo('Área'), 'LOGISTICA')
        await p.wait(campo('Almacén') + '?.options.length>1&&!' + campo('Almacén') + '.disabled'); await p.select(campo('Almacén'), 'CD-AQP'); await p.select(campo('Proyecto'), str(proyecto['id']))
        combo = "document.querySelector('.nuevo-requerimiento-card input[role=combobox]')"
        await p.wait(f'!!{combo}&&!{combo}.closest("fieldset").disabled'); await p.click(combo); await p.type(combo, 'UI-COMPRA')
        opcion = "[...document.querySelectorAll('li[role=option]')].find(e=>e.innerText.includes('UI-COMPRA-01'))"
        await p.wait('!!' + opcion, timeout=20); await p.click(opcion)
        cant = campo('Cantidad de UI-COMPRA-01'); await p.wait('!!' + cant); await p.eval(cant + '.select()'); await p.type(cant, '10')
        check('ui_req_formulario_sin_desborde_1440', await captura(p, 'compras-01-requerimiento'))
        await p.click(boton('Revisar solicitud')); await p.wait('!!' + boton('Guardar requerimiento', DLG)); await p.click(boton('Guardar requerimiento', DLG))
        await texto(p, 'guardado. Estado: BORRADOR')
        req = json.loads(c.q("SELECT row_to_json(r)::text FROM (SELECT id, codigo, estado_actual FROM requerimientos ORDER BY id DESC LIMIT 1) r")); R['ids']['requerimiento'] = req
        det = c.q(f"SELECT cantidad FROM requerimiento_detalles WHERE requerimiento_id={req['id']}")
        check('ui_requerimiento_creado_borrador', req['estado_actual'] == 'BORRADOR' and Decimal(det) == 10, (req, det))
        await p.click(f"document.querySelector('[aria-label=\"Ver requerimiento {req['codigo']}\"]')"); await p.wait('!!' + boton('Revisar envío', DLG), timeout=20)
        await p.click(boton('Revisar envío', DLG)); await p.wait('!!' + boton('Confirmar envío', DLG)); await p.click(boton('Confirmar envío', DLG)); await texto(p, 'Envío registrado')
        check('ui_requerimiento_enviado', c.q(f"SELECT estado_actual FROM requerimientos WHERE id={req['id']}") == 'ENVIADO')
        check('ui_historial_eventos_requerimiento_visible', await p.eval(f"{DLG}.innerText.includes('Historial de eventos')||{DLG}.innerText.includes('ENVIADO')"))
        await captura(p, 'compras-02-requerimiento-enviado'); await p.click(boton('Cerrar detalle', DLG)); await p.wait(f'!{DLG}')
        # 3. Cotización por formulario, documento privado, revisión y aprobación.
        await p.goto(U + f"/almacen/compras?seccion=cotizaciones&req={req['id']}"); await p.wait('!!' + boton('Nueva cotización'), timeout=25); await p.click(boton('Nueva cotización'))
        await p.wait(campo('Proveedor') + '?.options.length>1', timeout=25); await p.select(campo('Proveedor'), str(prov['id'])); await p.type(campo('Número de cotización'), 'COT-UI-0001')
        precio = campo('Precio de Material sintético compra por interfaz'); await p.wait('!!' + precio); await p.type(precio, '12.5')
        check('ui_cotizacion_formulario_sin_desborde_1440', await captura(p, 'compras-03-cotizacion'))
        await p.click(boton('Revisar cotización')); await p.wait('!!' + boton('Registrar cotización', DLG)); await p.click(boton('Registrar cotización', DLG))
        await p.wait(f"!!{DLG}?.querySelector('input[type=file]')", timeout=25)
        cot = json.loads(c.q(f"SELECT row_to_json(r)::text FROM (SELECT id, estado, importe_total FROM cotizaciones WHERE requerimiento_id={req['id']} ORDER BY id DESC LIMIT 1) r")); R['ids']['cotizacion'] = cot
        check('ui_cotizacion_registrada_importe_servidor', cot['estado'] == 'REGISTRADA' and Decimal(str(cot['importe_total'])) == Decimal('125'), cot)
        await archivo(p, f"{DLG}.querySelector('input[type=file]')", X / 'cotizacion.pdf'); await p.wait('!' + boton('Cargar archivo', DLG) + '.disabled'); await p.click(boton('Cargar archivo', DLG)); await texto(p, 'Documento privado guardado')
        await p.click(boton('Cerrar detalle', DLG)); await p.wait(f'!{DLG}')
        await p.wait('!!' + boton('Enviar a revisión') + '&&!' + boton('Enviar a revisión') + '.disabled', timeout=20); await p.click(boton('Enviar a revisión'))
        await p.wait('!!' + boton('Enviar a revisión', DLG)); await p.click(boton('Enviar a revisión', DLG)); await texto(p, 'Cotizaciones enviadas')
        check('ui_cotizacion_en_revision_con_archivo', c.q(f"SELECT estado FROM cotizaciones WHERE id={cot['id']}") == 'PENDIENTE_REVISION')
        await p.wait("[...document.querySelectorAll('button')].some(e=>e.innerText.includes('Ver detalle'))", timeout=20)
        await p.click("[...document.querySelectorAll('.cot-list button')].find(e=>e.innerText.includes('Ver detalle'))"); await p.wait('!!' + boton('Aprobar para pago', DLG), timeout=20)
        await p.click(boton('Aprobar para pago', DLG)); await p.wait('!!' + boton('Confirmar aprobación', DLG)); await p.click(boton('Confirmar aprobación', DLG)); await texto(p, 'No se ejecutó ningún pago')
        check('ui_cotizacion_aprobada_para_pago_sin_pago', c.q(f"SELECT estado FROM cotizaciones WHERE id={cot['id']}") == 'APROBADA_PAGO' and c.q('SELECT count(*) FROM movimientos_financieros') == '0')
        await p.wait('!!' + boton('Usar para OC', DLG)); await p.click(boton('Usar para OC', DLG)); await p.wait(f'!{DLG}')
        # 4-5. Orden de compra: generar, consultar, PDF.
        await p.click("[...document.querySelectorAll('nav button')].find(e=>e.innerText.trim()==='Órdenes')"); await p.wait('!!' + boton('Nueva orden'), timeout=30); await p.click(boton('Nueva orden'))
        emp = "document.querySelector('select[aria-label=\"Empresa compradora\"]')"; await p.wait(f'!!{emp}&&{emp}.options.length>1', timeout=20)
        valor = await p.eval(f"[...{emp}.options].find(o=>o.value&&!o.disabled)?.value"); await p.select(emp, valor)
        check('ui_orden_revision_sin_desborde_1440', await captura(p, 'compras-04-orden-revision'))
        await p.click(boton('Generar orden')); await p.wait('!!' + boton('Confirmar generación', DLG)); await p.click(boton('Confirmar generación', DLG)); await texto(p, 'Orden creada')
        oc = json.loads(c.q(f"SELECT row_to_json(r)::text FROM (SELECT id, codigo, estado, subtotal, igv_monto, total FROM ordenes_compra WHERE cotizacion_id={cot['id']} ORDER BY id DESC LIMIT 1) r")); R['ids']['orden'] = oc
        check('ui_orden_borrador_importes', oc['estado'] == 'BORRADOR' and Decimal(str(oc['subtotal'])) == 125 and Decimal(str(oc['igv_monto'])) == Decimal('22.5') and Decimal(str(oc['total'])) == Decimal('147.5'), oc)
        check('ui_orden_detalle_consultable', await p.eval(f"document.body.innerText.includes({json.dumps(oc['codigo'])})&&document.body.innerText.includes('Empresa compradora')"))
        antes = set(os.listdir(X / 'descargas')) if (X / 'descargas').exists() else set()
        await p.click(boton('Descargar PDF'))
        pdf = None
        for _ in range(60):
            nuevos = [f for f in (os.listdir(X / 'descargas') if (X / 'descargas').exists() else []) if f not in antes and not f.endswith('.crdownload')]
            if nuevos: pdf = X / 'descargas' / nuevos[0]; break
            await asyncio.sleep(.25)
        check('ui_orden_pdf_descargado', pdf is not None and pdf.read_bytes()[:5] == b'%PDF-', pdf)
        # 6. Acciones de estado en móvil 375 px (aprobación, envío, aceptación interna sin portal).
        await p.viewport(375, 812, True)
        for etiqueta, estado in (('Enviar a aprobación', 'PENDIENTE_APROBACION'), ('Aprobar orden', 'APROBADA'), ('Enviar al proveedor', 'ENVIADA_PROVEEDOR'), ('Registrar aceptación del proveedor', 'ACEPTADA_PROVEEDOR')):
            await p.wait('!!' + boton(etiqueta), timeout=20); check(f'movil_boton_utilizable_{estado}', await visible_en_movil(p, boton(etiqueta)))
            await p.click(boton(etiqueta)); await p.wait('!!' + boton('Confirmar', DLG)); await p.type(campo('Comentario de auditoría', DLG), f'Certificación UI {estado}')
            await p.click(boton('Confirmar', DLG)); await texto(p, 'Estado actualizado correctamente')
            for _ in range(40):
                if c.q(f"SELECT estado FROM ordenes_compra WHERE id={oc['id']}") == estado: break
                await asyncio.sleep(.25)
            check(f'movil_orden_{estado}', c.q(f"SELECT estado FROM ordenes_compra WHERE id={oc['id']}") == estado)
        check('movil_orden_sin_desborde_375', await captura(p, 'compras-05-orden-aceptada', 375))
        # 7. Pago con comprobante (escritorio) y coherencia.
        await p.viewport(1440, 900, False)
        await p.wait('!!' + campo('N.° de operación'), timeout=20); await p.type(campo('N.° de operación'), 'OP-UI-0001'); await archivo(p, campo('Comprobante'), X / 'comprobante.pdf')
        check('ui_pago_formulario_sin_desborde_1440', await captura(p, 'compras-06-pago'))
        await p.click(boton('Registrar pago')); await texto(p, 'Pago registrado'); await asyncio.sleep(1)
        pagos = data(h.get(f"/api/ordenes-compra/{oc['id']}/pagos")); R['ids']['pagos'] = {k: pagos[k] for k in ('total_oc', 'importe_pagado', 'saldo_pendiente', 'estado_pago')}
        check('pago_importe_saldo_estado_coherentes', Decimal(str(pagos['importe_pagado'])) == Decimal('147.5') and Decimal(str(pagos['saldo_pendiente'])) == 0 and pagos['estado_pago'] == 'PAGADA' and len(pagos['pagos']) == 1, R['ids']['pagos'])
        check('pago_no_ingresa_stock', stock() == 0 and c.q("SELECT count(*) FROM movimientos WHERE tipo='COMPRA'") == '0')
        check('ui_saldo_y_estado_visibles', await p.eval("document.body.innerText.includes('PAGADA')"))
        check('ui_sin_segundo_pago_tras_pagada', not await p.eval('!!' + boton('Registrar pago')))
        await captura(p, 'compras-07-pagada')
        check('trazabilidad_auditoria_compras', int(c.q("SELECT count(*) FROM auditoria WHERE accion ILIKE '%ORDEN%' OR entidad ILIKE '%orden%'")) >= 4 and int(c.q(f"SELECT count(*) FROM requerimiento_eventos WHERE requerimiento_id={req['id']}")) >= 2)
        check('ui_compras_sin_excepciones_ni_5xx', not p.exceptions and all(s < 500 for s, _ in p.responses), (p.exceptions[:3], [x for x in p.responses if x[0] >= 500][:3]))
        # 8. Permisos por interfaz y API.
        await entrar(p, 'cert.almacen', clave); await p.goto(U + '/almacen/compras?seccion=ordenes')
        await p.wait("document.body.innerText.includes('Órdenes de compra')||document.body.innerText.includes('acceso')", timeout=25); await asyncio.sleep(2)
        if await p.eval("[...document.querySelectorAll('button')].some(e=>e.innerText.trim()==='Ver detalle')"):
            await p.click("[...document.querySelectorAll('button')].find(e=>e.innerText.trim()==='Ver detalle')"); await asyncio.sleep(2)
        check('ui_almacen_sin_aprobar_ni_pagar', not await p.eval("[...document.querySelectorAll('button')].some(e=>['Aprobar orden','Registrar pago','Registrar aceptación del proveedor'].includes(e.innerText.trim()))"))
        await captura(p, 'compras-08-almacen-sin-pago')
        ha = a9.entrar(c.api, 'cert.almacen', clave); hc = a9.entrar(c.api, 'cert.consulta', clave)
        r = ha.multipart(f"/api/ordenes-compra/{oc['id']}/pagos", dict(fecha=a9.HOY, medio_pago='TRANSFERENCIA', numero_operacion='OP-INDEBIDO', detalles_json=json.dumps([dict(cotizacion_detalle_id=1, cantidad=1)])))
        check('api_almacen_no_registra_pago', r.status_code in (403, 404), r.status_code)
        # Matriz aprobada (bootstrap_authorization_rhidroperu_core_v1): CONSULTA puede solicitar (requerimientos.crear), no aprobar ni pagar.
        check('api_consulta_solicita_segun_matriz_aprobada', hc.post('/api/requerimientos', dict(area_codigo='LOGISTICA', almacen_codigo='CD-AQP', fecha=a9.HOY, proyecto_id=proyecto['id'], detalles=[dict(producto_id=prod['id'], cantidad=1)])).status_code in (200, 201))
        check('api_consulta_no_registra_pago', hc.multipart(f"/api/ordenes-compra/{oc['id']}/pagos", dict(fecha=a9.HOY, medio_pago='TRANSFERENCIA', numero_operacion='OP-INDEBIDO-C', detalles_json=json.dumps([dict(cotizacion_detalle_id=1, cantidad=1)]))).status_code in (403, 404))
        check('api_consulta_no_aprueba_cotizacion', hc.post(f"/api/cotizaciones/{cot['id']}/aprobar-pago", {}).status_code in (403, 404, 409))

    async def gre(p):
        tenant = c.q('SELECT id FROM tenants'); url = f"postgresql+psycopg://postgres:{c.leer('su.txt')}@127.0.0.1:{c.pg}/{c.db}"
        r = subprocess.run([sys.executable, 'scripts/modulos_organizacion.py', '--tenant-id', tenant, '--modulo', 'gre', '--expected-db', c.db, '--retirar', '--operador', 'certificacion', '--motivo', 'Ensayo GRE externa sin GRE integrada'], cwd=str(a9.CAND), env=dict(c.entorno(), KARDEX_INSTALL_DATABASE_URL=url), capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL, timeout=120)
        check('operador_retira_gre_integrada', r.returncode == 0, r.stderr[-200:])
        movs0, stock0, outbox0 = c.q('SELECT count(*) FROM movimientos'), stock(), c.q('SELECT count(*) FROM gre_outbox_5e')
        await entrar(p, c.cfg['administrador']['usuario'], c.leer('admin.txt')); await p.goto(U + '/almacen/gre-externas'); await p.wait('!!' + boton('Registrar GRE'), timeout=25)
        check('ui_gre_aviso_no_equivale_cdr', await p.eval("document.body.innerText.includes('No equivale a una CDR')"))
        await p.click(boton('Registrar GRE')); await p.wait('!!' + campo('RUC emisor'))
        await p.wait(campo('Producto') + '.options.length>1&&' + campo('Proyecto') + '.options.length>1', timeout=20)
        async def llenar(ruc_e, serie, num):
            for t, v in (('RUC emisor', ruc_e), ('Serie', serie), ('Número', num), ('Cantidad', '2')):
                await p.eval(campo(t) + '.select()'); await p.type(campo(t), v)
            await p.select(campo('Proyecto'), str(proyecto['id'])); await p.select(campo('Producto'), str(prod['id']))
        await llenar(c.cfg['organizacion']['ruc'], 'E1', '1'); await p.click(boton('Guardar GRE')); await asyncio.sleep(1.5)
        check('ui_gre_validacion_serie_bloquea_envio', c.q('SELECT count(*) FROM gre_externas') == '0' and not await p.eval("document.querySelector('form').checkValidity()"))
        await llenar('20400000019', 'EG01', '1'); await p.click(boton('Guardar GRE')); await texto(p, 'Revisa la operación')
        check('ui_gre_ruc_ajeno_rechazado_servidor', c.q('SELECT count(*) FROM gre_externas') == '0')
        await llenar(c.cfg['organizacion']['ruc'], 'EG01', '501'); check('ui_gre_formulario_sin_desborde_1440', await captura(p, 'gre-01-formulario'))
        await p.click(boton('Guardar GRE')); await texto(p, 'GRE registrada')
        g = json.loads(c.q("SELECT row_to_json(r)::text FROM (SELECT id, serie, correlativo, estado, movimiento_id, registrado_por_id FROM gre_externas ORDER BY id DESC LIMIT 1) r")); R['ids']['gre_externa'] = g
        check('ui_gre_registrada_pendiente', g['estado'] == 'PENDIENTE' and g['serie'] == 'EG01' and g['correlativo'] == 501 and g['movimiento_id'] is None, g)
        api_g = next(x for x in data(h.get('/api/gre-externas')) if x['id'] == g['id'])
        check('gre_no_autoriza_despacho_ni_equivale_cdr', api_g.get('despacho_real_autorizado') is False and api_g.get('equivale_a_cdr') is False, {k: api_g.get(k) for k in ('despacho_real_autorizado', 'equivale_a_cdr', 'tipo_verificacion')})
        fila = f"[...document.querySelectorAll('tr')].find(e=>e.innerText.includes('EG01-'))"
        await p.wait(f"!!{fila}", timeout=20)
        await archivo(p, f"{fila}.querySelector('input[type=file]')", X / 'guia.pdf'); await texto(p, 'Adjuntarlo no verifica la guía')
        await p.wait(f"!![...{fila}.querySelectorAll('button')].find(e=>e.innerText.includes('Solicitar verificación'))", timeout=20)
        await p.click(f"[...{fila}.querySelectorAll('button')].find(e=>e.innerText.includes('Solicitar verificación'))"); await texto(p, 'Verificación solicitada')
        await p.wait(f"{fila}.innerText.includes('Pendiente de verificación')", timeout=20)
        check('ui_gre_estado_pendiente_verificacion_visible', c.q(f"SELECT estado FROM gre_externas WHERE id={g['id']}") == 'PENDIENTE_VERIFICACION')
        check('ui_registrador_no_verifica_su_gre', await p.eval(f"{fila}.innerText.includes('La verifica otra persona')"))
        # Usuario no autorizado (CONSULTA): sin acciones protegidas en pantalla ni por API.
        await entrar(p, 'cert.consulta', clave); await p.goto(U + '/almacen/gre-externas'); await asyncio.sleep(3)
        check('ui_consulta_sin_registrar_ni_verificar', not await p.eval("[...document.querySelectorAll('button')].some(e=>['Registrar GRE','Verificar','Solicitar verificación'].includes(e.innerText.trim()))"))
        await captura(p, 'gre-02-consulta-sin-acciones')
        hc = a9.entrar(c.api, 'cert.consulta', clave); ha = a9.entrar(c.api, 'cert.almacen', clave)
        check('api_consulta_no_registra_gre', hc.post('/api/gre-externas', dict(ruc_emisor=c.cfg['organizacion']['ruc'], serie='EG01', correlativo=999, fecha_emision=a9.HOY, fecha_traslado=a9.HOY, proyecto_id=proyecto['id'], detalles=[dict(producto_id=prod['id'], cantidad=1)])).status_code == 403)
        check('api_almacen_no_verifica', ha.multipart(f"/api/gre-externas/{g['id']}/verificar", dict(resultado='VALIDA', observacion='Intento sin permiso de verificación', fecha_consulta=a9.HOY, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true'), b'%PDF-1.4\nINDEBIDA').status_code == 403)
        # Verificación manual por otra persona autorizada (CONTABILIDAD) desde la pantalla.
        await entrar(p, 'cert.contabilidad', clave); await p.goto(U + '/almacen/gre-externas'); await p.wait(f"!![...{fila}.querySelectorAll('button')].find(e=>e.innerText.trim()==='Verificar')", timeout=25)
        await p.click(f"[...{fila}.querySelectorAll('button')].find(e=>e.innerText.trim()==='Verificar')"); await p.wait('!!' + campo('Dónde y qué mostró SUNAT'))
        await p.type(campo('Dónde y qué mostró SUNAT'), 'Consulta sintética de ensayo: guía mostrada como válida')
        for i in range(3): await p.click(f"[...document.querySelectorAll('form input[type=checkbox]')][{i}]")
        await archivo(p, campo('Constancia de la consulta'), X / 'constancia.pdf'); check('ui_gre_verificacion_sin_desborde_1440', await captura(p, 'gre-03-verificacion'))
        await p.click(boton('Registrar resultado')); await texto(p, 'Resultado de la verificación registrado')
        await p.wait(f"{fila}.innerText.includes('Verificada manualmente')", timeout=20)
        g2 = json.loads(c.q(f"SELECT row_to_json(r)::text FROM (SELECT estado, verificado_por_id, registrado_por_id, movimiento_id, consulta_resultado FROM gre_externas WHERE id={g['id']}) r"))
        check('ui_gre_verificada_por_otra_persona', g2['estado'] == 'VERIFICADA_MANUAL' and g2['verificado_por_id'] == usuarios['CONTABILIDAD']['id'] and g2['verificado_por_id'] != g2['registrado_por_id'], g2)
        check('gre_sin_salida_real_ni_movimientos', g2['movimiento_id'] is None and c.q('SELECT count(*) FROM movimientos') == movs0 and stock() == stock0 and c.q('SELECT count(*) FROM gre_outbox_5e') == outbox0)
        api_g = next(x for x in data(h.get('/api/gre-externas')) if x['id'] == g['id'])
        check('gre_verificada_sigue_sin_cdr_ni_despacho_real', api_g.get('despacho_real_autorizado') is False and api_g.get('equivale_a_cdr') is False)
        check('gre_historial_auditado', int(c.q(f"SELECT count(*) FROM auditoria WHERE entidad ILIKE '%gre%' AND entidad_id={g['id']}")) >= 3)
        check('movil_gre_listado_sin_desborde_375', await captura(p, 'gre-04-verificada', 375))
        await p.viewport(1440, 900, False)
        check('ui_gre_sin_excepciones_ni_5xx', not p.exceptions and all(s < 500 for s, _ in p.responses), (p.exceptions[:3], [x for x in p.responses if x[0] >= 500][:3]))

    async def ejecutar():
        b = None
        for _ in range(3):
            b = cdp.Browser(X / 'descargas')
            try: await b.start(); break
            except PermissionError:
                try: b.proc.kill()
                except Exception: pass
                b = None; await asyncio.sleep(1)
        assert b, 'CHROME_NO_ARRANCA'
        try:
            for nombre, fn in (('PURCHASES_UI_E2E', compras), ('EXTERNAL_GRE_UI_E2E', gre)):
                p = await b.new_page(); await p.viewport(1440, 900, False); n0 = len(R['checks'])
                try:
                    await fn(p); R['circuitos'][nombre] = 'COMPLETADO'
                except BaseException as e:
                    R['circuitos'][nombre] = 'ERROR: ' + repr(e)[:300]; R.setdefault('trazas', {})[nombre] = traceback.format_exc()[-1500:]
                    try:
                        (X / f'ERROR_{nombre}.json').write_text(json.dumps(dict(error=repr(e)[:600], texto=(await p.eval('document.body.innerText'))[:3000], excepciones=p.exceptions), ensure_ascii=False, indent=1), encoding='utf-8'); await p.screenshot(X / f'error-{nombre}.png')
                    except Exception: pass
                R['circuitos'][nombre + '_checks'] = dict(PASS=sum(x['passed'] for x in R['checks'][n0:]), FAIL=sum(not x['passed'] for x in R['checks'][n0:])); guardar()
        finally:
            await b.close()
    asyncio.run(ejecutar())
except BaseException as e:
    R['error'] = repr(e)[:600]; R['traza'] = traceback.format_exc()[-1500:]
finally:
    if proc:
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True); proc.wait(timeout=20)
        (X / 'FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid, port=PUERTO_UI, stopped=proc.poll() is not None)), encoding='utf-8')
    if c: c.parar()
    R['limpieza'] = m.detener_y_borrar('b'); guardar(); print('UI_FINAL', R.get('circuitos'), R.get('PASS'), R.get('FAIL'), R['limpieza'], flush=True)
