"""Circuitos C/E/F de la certificación sobre una instalación limpia ya operada: ingreso → FIFO → ajustes → anulaciones → Kardex,
inventario físico con conciliación y reportes/trazabilidad. API real y la misma operación desde la interfaz compilada. Solo datos sintéticos."""
import asyncio, importlib.util, json, subprocess, time, urllib.request, uuid
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

BASE = Path('D:/KardexIntegracionV10'); PUERTO_UI = 5293


def data(r):
    assert r.status_code in (200, 201), (r.status_code, r.text[:500])
    return r.json()


def run(c, h, a9, out, n):
    out = Path(out); out.mkdir(parents=True, exist_ok=True); checks = []; hoy = a9.HOY

    def check(name, value, detail=None):
        checks.append(dict(name=f'{n}_{name}', passed=bool(value), **({'detail': str(detail)[:300]} if detail is not None and not value else {})))
        print('PASS' if value else 'FAIL', f'{n}_{name}', flush=True)

    principal = next(x['codigo'] for x in c.cfg['almacenes'] if x['rol_operativo'] == 'PRINCIPAL')
    alm_id = int(c.q(f"SELECT id FROM almacenes WHERE codigo='{principal}'"))
    sufijo = uuid.uuid4().hex[:6].upper()
    prefijo = '2099500' + str(int(time.time()) % 1000).zfill(3)
    ruc = next(prefijo + str(i) for i in range(10) if c.q(f"SELECT kardex_ruc_valido('{prefijo}{i}')") == 't')
    prov = data(h.post('/api/compras/catalogos/proveedores', dict(razon_social='Proveedor sintético certificación ' + sufijo, ruc=ruc)))
    prod = data(h.post('/api/compras/catalogos/productos', dict(codigo='CERT-' + sufijo, descripcion='Material sintético certificación ' + sufijo, unidad='UND')))
    pid = prod['id']
    stock = lambda: Decimal(c.q(f'SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={pid}'))
    lotes = lambda: [(Decimal(a), Decimal(b)) for a, b in (x.split('|') for x in c.q(f'SELECT cantidad_disponible, costo_unitario FROM lotes WHERE producto_id={pid} ORDER BY fecha_entrada, id').splitlines())]
    def conciliado():
        return c.q("""SELECT count(*) FROM (SELECT s.almacen_id, s.producto_id, s.cantidad, coalesce((SELECT sum(l.cantidad_disponible) FROM lotes l WHERE l.almacen_id=s.almacen_id AND l.producto_id=s.producto_id),0) lotes
                      FROM stock_almacen s) x WHERE x.cantidad<>x.lotes""") == '0' and c.q('SELECT count(*) FROM lotes WHERE cantidad_disponible<0 OR cantidad_disponible>cantidad_inicial') == '0'
    def anular(mid, motivo='Anulación sintética de certificación'):
        return h.post(f'/api/anulaciones/movimiento/{mid}?motivo={quote(motivo)}', {})

    # C. Ingreso → FIFO → ajustes → anulaciones → Kardex
    compras = [data(h.post('/api/compras', dict(fecha=hoy, proveedor_id=prov['id'], almacen_codigo=principal, tipo_documento='FACTURA', numero_documento=f'CERT-{sufijo}-{costo}',
                                                  detalles=[dict(producto_id=pid, cantidad=5, costo_unitario=costo)]))) for costo in (10, 20)]
    check('ingresos_dos_lotes_fifo', stock() == 10 and lotes() == [(5, 10), (5, 20)], lotes())
    dup = h.post('/api/compras', dict(fecha=hoy, proveedor_id=prov['id'], almacen_codigo=principal, tipo_documento='FACTURA', numero_documento=f'CERT-{sufijo}-10', detalles=[dict(producto_id=pid, cantidad=5, costo_unitario=10)]))
    check('ingreso_documento_duplicado_rechazado', dup.status_code in (400, 409, 422) and stock() == 10, dup.status_code)
    neg = dict(fecha=hoy, motivo='Faltante sintético de certificación', numero_documento=f'AJN-{sufijo}', detalles=[dict(producto_id=pid, cantidad=7)])
    if 'inventario_fisico' not in c.cfg['modulos']:
        return sin_modulo_inventario(c, h, a9, out, n, check, checks, dict(pid=pid, principal=principal, sufijo=sufijo, compras=compras, neg=neg, stock=stock, conciliado=conciliado, anular=anular, hoy=hoy))
    sim = data(h.post('/api/ajustes/negativos/simular', neg))
    check('simulacion_no_mueve_stock', stock() == 10 and json.dumps(sim, default=str).count('lote_id') >= 2)
    ajn = data(h.post('/api/ajustes/negativos', neg))
    fifo = ajn['detalles'][0]['fifo']
    check('ajuste_negativo_consume_fifo_antiguo_primero', stock() == 3 and [(Decimal(x['cantidad_consumida']), Decimal(x['costo_unitario_real'])) for x in fifo] == [(5, 10), (2, 20)] and Decimal(ajn['detalles'][0]['costo_total']) == 90, fifo)
    check('ajuste_negativo_excesivo_rechazado', h.post('/api/ajustes/negativos', dict(neg, numero_documento=f'AJN-{sufijo}-X', detalles=[dict(producto_id=pid, cantidad=4)])).status_code in (400, 409, 422) and stock() == 3)
    ajp = data(h.post('/api/ajustes/positivos', dict(fecha=hoy, motivo='Sobrante sintético de certificación', numero_documento=f'AJP-{sufijo}', detalles=[dict(producto_id=pid, cantidad=2)])))
    check('ajuste_positivo_crea_lote', stock() == 5 and len(lotes()) == 3 and Decimal(ajp['detalles'][0]['costo_unitario']) > 0)
    r = anular(compras[0]['movimiento_id'])
    check('anular_ingreso_consumido_rechazado', r.status_code in (400, 409) and stock() == 5, r.status_code)
    r = anular(ajp['movimiento_id'])
    check('anular_ajuste_positivo', r.status_code == 200 and stock() == 3 and data(h.get(f"/api/movimientos/{ajp['movimiento_id']}"))['estado'] == 'ANULADO', r.text[:200])
    check('anulacion_repetida_rechazada', anular(ajp['movimiento_id']).status_code in (400, 409) and stock() == 3)
    r = anular(ajn['movimiento_id'])
    check('anular_ajuste_negativo_restituye_lotes', r.status_code == 200 and stock() == 10 and [x[0] for x in lotes()][:2] == [5, 5], (r.status_code, lotes()))
    kardex = data(h.get(f"/api/movimientos?buscar={quote('CERT-' + sufijo)}&limite=100"))
    estados = sorted({(i['id'], i['estado']) for i in kardex['items']})
    check('kardex_conserva_historial_con_estados', len(estados) >= 4 and sum(e == 'ANULADO' for _, e in estados) == 2, estados)
    check('stock_api_coincide', Decimal(str(data(h.get(f'/api/stock/{pid}?almacen={principal}'))['cantidad'])) == 10)
    check('conciliacion_stock_lotes_tras_c', conciliado())
    check('auditoria_de_anulaciones', int(c.q(f"SELECT count(*) FROM auditoria WHERE entidad ILIKE '%movimiento%' AND entidad_id IN ({ajp['movimiento_id']},{ajn['movimiento_id']})")) >= 2)

    # Interfaz: ajuste negativo, anulación desde Movimientos, inventario físico y reportes.
    async def escenario(p, U):
        await p.goto(U + '/almacen/ajustes'); await p.wait("!!document.querySelector('[aria-label=\"Buscar productos para ajuste\"]')", timeout=25)
        await p.click("[...document.querySelectorAll('button.ajustes-type')].find(e=>e.innerText.includes('Disminuir stock'))")
        await p.type(campo('N.° de documento'), f'UI-AJN-{sufijo}'); await p.type(campo('Motivo'), 'Faltante sintético desde interfaz')
        await p.type("document.querySelector('[aria-label=\"Buscar productos para ajuste\"]')", 'CERT-' + sufijo)
        await p.wait(f"[...document.querySelectorAll('button.ajustes-product')].some(e=>e.innerText.includes('CERT-{sufijo}'))")
        await p.click(f"[...document.querySelectorAll('button.ajustes-product')].find(e=>e.innerText.includes('CERT-{sufijo}'))")
        await p.wait("!!document.querySelector('.ajustes-quantity input')"); await p.eval("document.querySelector('.ajustes-quantity input').select()"); await p.type("document.querySelector('.ajustes-quantity input')", '1')
        await p.click(boton('Simular ajuste')); await p.wait('!!' + boton('Registrar ajuste') + '&&!' + boton('Registrar ajuste') + '.disabled', timeout=20)
        check('ui_simulacion_sin_stock', stock() == 10)
        for w, hh in [(1440, 900), (375, 812)]:
            await p.viewport(w, hh, w == 375); await p.screenshot(out / f'ajuste-negativo-{n}-{w}.png'); check(f'ui_ajuste_sin_desborde_{w}', not (await p.overflow())['over'])
        await p.viewport(1440, 900, False); await p.click(boton('Registrar ajuste'))
        await p.wait('!!' + boton('Registrar ajuste', "document.querySelector('dialog[open]')")); await p.click(boton('Registrar ajuste', "document.querySelector('dialog[open]')"))
        await p.wait("!document.querySelector('dialog[open]')", timeout=20)
        for _ in range(40):
            if stock() == 9: break
            time.sleep(.25)
        mid = c.q(f"SELECT id FROM movimientos WHERE numero_documento='UI-AJN-{sufijo}'")
        check('ui_ajuste_negativo_registrado_una_vez', stock() == 9 and mid.isdigit() and conciliado(), (stock(), mid))
        await p.goto(U + f"/almacen/movimientos?buscar=UI-AJN-{sufijo}"); await p.wait(f"!!document.querySelector('[aria-label=\"Anular movimiento #{mid}\"]')", timeout=20)
        await p.click(f"document.querySelector('[aria-label=\"Anular movimiento #{mid}\"]')"); await p.wait("!!document.querySelector('dialog[open] textarea')")
        await p.type("document.querySelector('dialog[open] textarea')", 'Anulación sintética desde Movimientos')
        await p.screenshot(out / f'anulacion-{n}-1440.png')
        await p.click(boton('Confirmar anulación', "document.querySelector('dialog[open]')")); await p.wait("!document.querySelector('dialog[open]')", timeout=20)
        for _ in range(40):
            if stock() == 10: break
            time.sleep(.25)
        check('ui_anulacion_restituye_y_conserva', stock() == 10 and c.q(f'SELECT estado FROM movimientos WHERE id={mid}') == 'ANULADO' and conciliado())
        await p.wait("document.body.innerText.toLowerCase().includes('anulado')", timeout=15)
        await p.viewport(375, 812, True); await p.screenshot(out / f'kardex-movimientos-{n}-375.png'); check('ui_kardex_sin_desborde_375', not (await p.overflow())['over']); await p.viewport(1440, 900, False)

        # E. Inventario físico desde la interfaz: crear, contar, revisar y actualizar con conciliación.
        operativos = lambda: sum('/almacenes/operativos' in u and s == 200 for s, u in p.responses); previos = operativos()
        await p.goto(U + '/almacen/inventario-fisico'); await p.wait('!!' + boton('Ajuste de inventario'), timeout=20)
        for _ in range(100):  # el código de almacén llega por /api/almacenes/operativos de esta pantalla de forma asíncrona (observación P3)
            if operativos() > previos: break
            await asyncio.sleep(.1)
        await asyncio.sleep(.5)
        await p.eval("""(()=>{window.__cert=[];const o=XMLHttpRequest.prototype.open,s=XMLHttpRequest.prototype.send;
            XMLHttpRequest.prototype.open=function(m,u){this.__u=u;this.__m=m;return o.apply(this,arguments)};
            XMLHttpRequest.prototype.send=function(b){if(String(this.__u).includes('inventarios-fisicos'))this.addEventListener('loadend',()=>window.__cert.push({m:this.__m,u:this.__u,body:b,status:this.status,resp:String(this.responseText).slice(0,400)}));return s.apply(this,arguments)}})()""")
        await p.type(campo('Responsable'), 'Responsable sintético de certificación'); await p.click(boton('Ajuste de inventario'))
        await p.wait('!!' + boton('Iniciar conteo', "document.querySelector('dialog[open]')")); await p.click(boton('Iniciar conteo', "document.querySelector('dialog[open]')"))
        sel = f"document.querySelector('[aria-label^=\"Conteo físico de {prod['descripcion']}\"]')"
        try: await p.wait('!!' + sel, timeout=25)
        except TimeoutError:
            (out / f'INVENTARIO_XHR_{n}.json').write_text(json.dumps(await p.eval('window.__cert'), ensure_ascii=False, indent=1), encoding='utf-8'); raise
        inv = c.q(f"SELECT id FROM inventarios_fisicos WHERE almacen_id={alm_id} AND estado NOT IN ('CERRADO','CANCELADO') ORDER BY id DESC LIMIT 1")
        # Diseño vigente: compras/entregas/devoluciones se encolan; un ajuste manual se admite, pero el cierre rechaza (409) un stock distinto del corte.
        compra = h.post('/api/compras', dict(fecha=hoy, proveedor_id=prov['id'], almacen_codigo=principal, tipo_documento='FACTURA', numero_documento=f'CERT-{sufijo}-INV', detalles=[dict(producto_id=pid, cantidad=1, costo_unitario=10)]))
        check('inventario_abierto_encola_compra_sin_stock', compra.status_code in (200, 201) and 'movimiento_id' not in compra.json() and stock() == 10, (compra.status_code, compra.text[:200]))
        cola = c.q(f"SELECT id FROM operaciones_pendientes_inventario WHERE inventario_id={inv} AND tipo='COMPRA' AND estado='PENDIENTE'")
        check('compra_en_cola_del_inventario', cola.isdigit(), cola)
        # Conteo ciego en producción (sin precarga de stock): se digita lo contado. La instalación limpia de A solo tiene este producto en CEN-A.
        await p.type(sel, '8')
        await p.click(boton('Revisar cambios')); await p.wait('!!' + boton('Actualizar inventario'), timeout=25)
        for w, hh in [(1440, 900), (375, 812)]:
            await p.viewport(w, hh, w == 375); await p.screenshot(out / f'inventario-revision-{n}-{w}.png'); check(f'ui_inventario_sin_desborde_{w}', not (await p.overflow())['over'])
        intruso = data(h.post('/api/ajustes/negativos', dict(neg, numero_documento=f'AJN-{sufijo}-INV', detalles=[dict(producto_id=pid, cantidad=1)])))
        sim_cierre = h.post(f'/api/inventarios-fisicos/{inv}/cerrar/simular', dict(fecha=hoy))
        check('cierre_rechaza_stock_distinto_del_corte_409', sim_cierre.status_code == 409 and 'stock' in sim_cierre.text.lower() and stock() == 9, (sim_cierre.status_code, sim_cierre.text[:200]))
        check('anular_ajuste_intruso_restituye_corte', anular(intruso['movimiento_id']).status_code == 200 and stock() == 10)
        await p.viewport(1440, 900, False); await p.click(boton('Actualizar inventario'))
        await p.wait('!!' + boton('Actualizar inventario', "document.querySelector('dialog[open]')")); await p.click(boton('Actualizar inventario', "document.querySelector('dialog[open]')"))
        for _ in range(80):
            if c.q(f'SELECT estado FROM inventarios_fisicos WHERE id={inv}') == 'CERRADO': break
            time.sleep(.25)
        fila = c.q(f'SELECT estado, movimiento_ajuste_negativo_id IS NOT NULL, movimiento_ajuste_positivo_id IS NULL FROM inventarios_fisicos WHERE id={inv}')
        for _ in range(80):
            if c.q(f'SELECT estado FROM operaciones_pendientes_inventario WHERE id={cola}') != 'PENDIENTE': break
            time.sleep(.25)
        check('ui_inventario_cerrado_con_ajuste_negativo', fila == 'CERRADO|t|t' and conciliado(), (fila, stock()))
        check('cola_aplicada_tras_cierre_stock_8_mas_1', c.q(f'SELECT estado FROM operaciones_pendientes_inventario WHERE id={cola}') != 'PENDIENTE' and stock() == 9 and conciliado(), (c.q(f'SELECT estado FROM operaciones_pendientes_inventario WHERE id={cola}'), stock()))
        check('inventario_cerrado_no_se_cierra_otra_vez', h.post(f'/api/inventarios-fisicos/{inv}/cerrar', dict(fecha=hoy)).status_code in (400, 409))
        check('salidas_rehabilitadas_tras_cierre', h.post('/api/ajustes/negativos/simular', dict(neg, detalles=[dict(producto_id=pid, cantidad=1)])).status_code == 200)

        # F. Reportes y trazabilidad documental.
        rep = h.get('/api/reportes/inventario'); check('reporte_inventario_api', rep.status_code == 200 and isinstance(rep.json(), dict), rep.status_code)
        await p.goto(U + '/almacen/reportes'); await p.wait("!document.body.innerText.includes('Cargando')&&document.querySelectorAll('main *').length>20", timeout=25)
        for w, hh in [(1440, 900), (375, 812)]:
            await p.viewport(w, hh, w == 375); await p.screenshot(out / f'reportes-{n}-{w}.png'); check(f'ui_reportes_sin_desborde_{w}', not (await p.overflow())['over'])

    navegar(c, out, n, check, escenario)
    mv = data(h.get(f"/api/movimientos/{ajn['movimiento_id']}"))
    check('trazabilidad_documento_motivo_usuario', mv.get('numero_documento') == f'AJN-{sufijo}' and bool(mv.get('motivo')) and mv.get('estado') == 'ANULADO')
    return guardar(out, n, checks)


