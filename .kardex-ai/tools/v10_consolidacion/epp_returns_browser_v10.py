import asyncio,importlib.util,json,subprocess,time,urllib.request
from decimal import Decimal
from epp_fixture_v10 import BASE,OUT

def run(c,h,a9,f,check):
    blocked=h.post('/api/epp/entregas',dict(fecha=f['hoy'],trabajador_id=f['workers'][1]['id'],proyecto_id=f['project'],tipo_documento='FICHA_EPP',numero_documento='EPP-RECUPERADO-B-BLOQUEADO',detalles=[dict(producto_epp_id=f['product']['producto_epp_id'],cantidad=1)]))
    check('unapproved_custody_cannot_supply_second_worker',blocked.status_code in (400,409) and c.q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={f['product']['producto_id']}") in ('0','0.0000'))
    spec=importlib.util.spec_from_file_location('epp_cdp','D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py');cdp=importlib.util.module_from_spec(spec);spec.loader.exec_module(cdp)
    config=OUT/'vite.epp.mjs';config.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:5291,strictPort:true,proxy:{'/api':'http://127.0.0.1:"+str(c.api)+"'}}};",encoding='utf-8');log=(OUT/'VITE.log').open('w')
    proc=subprocess.Popen(['node',str(BASE/'frontend/node_modules/vite/bin/vite.js'),'preview','--config',str(config)],cwd=BASE/'frontend',stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    (OUT/'FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,purpose='EPP disposable UI',fixture=__file__)),encoding='utf-8')
    stock=lambda:Decimal(c.q(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={f['product']['producto_id']}"))
    label=lambda text:"[...document.querySelectorAll('dialog[open] label')].find(e=>e.innerText.startsWith("+json.dumps(text)+")).querySelector('input,select,textarea')"
    button=lambda text:"[...document.querySelectorAll('button')].find(e=>e.innerText.trim()==="+json.dumps(text)+")"
    async def test():
        b=cdp.Browser(OUT/'descargas');await b.start();p=None
        try:
            p=await b.new_page();await p.viewport(1440,900,False);await p.goto('http://127.0.0.1:5291/login');await p.type("document.querySelector('#login-username')",c.cfg['administrador']['usuario']);await p.type("document.querySelector('#login-password')",c.leer('admin.txt'));await p.click("document.querySelector('button[type=submit]')");await p.wait("location.pathname!='/login'")
            await p.goto('http://127.0.0.1:5291/hse/epp?tab=devoluciones')
            selector="[...document.querySelectorAll('label')].find(e=>e.innerText.startsWith('Trabajador')).querySelector('select')"
            await p.wait(selector+"?.options.length>1");await p.select(selector,str(f['workers'][0]['id']));await p.wait("!!document.querySelector('table') && document.body.innerText.includes('Entregas y lotes originales')")
            await p.click(button('Condiciones de reutilización'));await p.wait("!!document.querySelector('dialog[open] textarea')");await p.click("document.querySelector('dialog[open] input[type=checkbox]')");await p.type(label('Condiciones y referencia de la categoría'),'Categoría de ensayo permite reutilización tras inspección');await p.type(label('Condiciones y referencia del fabricante'),'Fabricante de ensayo, instrucción de reutilización REF-UI-001');await p.click(button('Guardar'));await p.wait("!document.querySelector('dialog[open]') && document.body.innerText.includes('Permitida según condiciones')");check('ui_configures_category_manufacturer_rule',h.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones").json()['fuentes'][0]['politica']['permitido'])
            for condition,outcome in [('BUENO','APTO'),('DANADO','NO_APTO')]:
                await p.click(button('Registrar devolución'));await p.wait("!!document.querySelector('dialog[open] input[type=number]')");await p.type(label('Cantidad devuelta ahora'),'1');await p.select(label('Estado físico'),condition);await p.type(label('Motivo de devolución'),'Devolución física sintética comprobada desde interfaz')
                if condition=='BUENO':
                    controls="[...document.querySelectorAll('dialog[open] button,dialog[open] input,dialog[open] select,dialog[open] textarea')].filter(e=>!e.disabled&&e.getClientRects().length>0)"
                    await p.eval(controls+'.at(-1).focus()')
                    for typ in ('keyDown','keyUp'):await p.send('Input.dispatchKeyEvent',dict(type=typ,key='Tab',code='Tab',windowsVirtualKeyCode=9,nativeVirtualKeyCode=9))
                    check('ui_keyboard_focus_contained',await p.eval('document.activeElement===('+controls+')[0]'))
                    check('ui_keyboard_focus_visible',await p.eval("(()=>{const s=getComputedStyle(document.activeElement);return (s.outlineStyle!=='none'&&parseFloat(s.outlineWidth)>0)||s.boxShadow!=='none'})()"))
                    for width,height in [(1440,900),(375,812)]:
                        await p.viewport(width,height,width==375);await p.screenshot(OUT/f'epp-retorno-{width}.png');check(f'ui_return_no_overflow_{width}',not(await p.overflow())['over'] and await p.eval("(()=>{const e=document.querySelector('dialog[open] .erp-dialog-body');return e.scrollWidth<=e.clientWidth+1})()"))
                before=int(c.q('SELECT count(*) FROM epp_devoluciones'));await p.eval("(()=>{const form=document.querySelector('dialog[open] form');form.requestSubmit();form.requestSubmit()})()")
                await p.wait("!document.querySelector('dialog[open]') && document.body.innerText.includes('Registrar inspección')")
                check('ui_return_double_submit_once_'+condition,int(c.q('SELECT count(*) FROM epp_devoluciones'))==before+1 and stock()==0)
                await p.click(button('Registrar inspección'));await p.wait("!!document.querySelector('dialog[open] select')")
                if condition=='DANADO':check('ui_damaged_apt_option_disabled',await p.eval(label('Resultado de inspección')+".querySelector('option[value=APTO]').disabled"))
                await p.select(label('Resultado de inspección'),outcome);await p.type(label('Resultado y observaciones de inspección'),'Inspección física sintética, condición verificada');await p.type(label('Destino físico del EPP'),'Custodia controlada de ensayo' if outcome=='APTO' else 'Disposición final sintética')
                await p.screenshot(OUT/f'epp-inspeccion-{outcome}-375.png');await p.click(button('Guardar'));await p.wait("!document.querySelector('dialog[open]') && !document.body.innerText.includes('Consultando trazabilidad')")
                latest=h.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones").json()['devoluciones'][0];check('ui_inspection_complete_'+outcome,latest['estado']==outcome and stock()==0)
            await p.click(button('Anular devolución'));await p.wait("!!document.querySelector('dialog[open] textarea')");await p.type(label('Motivo de anulación'),'Anulación de ensayo preservando trazabilidad');await p.click(button('Confirmar anulación'));await p.wait("!document.querySelector('dialog[open]') && !document.body.innerText.includes('Consultando trazabilidad')")
            check('ui_annul_keeps_history_no_stock',h.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones").json()['devoluciones'][0]['estado']=='ANULADO' and stock()==0)
            await p.click(button('Autorizar reincorporación'));await p.wait("!!document.querySelector('dialog[open] form')")
            for width,height in [(1440,900),(375,812)]:
                await p.viewport(width,height,width==375);await p.screenshot(OUT/f'epp-reincorporacion-{width}.png');check(f'ui_approval_no_overflow_{width}',not(await p.overflow())['over'])
            await p.eval("(()=>{const form=document.querySelector('dialog[open] form');form.requestSubmit();form.requestSubmit()})()")
            await p.wait("!document.querySelector('dialog[open]') && document.body.innerText.includes('REINTEGRADO')")
            check('ui_approval_double_submit_one_lot',stock()==1)
            await p.click(button('Anular reincorporación'));await p.wait("!!document.querySelector('dialog[open] textarea')");await p.type(label('Motivo de anulación'),'Reversión sintética antes de segunda entrega');await p.click(button('Confirmar anulación'));await p.wait("!document.querySelector('dialog[open]') && document.body.innerText.includes('Autorizar reincorporación')")
            check('ui_ingress_annul_returns_to_apt_custody',stock()==0)
            await p.click(button('Autorizar reincorporación'));await p.wait("!!document.querySelector('dialog[open] form')");await p.click(button('Autorizar y reincorporar'));await p.wait("!document.querySelector('dialog[open]') && document.body.innerText.includes('REINTEGRADO')");check('ui_reapproval_preserves_prior_ingress_history',stock()==1)
            current=h.get(f"/api/epp/trabajadores/{f['workers'][0]['id']}/devoluciones").json();recovered=next(r for d in current['devoluciones'] for r in d['reincorporaciones'] if r['estado']=='CONFIRMADO');lot=recovered['valoracion']['lote_recuperado_id']
            await p.click(button('Dotación y entregas'));await p.wait(selector+"?.options.length>1");await p.select(selector,str(f['workers'][1]['id']));await p.wait("!!document.querySelector('button[aria-label=\"Seleccionar EPP-RET-001\"]')");await p.click("document.querySelector('button[aria-label=\"Seleccionar EPP-RET-001\"]')")
            await p.wait("[...document.querySelectorAll('label')].some(e=>e.innerText.startsWith('Número de ficha'))")
            page_label=lambda text:"[...document.querySelectorAll('label')].find(e=>e.innerText.startsWith("+json.dumps(text)+")).querySelector('input,select,textarea')"
            await p.select(page_label('Proyecto de la entrega'),str(f['project']));await p.type(page_label('Número de ficha'),'UI-RECUPERADO-B-1');await p.type(page_label('Cantidad de EPP-RET-001'),'1');await p.click(button('Revisar entrega EPP'));await p.wait("!!document.querySelector('dialog[open]')");await p.click(button('Registrar entrega EPP'));await p.wait("document.body.innerText.includes('Entrega EPP registrada')",timeout=25)
            used=c.q(f"SELECT count(*) FROM consumos_fifo c JOIN movimiento_detalles md ON md.id=c.movimiento_detalle_id JOIN movimientos m ON m.id=md.movimiento_id WHERE m.numero_documento='UI-RECUPERADO-B-1' AND c.lote_id={lot} AND c.cantidad_consumida=1 AND c.costo_unitario_real=10")
            check('ui_worker_b_receives_recovered_epp_with_original_cost',stock()==0 and used=='1')
            await p.screenshot(OUT/'epp-segunda-entrega-375.png')
            await p.goto('http://127.0.0.1:5291/hse/epp?tab=devoluciones');await p.wait(selector+"?.options.length>1");await p.select(selector,str(f['workers'][0]['id']));await p.wait("document.body.innerText.includes('Consumido en otra entrega')");check('ui_consumed_ingress_annulment_not_offered',not await p.eval("[...document.querySelectorAll('button')].some(e=>e.innerText==='Anular reincorporación')"))
            for width,height in [(1440,900),(375,812)]:
                await p.viewport(width,height,width==375);await p.eval('window.scrollTo(0,0)');await p.screenshot(OUT/f'epp-historial-{width}.png');check(f'ui_history_no_overflow_{width}',not(await p.overflow())['over'])
            check('ui_no_frontend_exceptions',not p.exceptions and all(status<500 for status,url in p.responses))
        except BaseException as error:
            if p:
                (OUT/'BROWSER_ERROR.json').write_text(json.dumps(dict(error=str(error),text=await p.eval('document.body.innerText'),exceptions=p.exceptions),ensure_ascii=False,indent=1),encoding='utf-8');await p.screenshot(OUT/'error.png')
            raise
        finally:await b.close()
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen('http://127.0.0.1:5291',timeout=1):break
            except OSError:time.sleep(.2)
        asyncio.run(test())
    finally:
        subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True);proc.wait(timeout=20);log.close();(OUT/'FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,stopped=proc.poll() is not None)),encoding='utf-8')
