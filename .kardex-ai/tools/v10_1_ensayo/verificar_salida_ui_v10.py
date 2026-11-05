"""Prueba en navegador real: salida con GRE externa en ensayo y menú de CONSULTA. Chrome sin Internet. Consume una GRE sintética de la demo y deja otras listas para el propietario.
Incluye doble clic y respuesta perdida seguida de reintento. Resultado: evidencia/SALIDA_UI.json y capturas. Uso: verificar_salida_ui_v10.py"""
import asyncio, datetime, json, subprocess, sys, urllib.error, urllib.request
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, 'D:/proyectos/kardex-rhidroperu/.kardex-ai/diagnostics/kardex-commercial-web-gre-v1/browser-v1')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from v10 import *
from cdp import Browser, by_text

BASE = f'http://127.0.0.1:{WEB}'; EV = RAIZ / 'evidencia'; CAP = EV / 'capturas-salida'; CAP.mkdir(parents=True, exist_ok=True); R = {}; RUC = '20400000019'; E = '/api/gre-externas'; HOY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).date().isoformat()
TEXTO = "(document.querySelector('.kx-page')||document.querySelector('main')||document.body).innerText"
PIE = "[...document.querySelectorAll('.dv-pie button')].find(b=>b.offsetParent)"
DESB = 'document.documentElement.scrollWidth-window.innerWidth'
MENU = "[...document.querySelectorAll('aside,nav')].map(n=>n.innerText).join(' ').replace(/\\s+/g,' ')"
def ok(n, c, d=''): R[n] = dict(ok=bool(c), detalle=str(d)[:300]); print('PASS' if c else 'FAIL', n, '' if c else str(d)[:300], flush=True)
def req(m, p, b=None, t=None, tipo='application/json', crudo=None):
    r = urllib.request.Request(f'http://127.0.0.1:{API}{p}', data=crudo if crudo is not None else (None if b is None else json.dumps(b).encode()), method=m, headers={'Content-Type': tipo, **({'Authorization': 'Bearer ' + t} if t else {})})
    try:
        with urllib.request.urlopen(r, timeout=60) as x: return x.status, json.load(x)
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:220]
def token(u): return req('POST', '/api/auth/login', dict(username=u, password=leer(u)))[1]['access_token']
def mp(ruta, campos, cont, t):
    b = 'V10U'; d = b''
    for k, v in campos.items(): d += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    d += f'--{b}\r\nContent-Disposition: form-data; name="archivo"; filename="s.pdf"\r\nContent-Type: application/pdf\r\n\r\n'.encode() + cont + f'\r\n--{b}--\r\n'.encode()
    return req('POST', ruta, t=t, tipo='multipart/form-data; boundary=' + b, crudo=d)
pid = lambda c: int(psql(f"SELECT id FROM productos WHERE codigo='{c}'"))
stock = lambda c: Decimal(psql(f"SELECT coalesce(sum(cantidad),0) FROM stock_almacen WHERE producto_id={pid(c)}"))
def verificada(n, cod, cant, ta, th):
    obra = int(psql('SELECT min(id) FROM proyectos')); st, g = req('POST', E, dict(ruc_emisor=RUC, serie='EG07', correlativo=n, fecha_emision=HOY, fecha_traslado=HOY, proyecto_id=obra, detalles=[dict(producto_id=pid(cod), cantidad=cant)]), ta); assert st == 201, g
    mp(f"{E}/{g['id']}/evidencia", {}, f'%PDF-1.4 GUIA {n}'.encode(), ta); req('POST', f"{E}/{g['id']}/solicitar-verificacion", {}, ta)
    st, v = mp(f"{E}/{g['id']}/verificar", dict(fecha_consulta=HOY, consulta_propia='true', emisor_contrastado='true', traslado_contrastado='true', resultado='VALIDA', observacion='Consulta ficticia: ensayo sin contacto con SUNAT'), f'%PDF-1.4 CONSTANCIA {n}'.encode(), th); assert st == 200, v
    return g['id']
async def listo(p, marca=None, t=20):
    if marca: await p.wait(f"{TEXTO}.includes({json.dumps(marca)})", timeout=t, what=marca)
    await asyncio.sleep(1.2)
async def entrar(p, u):
    await p.goto(BASE + '/login'); await p.eval('localStorage.clear()'); await p.goto(BASE + '/login')
    await p.type("document.querySelector('input[placeholder=\"Tu usuario\"]')", u); await p.type("document.querySelector('input[placeholder=\"Tu contraseña\"]')", leer(u))
    await p.click("document.querySelector('button[type=submit]')"); await p.wait("location.pathname!=='/login' && !!localStorage.getItem('kardex_access_token')", what='login ' + u); await asyncio.sleep(2.5)
async def foto(p, n): await p.screenshot(CAP / f'{n}.png')


