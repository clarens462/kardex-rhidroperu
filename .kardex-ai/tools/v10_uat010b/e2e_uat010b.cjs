// UAT-010B E2E: «¿Quién puede pedir a nombre de esta área?» y sus excepciones, contra la instancia DESECHABLE DEV_UAT010B (5311), restaurada a
// respaldos/migrada_uat010b.dump. Política con motivo (Escape no cambia nada), excepción y revocación, Nuevo requerimiento filtrado por el
// servidor para cada sesión (jefe.uat: rol ALMACEN del área Operaciones; contabilidad.uat no tiene Compras en la interfaz), solo lectura, teclado y calidad (desbordes, textos cortados, nombres accesibles, ids, errores JS, red) a 1440,
// 1024 y 390 px. Helpers de sesión, calidad y scroll copiados de e2e_uat010.cjs. Capturas en OUT/capturas.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8');
process.on('unhandledRejection', e => { console.error('UNHANDLED', String(e).slice(0, 300)); process.exitCode = 1; });
const R = []; fs.mkdirSync(path.join(OUT, 'capturas'), { recursive: true });
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info: String(info).slice(0, 500) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); }
const T = 60000, ANTIVIRUS = new Set();
// Espera activa: la vista se recarga después de cada operación.
async function esperar(fn, ms = 15000) { const fin = Date.now() + ms; let v; while (Date.now() < fin) { try { v = await fn(); if (v) return v; } catch { /* reintento */ } await new Promise(r => setTimeout(r, 250)); } return v; }
const captura = (p, nombre) => p.screenshot({ path: path.join(OUT, 'capturas', `${nombre}.png`) });
async function caso(id, fn, p) { try { await fn(); } catch (e) { ok(id, false, 'EXCEPCION ' + e.message.split('\n')[0]); if (p) await captura(p, 'ERROR_' + id).catch(() => {}); } }

async function sesion(browser, viewport, usuario = 'admin.uat', clave = process.env.PW_ADMIN) {
  const ctx = await browser.newContext({ viewport, hasTouch: viewport.width < 500, isMobile: viewport.width < 500 });
  await ctx.addInitScript(AUDITOR);
  const p = await ctx.newPage(); p.setDefaultTimeout(T);
  p.__externas = []; p.on('request', q => { const u = new URL(q.url()); if (u.hostname.endsWith('kaspersky-labs.com')) { ANTIVIRUS.add(u.hostname); return; } if (!['127.0.0.1', 'localhost'].includes(u.hostname) && !u.protocol.startsWith('blob') && !u.protocol.startsWith('data')) p.__externas.push(q.url()); });
  p.__errores = []; p.on('pageerror', e => p.__errores.push(String(e).slice(0, 200)));
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', clave);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: T }), p.keyboard.press('Enter')]);
  return { ctx, p };
}
async function abrir(p, q = '') {
  await p.goto(BASE + '/maestros/areas' + q); await p.getByRole('heading', { name: 'Áreas de la empresa', level: 1 }).waitFor();
  await p.locator('.ar-lista table').waitFor(); if (q.includes('area=')) await p.locator('.ar-panel').waitFor(); await p.waitForTimeout(400);
}
const fila = (p, nombre) => p.locator('tr.fila', { has: p.locator('strong', { hasText: new RegExp(`^${nombre}$`) }) });
const dialogo = p => p.locator('dialog.ar-dlg[open]');
const toast = p => p.locator('.ar-toast').first();
async function elegirArea(p, nombre, tab) {
  await fila(p, nombre).click(); await p.locator('#ar-pt', { hasText: nombre }).waitFor();
  if (tab) { await p.getByRole('tab', { name: tab }).click(); await p.waitForTimeout(300); }
}
// Calidad de página: desborde horizontal, textos cortados, controles sin nombre, ids duplicados, errores JS y red externa.
async function calidad(p, id) {
  const r = await p.evaluate(() => {
    const raiz = [...document.querySelectorAll('.areas-page, dialog[open]')];
    const nodos = raiz.flatMap(x => [...x.querySelectorAll('*')]);
    const visible = e => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; };
    const cortados = nodos.filter(e => visible(e) && !e.closest('.vh') && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())).filter(e => {
      const s = getComputedStyle(e), r = e.getBoundingClientRect();
      return (e.scrollWidth > e.clientWidth + 1 && s.overflowX !== 'visible' && !e.title) || r.right > innerWidth + 1; }).map(e => `${e.className || e.tagName}:${e.textContent.trim().slice(0, 30)}`);
    const sinNombre = nodos.filter(e => e.matches('button, input:not([type=hidden]), select, textarea, [role=tab], [role=switch]') && visible(e)).filter(e => {
      const n = (e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') && document.getElementById(e.getAttribute('aria-labelledby'))?.textContent || e.labels?.[0]?.textContent || e.textContent || e.getAttribute('title') || e.getAttribute('placeholder') || '').trim();
      return !n; }).map(e => e.outerHTML.slice(0, 80));
    const ids = [...document.querySelectorAll('[id]')].map(e => e.id), dup = ids.filter((x, i) => ids.indexOf(x) !== i);
    return { desborde: document.documentElement.scrollWidth - innerWidth, cortados: cortados.slice(0, 5), sinNombre: sinNombre.slice(0, 5), dup: [...new Set(dup)].slice(0, 5) };
  });
  ok('CALIDAD_' + id, r.desborde <= 0 && !r.cortados.length && !r.sinNombre.length && !r.dup.length && !p.__errores.length && !p.__externas.length,
     JSON.stringify({ ...r, errores: p.__errores.slice(0, 2), externas: p.__externas.slice(0, 2) }));
}
async function scroll(p, id) {
  const a = await p.evaluate(() => window.__auditarScroll());
  ok('SCROLL_' + id, a.hallazgos.length === 0, a.hallazgos.map(h => `${h.tipo}:${h.el}`).join(' ; ') || `verticales=${a.verticales.length}`);
}