def guardar(out, n, checks):
    res = dict(cliente=n, PASS=sum(x['passed'] for x in checks), FAIL=sum(not x['passed'] for x in checks), checks=checks)
    (out / f'CIRCUITOS_{n}.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    return res


def boton(t, scope='document'): return f"[...{scope}.querySelectorAll('button')].find(e=>e.innerText.trim()==={json.dumps(t)})"
def campo(t): return f"[...document.querySelectorAll('label')].find(e=>e.innerText.trim().startsWith({json.dumps(t)})).querySelector('input,select,textarea')"


def navegar(c, out, n, check, escenario):
    """Vite preview del build del HEAD + Chrome headless desechable; sesión iniciada por la pantalla de acceso."""
    spec = importlib.util.spec_from_file_location('cert_cdp', 'D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py'); cdp = importlib.util.module_from_spec(spec); spec.loader.exec_module(cdp)
    config = out / f'vite.cert.{n}.mjs'; config.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:" + str(PUERTO_UI) + ",strictPort:true,proxy:{'/api':'http://127.0.0.1:" + str(c.api) + "'}}};", encoding='utf-8')
    log = (out / f'VITE_{n}.log').open('w'); proc = subprocess.Popen(['node', str(BASE / 'frontend/node_modules/vite/bin/vite.js'), 'preview', '--config', str(config)], cwd=BASE / 'frontend', stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    (out / f'FRONTEND_RECEIPT_{n}.json').write_text(json.dumps(dict(pid=proc.pid, port=PUERTO_UI, purpose='Certificación UI circuitos C/E/F', dist=str(BASE / 'frontend/dist'))), encoding='utf-8')
    U = f'http://127.0.0.1:{PUERTO_UI}'

    async def ui():
        b = None
        for _ in range(3):
            # DevToolsActivePort puede estar bloqueado mientras Chrome lo escribe en Windows: reintento del arranque del ayudante.
            b = cdp.Browser(out / 'descargas')
            try: await b.start(); break
            except PermissionError:
                try: b.proc.kill()
                except Exception: pass
                b = None; await asyncio.sleep(1)
        assert b, 'CHROME_NO_ARRANCA'
        p = None
        try:
            p = await b.new_page(); await p.viewport(1440, 900, False); await p.goto(U + '/login')
            await p.type("document.querySelector('#login-username')", c.cfg['administrador']['usuario']); await p.type("document.querySelector('#login-password')", c.leer('admin.txt'))
            await p.click("document.querySelector('button[type=submit]')"); await p.wait("location.pathname!='/login'")
            await escenario(p, U)
            check('ui_sin_excepciones_ni_5xx', not p.exceptions and all(s < 500 for s, _ in p.responses), (p.exceptions[:3], [x for x in p.responses if x[0] >= 500][:3]))
        except BaseException as e:
            if p:
                (out / f'BROWSER_ERROR_{n}.json').write_text(json.dumps(dict(error=repr(e)[:800], text=(await p.eval('document.body.innerText'))[:3000], exceptions=p.exceptions), ensure_ascii=False, indent=1), encoding='utf-8'); await p.screenshot(out / f'error-{n}.png')
            raise
        finally:
            await b.close()

    try:
        for _ in range(80):
            try:
                with urllib.request.urlopen(U, timeout=1): break
            except OSError: time.sleep(.25)
        try: asyncio.run(ui())
        except BaseException as e: check('ui_recorrido_completo', False, repr(e)[:300])
    finally:
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True); proc.wait(timeout=20); log.close()
        (out / f'FRONTEND_RECEIPT_{n}.json').write_text(json.dumps(dict(pid=proc.pid, port=PUERTO_UI, stopped=proc.poll() is not None)), encoding='utf-8')


