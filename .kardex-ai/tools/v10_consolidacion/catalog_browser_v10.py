"""Server pagination exercised through the existing CDP driver and real disposable API."""
import asyncio, importlib.util, json, subprocess, time, urllib.request
from pathlib import Path
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10')

def run(c,h,check,area,warehouse):
    spec=importlib.util.spec_from_file_location('catalog_cdp',Path('D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py'));cdp=importlib.util.module_from_spec(spec);spec.loader.exec_module(cdp)
    config=OUT/'vite.functional.mjs';config.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:5291,strictPort:true,proxy:{'/api':'http://127.0.0.1:8041'}}};",encoding='utf-8')
    log=(OUT/'VITE_CATALOG.log').open('w');proc=subprocess.Popen(['node',str(BASE/'frontend/node_modules/vite/bin/vite.js'),'preview','--config',str(config)],cwd=BASE/'frontend',stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    (OUT/'CATALOG_FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,purpose='catalog-disposable-ui',api=8041,fixture=str(OUT/'catalog_focus.py'))),encoding='utf-8')
    async def test():
        b=cdp.Browser(OUT/'descargas_catalogo');await b.start()
        try:
            p=await b.new_page();await p.viewport(1440,900,False);await p.goto('http://127.0.0.1:5291/login');await p.type("document.querySelector('#login-username')",c.cfg['administrador']['usuario']);await p.type("document.querySelector('#login-password')",c.leer('admin.txt'));await p.click("document.querySelector('button[type=submit]')");await p.wait("location.pathname!='/login'")
            await p.goto('http://127.0.0.1:5291/maestros/productos');await p.wait("!!document.querySelector('.products-filters input')")
            await p.type("document.querySelector('.products-filters input')",'CAT-');await p.click("document.querySelector('.products-filters button')")
            for expected in (1,2,3):
                code=f'CAT-{(expected-1)*50+1:03}'
                await p.wait(f"document.querySelector('.erp-pagination')?.innerText.includes('Página {expected} de 3') && !!document.querySelector('button[aria-label=\"Ver detalle de {code}\"]') && !document.querySelector('.erp-state-loading')",timeout=25)
                await asyncio.sleep(.25)
                if expected<3:await p.click(cdp.by_text('button','Siguiente'))
            await p.wait("document.querySelector('.products-catalog')?.innerText.includes('CAT-101')")
            check('ui_master_page3_product101',True)
            await p.click("document.querySelector('button[aria-label=\"Ver detalle de CAT-101\"]')");await p.wait("!!document.querySelector('[role=dialog],.erp-side-panel') || document.body.innerText.includes('Catálogo sintético 101')")
            for w,hh in [(1440,900),(375,812)]:
                await p.viewport(w,hh,w==375);await p.screenshot(OUT/f'catalogo-pagina3-{w}.png');check(f'ui_catalog_no_overflow_{w}',not(await p.overflow())['over'])
            await p.goto('http://127.0.0.1:5291/almacen/compras?seccion=requerimientos');await p.click(cdp.by_text('button','Nuevo requerimiento'));await p.wait("!!document.querySelector('.nuevo-requerimiento-card select option[value=\""+area+"\"]')")
            await p.select("document.querySelector('.nuevo-requerimiento-card select')",area);await p.select("document.querySelectorAll('.nuevo-requerimiento-card select')[1]",warehouse)
            await p.type("document.querySelector('.nuevo-requerimiento-card input[role=combobox]')",'CAT-')
            for expected in (1,2,3):
                await p.wait(f"document.querySelector('.compra-combobox-popup')?.innerText.includes('Página {expected} de 3') && !document.querySelector('.compra-combobox-popup button:last-child')?.disabled") if expected<3 else await p.wait("document.querySelector('.compra-combobox-popup')?.innerText.includes('CAT-101')")
                if expected<3:await p.click("[...document.querySelectorAll('.compra-combobox-popup button')].find(e=>e.innerText.includes('Siguiente'))")
            await p.click(cdp.by_text('[role=option]','CAT-101'))
            check('ui_req_product101_selected',await p.eval("document.querySelector('.req-selected-table').innerText.includes('CAT-101')"))
            await p.click(cdp.by_text('button','Revisar solicitud'));await p.wait("!!document.querySelector('dialog[open]')");await p.click(cdp.by_text('button','Guardar requerimiento'));await p.wait("!document.querySelector('dialog[open]') && !document.querySelector('.nuevo-requerimiento-card')",timeout=25)
            actual=h.get('/api/requerimientos?limite=100').json()['items'];last=max(actual,key=lambda x:x['id']);detail=h.get(f"/api/requerimientos/{last['id']}").json();wanted=h.get('/api/compras/catalogos/productos?buscar=CAT-101').json()[0]['id'];check('ui_req_product101_persisted',detail['detalles'][0]['producto_id']==wanted)
            check('ui_catalog_no_frontend_exceptions',not p.exceptions)
        except BaseException as error:
            (OUT/'CATALOG_BROWSER_ERROR.json').write_text(json.dumps(dict(error=str(error),text=await p.eval('document.body.innerText'),exceptions=p.exceptions),ensure_ascii=False,indent=1),encoding='utf-8')
            await p.screenshot(OUT/'catalogo-error.png');raise
        finally:await b.close()
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen('http://127.0.0.1:5291',timeout=1):break
            except OSError:time.sleep(.2)
        asyncio.run(test())
    finally:subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True);proc.wait(timeout=20);log.close();(OUT/'CATALOG_FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,stopped=proc.poll() is not None)),encoding='utf-8')