const LOG = process.env.AREA_LOG || '5', NOMBRE_LOG = 'Logística y almacén';
const radio = (p, nombre) => p.getByRole('radio', { name: new RegExp(nombre) });
async function opcionesArea(p) {
  await p.goto(BASE + '/almacen/compras?seccion=requerimientos'); await p.getByRole('button', { name: 'Nuevo requerimiento' }).click();
  const sel = p.locator('.nuevo-requerimiento-card select').first(); await sel.waitFor();
  await esperar(async () => (await sel.locator('option').count()) > 1);
  return sel.locator('option').evaluateAll(o => o.map(x => x.value).filter(Boolean));
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  console.log('NAVEGADOR', browser.version());
  const cont = await sesion(browser, { width: 1440, height: 900 }, 'jefe.uat', process.env.PW_JEFE);
  const alm = await sesion(browser, { width: 1440, height: 900 }, 'almacen.uat', process.env.PW_ALMACEN);
  await caso('HISTORICO_NUEVO_REQUERIMIENTO', async () => {
    const o = await opcionesArea(cont.p); ok('HISTORICO_OTRA_AREA_VE_ALMACEN', o.includes('ALMACEN'), o.join(','));
  }, cont.p);
  // ---------------------------------------------------------------- Escritorio 1440: política y excepciones
  { const { ctx, p } = await sesion(browser, { width: 1440, height: 900 });
    await caso('POLITICA', async () => {
      await abrir(p, `?area=${LOG}&tab=req`); await captura(p, 'd_01_requerimientos_abierta');
      const solo = radio(p, 'Solo usuarios de esta área');
      ok('RADIO_HABILITADO_Y_APAGADO', await solo.isEnabled() && !(await solo.isChecked()) && await radio(p, 'Cualquier usuario').isChecked());
      ok('YA_NO_DICE_FASE_POSTERIOR', !(await p.locator('.ar-panel').innerText()).includes('fase posterior'));
      await solo.click(); const d = dialogo(p); await d.waitFor();
      ok('DIALOGO_PIDE_MOTIVO', await d.getByRole('button', { name: 'Restringir' }).isDisabled() && (await d.locator('h2').innerText()).includes(NOMBRE_LOG));
      await calidad(p, 'd_dialogo_politica'); await captura(p, 'd_02_dialogo_politica');
      await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      ok('ESCAPE_NO_CAMBIA', !(await solo.isChecked()));
      await solo.click(); await d.waitFor(); await d.locator('#ar-mot').fill('Solo Logística pide a su nombre');
      await d.getByRole('button', { name: 'Restringir' }).click(); await d.waitFor({ state: 'detached' });
      ok('POLITICA_ENCENDIDA', await esperar(() => solo.isChecked()) && await esperar(async () => (await toast(p).innerText()).includes('restringida')));
      await captura(p, 'd_03_restringida'); await calidad(p, 'd_restringida'); await scroll(p, 'd_restringida');
    }, p);
    await caso('EXCEPCION', async () => {
      const boton = p.getByRole('button', { name: 'Agregar excepción' }); await boton.click(); const d = dialogo(p); await d.waitFor();
      await esperar(async () => (await d.locator('input[name=ar-exc]').count()) > 0);
      ok('CANDIDATOS_SIN_MIEMBROS_NI_PROPIA', !(await d.innerText()).includes('almacen.uat ·') && !(await d.innerText()).includes('admin.uat ·'));
      await d.getByRole('searchbox', { name: 'Buscar usuario' }).fill('jefe');
      await d.locator('label.ar-radio', { hasText: 'jefe.uat' }).click();
      ok('OTORGAR_EXIGE_MOTIVO', await d.getByRole('button', { name: 'Otorgar excepción' }).isDisabled());
      await calidad(p, 'd_dialogo_excepcion'); await captura(p, 'd_04_dialogo_excepcion');
      await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      ok('ESCAPE_DEVUELVE_FOCO', await p.evaluate(() => document.activeElement?.textContent?.trim()) === 'Agregar excepción');
      await boton.click(); await d.waitFor(); await esperar(async () => (await d.locator('input[name=ar-exc]').count()) > 0);
      await d.locator('label.ar-radio', { hasText: 'jefe.uat' }).click(); await d.locator('#ar-exc-m').fill('Compras de Operaciones para Logística');
      await d.getByRole('button', { name: 'Otorgar excepción' }).click(); await d.waitFor({ state: 'detached' });
      const lista = p.locator('section[aria-labelledby=ar-exc]');
      ok('EXCEPCION_LISTADA', await esperar(async () => (await lista.innerText()).includes('jefe.uat')));
      await captura(p, 'd_05_excepcion'); await calidad(p, 'd_excepcion');
      const o1 = await opcionesArea(cont.p); ok('CON_EXCEPCION_VE_ALMACEN', o1.includes('ALMACEN'), o1.join(','));
      await lista.getByRole('button', { name: /Revocar la excepción/ }).click(); await d.waitFor(); await d.locator('#ar-mot').fill('Fin del encargo');
      await d.getByRole('button', { name: 'Revocar' }).click(); await d.waitFor({ state: 'detached' });
      ok('EXCEPCION_REVOCADA', await esperar(async () => !(await lista.innerText()).includes('jefe.uat')));
      const o2 = await opcionesArea(cont.p); ok('SIN_EXCEPCION_NO_VE_ALMACEN', !o2.includes('ALMACEN') && o2.includes('OPE-NORTE'), o2.join(','));
      await captura(cont.p, 'd_06_nuevo_requerimiento_filtrado'); await calidad(cont.p, 'd_nuevo_requerimiento');
      const o3 = await opcionesArea(alm.p); ok('MIEMBRO_VE_ALMACEN', o3.includes('ALMACEN'), o3.join(','));
    }, p);
    await ctx.close(); }
  // ---------------------------------------------------------------- Solo lectura (ADMIN sin almacenes.editar)
  { const { ctx, p } = await sesion(browser, { width: 1440, height: 900 }, 'admin2.uat', process.env.PW_ADMIN2);
    await caso('SOLO_LECTURA', async () => {
      await abrir(p, `?area=${LOG}&tab=req`);
      ok('LECTURA_VE_LA_POLITICA', await radio(p, 'Solo usuarios de esta área').isChecked());
      ok('LECTURA_SIN_CONTROLES', await radio(p, 'Solo usuarios de esta área').isDisabled() && await radio(p, 'Cualquier usuario').isDisabled()
         && !(await p.getByRole('button', { name: 'Agregar excepción' }).count()) && !(await p.getByRole('button', { name: /Revocar/ }).count()));
      await captura(p, 'd_07_solo_lectura'); await calidad(p, 'd_solo_lectura');
    }, p); await ctx.close(); }
  // ---------------------------------------------------------------- 1024 y móvil 390
  { const { ctx, p } = await sesion(browser, { width: 1024, height: 768 });
    await caso('ANCHO_1024', async () => { await abrir(p, `?area=${LOG}&tab=req`); await captura(p, 't_01_requerimientos'); await calidad(p, 't_req'); await scroll(p, 't_req'); }, p);
    await ctx.close(); }
  { const { ctx, p } = await sesion(browser, { width: 390, height: 844 });
    await caso('MOVIL', async () => {
      await abrir(p, `?area=${LOG}&tab=req`); await captura(p, 'm_01_requerimientos'); await calidad(p, 'm_req'); await scroll(p, 'm_req');
      await p.getByRole('button', { name: 'Agregar excepción' }).click(); const d = dialogo(p); await d.waitFor();
      await esperar(async () => (await d.locator('input[name=ar-exc]').count()) > 0); await captura(p, 'm_02_dialogo_excepcion'); await calidad(p, 'm_dialogo_excepcion');
      await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      await radio(p, 'Cualquier usuario').click(); await d.waitFor(); await d.locator('#ar-mot').fill('Logística vuelve a estar abierta');
      await captura(p, 'm_03_dialogo_abrir'); await calidad(p, 'm_dialogo_politica');
      await d.getByRole('button', { name: 'Abrir' }).click(); await d.waitFor({ state: 'detached' });
      ok('MOVIL_POLITICA_APAGADA', await esperar(() => radio(p, 'Cualquier usuario').isChecked()));
    }, p); await ctx.close(); }
  const o4 = await opcionesArea(cont.p); ok('APAGADA_VUELVE_AL_HISTORICO', o4.includes('ALMACEN'), o4.join(','));
  await cont.ctx.close(); await alm.ctx.close(); await browser.close();
  const fallos = R.filter(r => !r.pass);
  fs.writeFileSync(path.join(OUT, 'E2E_UAT010B.json'), JSON.stringify({ total: R.length, pass: R.length - fallos.length, fallos, inyeccion_antivirus_local: [...ANTIVIRUS], resultados: R }, null, 1));
  if (ANTIVIRUS.size) console.log('AVISO: el antivirus local inyecta un script en las páginas (no es una petición de Kardex):', [...ANTIVIRUS].join(', '));
  console.log(`TOTAL ${R.length - fallos.length}/${R.length}`); process.exitCode = fallos.length ? 1 : 0;
})();
