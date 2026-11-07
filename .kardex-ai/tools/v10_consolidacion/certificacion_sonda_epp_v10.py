"""Sonda mínima: ¿la selección de trabajador en 'Dotación y entregas' se pierde tras venir de 'Devoluciones e inspección'?
Distingue carrera del ejecutor (selección aplicada al panel saliente) de defecto del producto. Instalación E8 desechable propia; solo lectura en UI."""
import asyncio, importlib.util, json, subprocess, time, urllib.request
from pathlib import Path
from epp_fixture_v10 import contexto, preparar, OUT, BASE
m, a9 = contexto('epp-sonda-seleccion'); c = None; R = {}; proc = None
try:
    assert not m.raiz('a').exists() and not m.abierto(55481); assert m.instalar('a')
    c = a9.Cliente('a'); c.arrancar(); f = preparar(c, a9)
    spec = importlib.util.spec_from_file_location('sonda_cdp', 'D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1/cdp.py'); cdp = importlib.util.module_from_spec(spec); spec.loader.exec_module(cdp)
    cfg = OUT / 'vite.sonda.mjs'; cfg.write_text("export default {root:'D:/KardexIntegracionV10/frontend',preview:{host:'127.0.0.1',port:5294,strictPort:true,proxy:{'/api':'http://127.0.0.1:" + str(c.api) + "'}}};", encoding='utf-8')
    log = (OUT / 'VITE_SONDA.log').open('w'); proc = subprocess.Popen(['node', str(BASE / 'frontend/node_modules/vite/bin/vite.js'), 'preview', '--config', str(cfg)], cwd=BASE / 'frontend', stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(80):
        try:
            with urllib.request.urlopen('http://127.0.0.1:5294', timeout=1): break
        except OSError: time.sleep(.25)
    selector = "[...document.querySelectorAll('label')].find(e=>e.innerText.startsWith('Trabajador')).querySelector('select')"
    todos = "[...document.querySelectorAll('label')].filter(e=>e.innerText.startsWith('Trabajador')).map(e=>({value:e.querySelector('select')?.value,conectado:e.isConnected,visible:e.getClientRects().length>0}))"
    async def probar():
        b = cdp.Browser(OUT / 'descargas')
        for _ in range(3):
            try: await b.start(); break
            except PermissionError: await asyncio.sleep(1)
        try:
            p = await b.new_page(); await p.viewport(375, 812, True); await p.goto('http://127.0.0.1:5294/login')
            await p.type("document.querySelector('#login-username')", c.cfg['administrador']['usuario']); await p.type("document.querySelector('#login-password')", c.leer('admin.txt'))
            await p.click("document.querySelector('button[type=submit]')"); await p.wait("location.pathname!='/login'")
            for ancho in (1440, 375):
                await p.viewport(ancho, 900 if ancho == 1440 else 812, ancho == 375)
                await p.goto('http://127.0.0.1:5294/hse/epp?tab=devoluciones'); await p.wait(selector + "?.options.length>1"); R[f'devoluciones_{ancho}_antes'] = await p.eval(todos)
                await p.select(selector, str(f['workers'][0]['id'])); await asyncio.sleep(3)
                R[f'devoluciones_{ancho}_despues'] = await p.eval(todos); R[f'devoluciones_{ancho}_trazabilidad_visible'] = await p.eval("document.body.innerText.includes('Entregas y lotes originales')")
                R[f'devoluciones_{ancho}_texto'] = (await p.eval('document.body.innerText'))[:400]
            (OUT / 'SONDA_SELECCION.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
            await p.viewport(1440, 900, False); await p.goto('http://127.0.0.1:5294/hse/epp?tab=devoluciones'); await p.wait(selector + "?.options.length>1"); await p.select(selector, str(f['workers'][0]['id']))
            await p.wait("document.body.innerText.includes('Entregas y lotes originales')")
            boton = "[...document.querySelectorAll('button')].find(e=>e.innerText.trim()==='Dotación y entregas')"
            for intento in ('inmediato_como_ejecutor', 'tras_estabilizar'):
                await p.click(boton)
                if intento == 'tras_estabilizar': await asyncio.sleep(2)
                await p.wait(selector + "?.options.length>1"); R[intento + '_paneles_antes'] = await p.eval(todos)
                await p.select(selector, str(f['workers'][1]['id'])); await asyncio.sleep(3)
                R[intento + '_paneles_despues'] = await p.eval(todos); R[intento + '_dotacion_visible'] = await p.eval("!document.body.innerText.includes('Selecciona un trabajador')")
                await p.goto('http://127.0.0.1:5294/hse/epp?tab=devoluciones'); await p.wait(selector + "?.options.length>1"); await p.select(selector, str(f['workers'][0]['id'])); await p.wait("document.body.innerText.includes('Entregas y lotes originales')")
            # Mismo paso en móvil 375 (donde falla la suite), con distintas esperas tras cambiar de pestaña.
            await p.viewport(375, 812, True)
            # Traza de identidad del <select> cada 100 ms tras el cambio de pestaña (detecta desmontajes/remontajes).
            await p.goto('http://127.0.0.1:5294/hse/epp?tab=devoluciones'); await p.wait(selector + "?.options.length>1"); await p.select(selector, str(f['workers'][0]['id'])); await asyncio.sleep(2)
            await p.click(boton); traza = []; t0 = time.monotonic()
            while time.monotonic() - t0 < 6:
                traza.append([round(time.monotonic() - t0, 2), await p.eval("""(()=>{const l=[...document.querySelectorAll('label')].filter(e=>e.innerText.startsWith('Trabajador'));
                    return l.map(e=>{const s=e.querySelector('select');if(s&&!s.dataset.sonda)s.dataset.sonda=String(Math.random()).slice(2,8);return s?s.dataset.sonda+':'+s.options.length+':'+s.value:'sin-select'}).join('|')||'ninguno'})()"""), await p.eval("location.search")])
                await asyncio.sleep(.1)
            R['traza_movil'] = [x for i, x in enumerate(traza) if i == 0 or x[1:] != traza[i - 1][1:]]
            for espera in (1.5, 5):
                await p.goto('http://127.0.0.1:5294/hse/epp?tab=devoluciones'); await p.wait(selector + "?.options.length>1"); await p.select(selector, str(f['workers'][0]['id'])); await asyncio.sleep(2)
                await p.click(boton); await asyncio.sleep(espera); await p.wait(selector + "?.options.length>1")
                R[f'movil_{espera}_antes'] = await p.eval(todos); ok = await p.eval(f"""(()=>{{try{{const el={selector};Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(el,'{f['workers'][1]['id']}');el.dispatchEvent(new Event('change',{{bubbles:true}}));return el.value}}catch(e){{return 'SIN_SELECT'}}}})()""")
                R[f'movil_{espera}_valor_tras_change'] = ok; await asyncio.sleep(3)
                R[f'movil_{espera}_despues'] = await p.eval(todos); R[f'movil_{espera}_dotacion_visible'] = await p.eval("!document.body.innerText.includes('Selecciona un trabajador')")
                R[f'movil_{espera}_texto'] = (await p.eval('document.body.innerText'))[-700:]
            await p.screenshot(OUT / 'sonda-movil-375.png')
            R['excepciones'] = p.exceptions
        finally: await b.close()
    asyncio.run(probar())
finally:
    if proc: subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True)
    if c: c.parar()
    R['limpieza'] = m.detener_y_borrar('a'); (OUT / 'SONDA_SELECCION.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf-8'); print(json.dumps(R, ensure_ascii=False, default=str))