async def consulta(p):
    for u, debe in (('admin.v10', True), ('almacen.v10', True), ('consulta.v10', False)):
        await p.viewport(1440, 900, False); await entrar(p, u); await p.goto(BASE + '/dashboard'); await asyncio.sleep(3); m = await p.eval(MENU); t = await p.eval("(document.querySelector('main')||document.body).innerText")
        ok(f'K_{u}_menu_stock', (' Stock ' in m) == debe, m[:160]); ok(f'K_{u}_panel_sin_error_de_aislamiento', 'aislamiento' not in t and 'Indicadores no disponibles' not in t, t[:160])
        if u == 'consulta.v10':
            await foto(p, 'consulta-menu-1440')
            await p.goto(BASE + '/almacen/stock'); await asyncio.sleep(3); t = await p.eval("(document.querySelector('main')||document.body).innerText"); ok('K_consulta_url_directa_causa_real', 'permiso para consultar el stock' in t and 'aislamiento' not in t, t[:220]); await foto(p, 'consulta-stock-url-1440')
            await p.goto(BASE + '/almacen/movimientos'); await asyncio.sleep(3); t = await p.eval("(document.querySelector('main')||document.body).innerText"); ok('K_consulta_conserva_movimientos', 'Movimientos' in t and 'permiso' not in t.lower(), t[:160])
            await p.viewport(375, 812, True); await p.goto(BASE + '/dashboard'); await asyncio.sleep(3); await foto(p, 'consulta-menu-375'); ok('K_consulta_375_sin_desborde', await p.eval(DESB) <= 1)
        else:
            await p.goto(BASE + '/almacen/stock'); await asyncio.sleep(3); t = await p.eval("(document.querySelector('main')||document.body).innerText"); ok(f'K_{u}_lee_stock', 'MAT-CEM' in t, t[:160])


