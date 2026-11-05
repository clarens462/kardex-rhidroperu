"""Navegador real sobre V10 sintético: lectura, navegación y formularios sin guardar."""
import asyncio
import json
import sys
from pathlib import Path

RZ = Path('D:/proyectos/kardex-rhidroperu')
sys.path[:0] = ['D:/KardexV10Local/herramientas', str(RZ / '.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1')]
from v10 import leer
from cdp import Browser, by_text

OUT = Path('D:/KardexV10Local/evidencia/consolidacion-codex')
OUT.mkdir(exist_ok=True)
BASE = 'http://127.0.0.1:5210'
RESULTS = []


def check(name, value):
    RESULTS.append(dict(name=name, ok=bool(value)))
    print('PASS' if value else 'FAIL', name, flush=True)


async def ready(p):
    await p.wait("!!document.querySelector('.kx main') && !document.querySelector('main').innerText.includes('Cargando')")
    await asyncio.sleep(1)


async def login(p, user):
    await p.goto(BASE + '/login')
    await p.eval('localStorage.clear()')
    await p.goto(BASE + '/login')
    await p.type("document.querySelector('input[placeholder=\"Tu usuario\"]')", user)
    await p.type("document.querySelector('input[placeholder=\"Tu contraseña\"]')", leer(user))
    await p.click("document.querySelector('button[type=submit]')")
    await p.wait("location.pathname !== '/login'")


async def main():
    b = Browser(OUT / 'descargas')
    await b.start()
    p = await b.new_page()
    try:
        await p.viewport(1440, 900, False)
        await login(p, 'admin.v10')
        for width, height in ((1440, 900), (375, 812)):
            await p.viewport(width, height, width == 375)
            for name, route in (('stock', '/almacen/stock'), ('movimientos', '/almacen/movimientos'), ('productos', '/maestros/productos'), ('entregas', '/almacen/entregas')):
                p.exceptions.clear()
                await p.goto(BASE + route)
                await ready(p)
                await p.screenshot(OUT / f'{name}-{width}.png')
                check(f'{name}_{width}_sin_desborde', not (await p.overflow())['over'])
                check(f'{name}_{width}_sin_error_js', not p.exceptions)
                check(f'{name}_{width}_source_sans', 'Source Sans 3' in await p.eval("getComputedStyle(document.querySelector('main')).fontFamily"))
                check(f'{name}_{width}_contenido_desplazable', await p.eval("(()=>{const m=document.querySelector('main');return m.scrollHeight<=m.clientHeight+1||getComputedStyle(m).overflowY!=='hidden'||!!m.querySelector('.kx-page')})()"))
                if name == 'productos':
                    await p.click(by_text('button', 'Ver detalle'))
                    check(f'producto_{width}_panel', await p.eval("!!document.querySelector('.erp-side-panel') && document.activeElement.classList.contains('erp-side-panel')"))
                    await p.screenshot(OUT / f'producto-detalle-{width}.png')
                    await p.send('Input.dispatchKeyEvent', dict(type='keyDown', key='Escape', code='Escape'))
                    await p.wait("!document.querySelector('.erp-side-panel')")
                    check(f'producto_{width}_foco_restituido', await p.eval("document.activeElement.getAttribute('aria-label')?.startsWith('Ver detalle')"))
                    await p.click(by_text('button', '+ Nuevo producto'))
                    await p.wait("!!document.querySelector('dialog[open]')")
                    check(f'producto_{width}_formulario', await p.eval("!!document.querySelector('dialog[open]')"))
                    await p.click("document.querySelector('dialog[open] button[aria-label=\"Cerrar ventana\"]')")
                    await p.wait("!document.querySelector('dialog[open]')")
                if width == 1440 and name in ('stock', 'productos'):
                    selector = '.stockv2-search input' if name == 'stock' else '.products-filters input'
                    await p.type(f'document.querySelector({json.dumps(selector)})', '__SIN_COINCIDENCIAS_CODEX__')
                    if name == 'productos':
                        await p.click("document.querySelector('.products-filters button')")
                    await p.wait("document.querySelector('main').innerText.includes('Sin registros')")
                    check(f'{name}_vacio', True)
                if width == 1440 and name == 'movimientos':
                    await p.goto(BASE + route + '?buscar=__SIN_COINCIDENCIAS_CODEX__')
                    await ready(p)
                    check('movimientos_vacio', await p.eval("document.querySelector('main').innerText.includes('Sin movimientos')"))
            if width == 1440:
                await p.click(by_text('button', 'Contraer menú'))
                check('sidebar_rail', await p.eval("!!document.querySelector('.kx-shell.rail')"))
                await p.click(by_text('button', 'Abrir'))
            else:
                await p.click(by_text('button', 'Más'))
                check('mas_cinco_grupos', await p.eval("document.querySelectorAll('.mas .mgr button[aria-expanded]').length===5"))
                await p.screenshot(OUT / 'mas-375.png')
                await p.click(by_text('.mas button', 'Almacén'))
                await p.click(by_text('.mas a', 'Movimientos'))
                await p.wait("location.pathname==='/almacen/movimientos' && !document.querySelector('.mas')")
                check('mas_navega_y_cierra', True)
        await p.send('Network.setBlockedURLs', dict(urls=['*api/stock?*']))
        await p.goto(BASE + '/almacen/stock')
        await ready(p)
        check('stock_error_accionable', await p.eval("document.querySelector('main').innerText.includes('No se pudo actualizar el stock') && [...document.querySelectorAll('main button')].some(b=>b.textContent.includes('Reintentar'))"))
        await p.send('Network.setBlockedURLs', dict(urls=[]))
        for width, height in ((1440, 900), (375, 812)):
            await p.viewport(width, height, width == 375)
            for route in ('/dashboard', '/almacen/compras', '/hse/epp', '/administracion/perfil'):
                await p.goto(BASE + route)
                await ready(p)
                check(f'shell_{width}_{route}', not (await p.overflow())['over'] and await p.eval("getComputedStyle(document.querySelector('main')).overflowY === 'auto'"))
            await p.goto(BASE + '/dashboard')
            await ready(p)
            await p.screenshot(OUT / f'shell-{width}.png')
        await p.viewport(1440, 900, False)
        for user in ('admin.v10', 'almacen.v10', 'consulta.v10', 'contabilidad.v10', 'hse.v10'):
            await login(p, user)
            await ready(p)
            await p.goto(BASE + '/dashboard')
            await ready(p)
            check(f'{user}_shell', await p.eval("!!document.querySelector('.kx-shell')"))
            check(f'{user}_identidad', await p.eval("!!document.querySelector('.emp')?.textContent.trim()"))
            if user != 'admin.v10':
                check(f'{user}_sin_administracion', await p.eval("![...document.querySelectorAll('aside a')].some(a=>a.pathname==='/administracion')"))
        await login(p, 'proveedor.v10')
        check('proveedor_portal_preservado', await p.eval("location.pathname.startsWith('/proveedor')"))
    finally:
        await b.close()
        (OUT / 'UI.json').write_text(json.dumps(RESULTS, indent=1), encoding='utf-8')
    assert RESULTS and all(x['ok'] for x in RESULTS), 'REGRESION_UI'


if __name__ == '__main__':
    asyncio.run(main())
