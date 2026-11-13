// DEV_UI02 (copia del recorrido del ensayo consolidado): navegación de solo lectura del frontend de la rama UI-02 sobre la base sintética kx_ui02.
// admin.uat visita todas las pantallas a 1440 px y las principales a 390 px; almacen.uat y proveedor.uat las suyas. Por pantalla: carga sin errores JS,
// sin respuestas 5xx de la API, sin desborde horizontal y sin red externa. No pulsa acciones que escriban. Capturas representativas en OUT.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8');
fs.mkdirSync(OUT, { recursive: true });
const R = [];
const ok = (id, pass, info = '') => { R.push({ id, pass: !!pass, info }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + JSON.stringify(info).slice(0, 300) : ''); };
const TODAS = ['/dashboard', '/almacen/compras', '/almacen/entregas', '/almacen/devoluciones', '/almacen/movimientos', '/almacen/stock', '/almacen/reportes', '/almacen/guias',
  '/almacen/gre-externas', '/almacen/ajustes', '/almacen/inventario-fisico', '/documentos', '/auditoria', '/administracion', '/administracion/entregas', '/maestros/areas',
  '/maestros/areas-requerimiento', '/maestros/productos', '/maestros/almacenes', '/maestros/proyectos', '/maestros/proveedores', '/maestros/trabajadores', '/hse/epp', '/hse/trabajadores'];
const MOVIL = ['/dashboard', '/almacen/compras', '/almacen/entregas', '/almacen/stock', '/almacen/reportes', '/documentos', '/maestros/areas'];

async function sesion(browser, usuario, clave, w, h) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 500, isMobile: w < 500 });
  await ctx.addInitScript(AUDITOR);
  const p = await ctx.newPage(); p.setDefaultTimeout(60000);
  p.__err = []; p.__5xx = []; p.__ext = [];
  p.on('pageerror', e => p.__err.push(String(e).slice(0, 160)));
  p.on('response', r => { if (r.status() >= 500) p.__5xx.push(`${r.status()} ${new URL(r.url()).pathname}`); });
  p.on('request', q => { const u = new URL(q.url()); if (!['127.0.0.1', 'localhost'].includes(u.hostname) && !u.hostname.endsWith('kaspersky-labs.com') && u.protocol.startsWith('http')) p.__ext.push(u.hostname); });
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', clave);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
  return { ctx, p };
}
async function visitar(p, ruta, id, captura) {
  p.__err.length = 0; p.__5xx.length = 0;
  await p.goto(BASE + ruta); await p.waitForLoadState('networkidle').catch(() => {}); await p.waitForTimeout(600);
  const m = await p.evaluate(() => ({ desborde: document.documentElement.scrollWidth - innerWidth, h1: document.querySelector('h1')?.textContent?.trim() || '', url: location.pathname,
    error: [...document.querySelectorAll('[role=alert]')].map(e => e.textContent.trim()).filter(Boolean).slice(0, 2) }));
  ok(`${id}${ruta}`, !p.__err.length && !p.__5xx.length && m.desborde <= 0, { ...m, js: p.__err.slice(0, 2), api5xx: p.__5xx.slice(0, 3) });
  if (captura) await p.screenshot({ path: path.join(OUT, `${id}${ruta.replace(/\//g, '_')}.png`) });
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  try {
    let s = await sesion(browser, 'admin.uat', process.env.PW_ADMIN, 1440, 900);
    for (const r of TODAS) await visitar(s.p, r, 'ADMIN_1440', ['/dashboard', '/almacen/reportes', '/maestros/areas', '/documentos'].includes(r));
    ok('ADMIN_1440_SIN_RED_EXTERNA', !s.p.__ext.length, s.p.__ext.slice(0, 3)); await s.ctx.close();
    s = await sesion(browser, 'admin.uat', process.env.PW_ADMIN, 390, 844);
    for (const r of MOVIL) await visitar(s.p, r, 'ADMIN_390', ['/dashboard', '/maestros/areas'].includes(r));
    await s.ctx.close();
    s = await sesion(browser, 'proveedor.uat', process.env.PW_PROVEEDOR, 1440, 900);
    await visitar(s.p, '/proveedor', 'PROVEEDOR_1440', true);
    await s.p.goto(BASE + '/almacen/stock'); await s.p.waitForTimeout(800);
    ok('PROVEEDOR_NO_ENTRA_A_STOCK', !s.p.url().endsWith('/almacen/stock') || !(await s.p.locator('table').count()), { url: s.p.url() });
    await s.ctx.close();
  } finally { await browser.close(); }
  fs.writeFileSync(path.join(OUT, 'E2E_CONSOLIDADO.json'), JSON.stringify({ total: R.length, pass: R.filter(r => r.pass).length, resultados: R }, null, 1));
  console.log(`TOTAL ${R.filter(r => r.pass).length}/${R.length}`);
})().catch(e => { console.error('ERROR', String(e).split('\n')[0]); process.exitCode = 1; });