async def salida(p, g1, g2):
    await p.viewport(1440, 900, False); await entrar(p, 'almacen.v10')
    await p.goto(BASE + '/almacen/gre-externas'); await asyncio.sleep(3); await foto(p, 'lista-gre-externas-1440'); t = await p.eval("(document.querySelector('main')||document.body).innerText"); ok('U01_lista_ofrece_revisar_salida', 'Revisar salida de ensayo' in t and 'No equivale a una CDR' in t, t[:200])
    await p.click(f"document.querySelector('a[href$=\"gre={g1}\"]')"); await listo(p, 'Verificada manualmente'); await asyncio.sleep(1.5); await foto(p, 'revision-1440')
    t = await p.eval(TEXTO); num = psql(f"SELECT serie||'-'||correlativo FROM gre_externas WHERE id={g1}")
    ok('U02_muestra_proyecto_y_material', 'Obra Los Pinos' in t and 'MAT-VAL' in t, t[:260]); ok('U03_muestra_serie_y_numero', num in t, t[:200]); ok('U04_muestra_estado_quien_y_cuando', 'Verificada manualmente' in t and 'Verificó' in t and 'Administrador V10' in t and 'Cuándo' in t, t[:300]); plano = ' '.join(t.split()); ok('U05_no_se_presenta_como_cdr', 'no equivale a una CDR' in plano and 'no autoriza un despacho real' in plano, plano[-500:]); ok('U06_datos_bloqueados', await p.eval("!document.querySelector('.entregas-lineas input') && !document.querySelector('.entregas-buscar')"))
    await p.wait("!![...document.querySelectorAll('.dv-pie .sl')].length", timeout=15, what='costo simulado'); ok('U07_muestra_stock_y_efecto', 'Queda' in t or 'queda' in t.lower(), t[:200])
    s0 = stock('MAT-VAL'); await p.click(PIE); await p.wait("!!document.querySelector('dialog[open]')", what='diálogo'); await asyncio.sleep(.6); await foto(p, 'confirmacion-1440'); d = await p.eval("document.querySelector('dialog[open]').innerText"); ok('U08_revision_antes_de_confirmar', 'Confirmar salida de ensayo' in d and num in d and 'No es un despacho real' in d and 'No equivale a una CDR' in d and stock('MAT-VAL') == s0, d[:300])
    # Doble clic sobre confirmar: una sola salida.
    await p.eval("(()=>{const b=[...document.querySelectorAll('dialog[open] button')].find(x=>x.innerText.trim()==='Confirmar salida de ensayo');b.click();b.click();})()"); await listo(p, 'Entrega registrada', 25); await foto(p, 'resultado-1440'); t = await p.eval(TEXTO)
    ok('U09_doble_clic_una_sola_salida', stock('MAT-VAL') == s0 - 3 and psql(f'SELECT count(*) FROM entrega_operaciones WHERE gre_externa_id={g1}') == '1', (s0, stock('MAT-VAL'))); ok('U10_resultado_rotulado', 'Movimiento #' in t and 'Salida de ensayo' in t and 'Sin GRE' not in t, t[:300]); ok('U11_ofrece_anular', 'Anular entrega' in t)
    m = psql(f'SELECT movimiento_id FROM gre_externas WHERE id={g1}'); ok('U12_modo_y_sin_guia_interna', psql(f"SELECT modo_documental FROM entrega_operaciones WHERE gre_externa_id={g1}") == 'GRE_EXTERNA_ENSAYO' and psql(f'SELECT numero_documento IS NULL FROM movimientos WHERE id={m}') == 't')
    # Respuesta perdida a 375 px: el servidor sí procesa; la pantalla no afirma nada y reintentar no crea otra salida.
    await p.viewport(375, 812, True); await p.goto(BASE + f'/almacen/entregas?gre={g2}'); await listo(p, 'Verificada manualmente'); await asyncio.sleep(1.5); await foto(p, 'revision-375'); ok('U20_375_sin_desborde', await p.eval(DESB) <= 1, await p.eval(DESB))
    await p.eval("window.scrollTo(0, document.body.scrollHeight); document.querySelector('aside.pn')?.scrollIntoView({block:'start'})"); await asyncio.sleep(.5); await foto(p, 'revision-gre-375')
    s0 = stock('MAT-CLA'); await p.eval("""(()=>{const o=XMLHttpRequest.prototype.open,s=XMLHttpRequest.prototype.send;window.__corte=1;XMLHttpRequest.prototype.open=function(m,u){this.__m=m;this.__u=u;return o.apply(this,arguments)};XMLHttpRequest.prototype.send=function(){const r=s.apply(this,arguments);if(window.__corte&&this.__m.toUpperCase()==='POST'&&String(this.__u).endsWith('/api/entregas')){this.addEventListener('readystatechange',()=>{if(this.readyState===2&&window.__corte){window.__corte=0;this.abort()}})}return r}})()""")
    await p.click(PIE); await p.wait("!!document.querySelector('dialog[open]')", what='diálogo 375'); await asyncio.sleep(.6); await foto(p, 'confirmacion-375')
    await p.eval("[...document.querySelectorAll('dialog[open] button')].find(x=>x.innerText.trim()==='Confirmar salida de ensayo').click()"); await listo(p, 'No se pudo confirmar si la salida se registró', 25); await foto(p, 'incierto-375'); t = await p.eval(TEXTO)
    ok('U21_estado_incierto_honesto', 'No se pudo confirmar si la salida se registró' in t and 'nunca crea una segunda salida' in t, t[:300]); await asyncio.sleep(2); s1 = stock('MAT-CLA'); ok('U22_el_servidor_si_proceso', s1 == s0 - 2, (s0, s1))
    await p.click(PIE); await p.wait("!!document.querySelector('dialog[open]')", what='diálogo reintento'); await asyncio.sleep(.4); await p.eval("[...document.querySelectorAll('dialog[open] button')].find(x=>x.innerText.trim()==='Confirmar salida de ensayo').click()"); await listo(p, 'Ya estaba registrada', 25); await foto(p, 'resultado-reintento-375'); ok('U23_reintento_sin_otra_salida', stock('MAT-CLA') == s1 and psql(f'SELECT count(*) FROM entrega_operaciones WHERE gre_externa_id={g2}') == '1', stock('MAT-CLA')); ok('U24_375_resultado_sin_desborde', await p.eval(DESB) <= 1)


async def main():
    ta, th = token('almacen.v10'), token('admin.v10'); n = int(psql("SELECT coalesce(max(correlativo),2) FROM gre_externas WHERE serie='EG07'"))
    b = Browser(EV / 'descargas'); await b.start(); p = await b.new_page()
    try:
        await consulta(p)
        subprocess.run([PY, str(HERR / 'control_v10.py'), 'modo-gre', 'externa'], check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
        g1 = verificada(n + 1, 'MAT-VAL', 3, ta, th); g2 = verificada(n + 2, 'MAT-CLA', 2, ta, th); await salida(p, g1, g2)
        # Sin GRE verificadas elegibles fuera de ensayo: comprobado por API en la batería. Quedan dos GRE para el propietario.
        verificada(n + 3, 'MAT-GUA', 4, ta, th); verificada(n + 4, 'MAT-CEM', 6, ta, th)
    except Exception as ex:
        ok('INTERRUMPIDO', False, repr(ex)[:280]); await foto(p, 'interrumpido'); print((await p.eval(TEXTO))[:500])
    finally:
        await b.close()
    (EV / 'SALIDA_UI.json').write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding='utf-8'); f = [k for k, v in R.items() if not v['ok']]; print('TOTAL', len(R) - len(f), '/', len(R), f)


asyncio.run(main())