def sin_modulo_inventario(c, h, a9, out, n, check, checks, f):
    """Empresa sin inventario físico contratado: ajustes e inventario se deniegan por módulo; ingreso, anulación, Kardex y reportes operan."""
    pid, stock, conciliado, anular = f['pid'], f['stock'], f['conciliado'], f['anular']
    check('ajustes_sin_modulo_denegados_403', h.post('/api/ajustes/negativos/simular', f['neg']).status_code == 403 and stock() == 10)
    check('inventario_sin_modulo_denegado_403', h.post('/api/inventarios-fisicos', dict(almacen_codigo=f['principal'], fecha_ajuste=f['hoy'], responsable_nombre='Responsable sintético')).status_code == 403)
    r = anular(f['compras'][1]['movimiento_id'])
    check('anular_ingreso_sin_consumo', r.status_code == 200 and stock() == 5 and conciliado(), r.text[:200])
    check('anulacion_repetida_rechazada', anular(f['compras'][1]['movimiento_id']).status_code in (400, 409) and stock() == 5)
    mid = f['compras'][0]['movimiento_id']

    async def escenario(p, U):
        await p.goto(U + f"/almacen/movimientos?buscar=CERT-{f['sufijo']}-10"); await p.wait(f"!!document.querySelector('[aria-label=\"Anular movimiento #{mid}\"]')", timeout=20)
        await p.click(f"document.querySelector('[aria-label=\"Anular movimiento #{mid}\"]')"); await p.wait("!!document.querySelector('dialog[open] textarea')")
        await p.type("document.querySelector('dialog[open] textarea')", 'Anulación sintética desde Movimientos'); await p.screenshot(out / f'anulacion-{n}-1440.png')
        await p.click(boton('Confirmar anulación', "document.querySelector('dialog[open]')")); await p.wait("!document.querySelector('dialog[open]')", timeout=20)
        for _ in range(40):
            if stock() == 0: break
            time.sleep(.25)
        check('ui_anulacion_ingreso_conserva_historial', stock() == 0 and c.q(f'SELECT estado FROM movimientos WHERE id={mid}') == 'ANULADO' and conciliado())
        await p.viewport(375, 812, True); await p.screenshot(out / f'kardex-movimientos-{n}-375.png'); check('ui_kardex_sin_desborde_375', not (await p.overflow())['over']); await p.viewport(1440, 900, False)
        await p.goto(U + '/almacen/reportes'); await p.wait("!document.body.innerText.includes('Cargando')&&document.querySelectorAll('main *').length>20", timeout=25)
        for w, hh in [(1440, 900), (375, 812)]:
            await p.viewport(w, hh, w == 375); await p.screenshot(out / f'reportes-{n}-{w}.png'); check(f'ui_reportes_sin_desborde_{w}', not (await p.overflow())['over'])

    navegar(c, out, n, check, escenario)
    kardex = data(h.get(f"/api/movimientos?buscar={quote('CERT-' + f['sufijo'])}&limite=100"))
    check('kardex_conserva_dos_ingresos_anulados', sorted({i['estado'] for i in kardex['items']}) == ['ANULADO'] and len({i['id'] for i in kardex['items']}) == 2)
    check('reporte_inventario_api', h.get('/api/reportes/inventario').status_code == 200)
    return guardar(out, n, checks)
