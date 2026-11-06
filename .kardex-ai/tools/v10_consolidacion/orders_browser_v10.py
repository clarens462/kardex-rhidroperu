"""Server pagination exercised through the existing CDP driver and real disposable API."""
import asyncio, importlib.util, json, subprocess, time, urllib.request
from pathlib import Path
OUT=Path('D:/KardexCierreFuncionalV10');BASE=Path('D:/KardexIntegracionV10')

def run(c,h,check,order):
    spec=importlib.util.spec_from_file_location('orders_cdp',Path('D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py'));cdp=importlib.util.module_from_spec(spec);spec.loader.exec_module(cdp)
    config=OUT/'vite.functional.mjs';config.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:5291,strictPort:true,proxy:{'/api':'http://127.0.0.1:8041'}}};",encoding='utf-8')
    log=(OUT/'VITE_ORDERS.log').open('w');proc=subprocess.Popen(['node',str(BASE/'frontend/node_modules/vite/bin/vite.js'),'preview','--config',str(config)],cwd=BASE/'frontend',stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    (OUT/'ORDERS_FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,purpose='orders-disposable-ui',api=8041,fixture=str(OUT/'orders_focus.py'))),encoding='utf-8')
    async def test():
        b=cdp.Browser(OUT/'descargas_catalogo');await b.start()
        try:
            p=await b.new_page();await p.viewport(1440,900,False);await p.goto('http://127.0.0.1:5291/login');await p.type("document.querySelector('#login-username')",c.cfg['administrador']['usuario']);await p.type("document.querySelector('#login-password')",c.leer('admin.txt'));await p.click("document.querySelector('button[type=submit]')");await p.wait("location.pathname!='/login'")
            await p.goto('http://127.0.0.1:5291/almacen/compras?seccion=ordenes')
            await p.wait("document.querySelector('.ordenes-compra-card')?.innerText.includes("+json.dumps(order['codigo'])+") && !document.querySelector('.ordenes-compra-card [aria-busy=true]')",timeout=120)
            check('ui_order_from_requirement_105_visible',True)
            check('ui_queries_requirement_second_page',any('offset=100' in url and status==200 for status,url in p.responses))
            for w,hh in [(1440,900),(375,812)]:
                await p.viewport(w,hh,w==375);await p.screenshot(OUT/f'ordenes-volumen-{w}.png');check(f'ui_orders_volume_no_overflow_{w}',not(await p.overflow())['over'])
            check('ui_orders_volume_no_exceptions',not p.exceptions)
        except BaseException as error:
            (OUT/'ORDERS_BROWSER_ERROR.json').write_text(json.dumps(dict(error=str(error),text=await p.eval('document.body.innerText'),exceptions=p.exceptions),ensure_ascii=False,indent=1),encoding='utf-8')
            await p.screenshot(OUT/'ordenes-error.png');raise
        finally:await b.close()
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen('http://127.0.0.1:5291',timeout=1):break
            except OSError:time.sleep(.2)
        asyncio.run(test())
    finally:subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True);proc.wait(timeout=20);log.close();(OUT/'ORDERS_FRONTEND_RECEIPT.json').write_text(json.dumps(dict(pid=proc.pid,port=5291,stopped=proc.poll() is not None)),encoding='utf-8')
