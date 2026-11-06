"""Real UI on a disposable API only; never serves or writes the persistent preview."""
import asyncio, importlib.util, json, subprocess, time, urllib.request
from pathlib import Path

OUT=Path('D:/KardexCierreFuncionalV10'); BASE=Path('D:/KardexIntegracionV10')

def run(c, h, quote, linked, check):
    script=Path('D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py')
    spec=importlib.util.spec_from_file_location('fiscal_cdp',script);cdp=importlib.util.module_from_spec(spec);spec.loader.exec_module(cdp)
    config=OUT/'vite.functional.mjs'
    config.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:5291,strictPort:true,proxy:{'/api':'http://127.0.0.1:8041'}}};",encoding='utf-8')
    log=(OUT/'VITE_FISCAL.log').open('w')
    proc=subprocess.Popen(['node',str(BASE/'frontend/node_modules/vite/bin/vite.js'),'preview','--config',str(config)],cwd=BASE/'frontend',stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    (OUT/'FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,purpose='fiscal-disposable-ui',api=8041)),encoding='utf-8')
    async def browser():
        b=cdp.Browser(OUT/'descargas_fiscales');await b.start()
        try:
            p=await b.new_page();await p.viewport(1440,900,False);await p.goto('http://127.0.0.1:5291/login')
            await p.type("document.querySelector('#login-username')",c.cfg['administrador']['usuario']);await p.type("document.querySelector('#login-password')",c.leer('admin.txt'))
            await p.click("document.querySelector('button[type=submit]')");await p.wait("location.pathname!='/login'")
            await p.goto('http://127.0.0.1:5291/almacen/compras?seccion=ordenes')
            await p.wait("[...document.querySelectorAll('button')].some(e=>e.innerText==='Nueva orden'&&!e.disabled)")
            await p.click(cdp.by_text('button','Nueva orden'))
            # Existing quote picker appears when more than one approved quotation exists.
            await p.wait("!!document.querySelector('select[aria-label=\"Empresa compradora\"]') || [...document.querySelectorAll('select option')].some(e=>e.textContent.includes('Selecciona una cotización'))")
            picker=await p.eval("[...document.querySelectorAll('select')].some(e=>e.options[0]?.textContent==='Selecciona una cotización')")
            if picker:
                await p.select("[...document.querySelectorAll('select')].find(e=>e.options[0]?.textContent==='Selecciona una cotización')",str(quote['id']));await p.click(cdp.by_text('button','Continuar'))
            selector="document.querySelector('select[aria-label=\"Empresa compradora\"]')"
            await p.wait('!!'+selector)
            check('ui_buyer_not_preselected',await p.eval(selector+".value===''") )
            await p.click(cdp.by_text('button','Generar orden'))
            check('ui_required_buyer_blocks_submit',not await p.eval("!!document.querySelector('dialog[open]')"))
            await p.select(selector,str(linked['id']))
            for w,hh in [(1440,900),(375,812)]:
                await p.viewport(w,hh,w==375);await p.eval(selector+".scrollIntoView({block:'center'})");await asyncio.sleep(.2);await p.screenshot(OUT/f'fiscal-compradora-{w}.png')
                check(f'ui_fiscal_no_overflow_{w}',not (await p.overflow())['over'])
            await p.click(cdp.by_text('button','Generar orden'));await p.wait("!!document.querySelector('dialog[open]')");await p.click(cdp.by_text('button','Confirmar generación'))
            await p.wait("!document.querySelector('dialog[open]') && !!document.querySelector('.ordenes-detalle')",timeout=25)
            check('ui_order_created_with_legal_purchaser',await p.eval("document.querySelector('.ordenes-detalle').innerText.includes('Nuevo nombre ficticio')"))
            result=h.get(f"/api/cotizaciones/{quote['id']}/ordenes-compra").json()
            check('ui_order_snapshot_persisted',any(x['empresa_compradora']['id']==linked['id'] for x in result['items']))
            check('ui_no_frontend_exceptions',not p.exceptions,str(p.exceptions)[:200])
        finally: await b.close()
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen('http://127.0.0.1:5291',timeout=1):break
            except OSError:time.sleep(.2)
        asyncio.run(browser())
    finally:
        subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True);proc.wait(timeout=20);log.close()
        (OUT/'FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,stopped=proc.poll() is not None,purpose='fiscal-disposable-ui')),encoding='utf-8')
