// Recorrido básico DESDE EL NAVEGADOR contra la DEMO: inicio de sesión, rótulo DEMO, Productos, Compras, Stock y Entregas con datos ficticios.
// Entorno: PWC, CHROMIUM_EXE, BASE, OUT, U_ADMIN, PW_ADMIN.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT;
const R = []; let n = 0;
const ok = (id, pass, info = '') => { R.push({ id, pass: !!pass, info: String(info).slice(0, 300) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 200) : ''); };
const foto = async (p, nombre) => p.screenshot({ path: path.join(OUT, `${String(++n).padStart(2, '0')}-${nombre}.png`), fullPage: false });
const texto = async p => (await p.locator('body').innerText()).replace(/\s+/g, ' ');

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } }); const p = await ctx.newPage(); p.setDefaultTimeout(60000);
  const errores = []; p.on('pageerror', e => errores.push(e.message));
  await p.goto(BASE + '/login');
  ok('01_rotulo_demo_en_login', await p.getByRole('note').filter({ hasText: 'no tienen validez tributaria' }).isVisible());
  await p.fill('input[name=username]', process.env.U_ADMIN); await p.fill('input[type=password]', process.env.PW_ADMIN);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 30000 }), p.keyboard.press('Enter')]);
  ok('02_login', true); await foto(p, 'inicio');
  const visitas = [['03_productos', '/maestros/productos', /MAT-CEM/], ['04_compras', '/almacen/compras', /F-FICT-B1|Compra|compra/],
                   ['05_stock', '/almacen/stock', /Cemento ficticio/], ['06_entregas', '/almacen/entregas', /Agregar material|Entrega/]];
  for (const [id, ruta, patron] of visitas) {
    await p.goto(BASE + ruta); await p.waitForLoadState('networkidle'); await p.waitForTimeout(600);
    const t = await texto(p); ok(id, patron.test(t), ruta); await foto(p, id.slice(3));
  }
  ok('07_rotulo_demo_tras_navegar', await p.getByRole('note').filter({ hasText: 'DEMO' }).isVisible());
  fs.writeFileSync(path.join(OUT, 'RESULTADOS.json'), JSON.stringify(R, null, 1));
  ok('sin_errores_js', errores.length === 0, errores.join(' | '));
  await browser.close();
  process.exitCode = R.every(r => r.pass) ? 0 : 1;
})().catch(e => { console.error('EXCEPCION', e.message.split('\n')[0]); process.exit(2); });
