// DEV_LAYOUT: pruebas funcionales de solo lectura de la corrección de espaciado. No guarda nada: abre, filtra, desplaza y cierra.
// Menú contraído/expandido (geometría), teclado (enlace de salto y foco visible), pestañas de Compras, «Nuevo requerimiento» con Escape,
// filtros de Documentos y Auditoría, barra fija de Compras al desplazar, portal del proveedor, menú «Más» en móvil; sin errores JS ni 5xx.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT; fs.mkdirSync(OUT, { recursive: true });
const R = []; const ok = (id, pass, info = '') => { R.push({ id, pass: !!pass, info }); console.log(pass ? 'PASS' : 'FAIL', id, pass ? '' : JSON.stringify(info).slice(0, 400)); };
const geo = () => { const a = document.querySelector('.kx-shell > aside'), m = document.querySelector('#main-content'), h = m && [...m.querySelectorAll('h1')].find(e => e.getBoundingClientRect().width > 0);
  return { aside: a ? Math.round(a.getBoundingClientRect().right) : null, main: m ? Math.round(m.getBoundingClientRect().left) : null, h1: h ? Math.round(h.getBoundingClientRect().left - m.getBoundingClientRect().left) : null,
    desborde: document.documentElement.scrollWidth - innerWidth, rail: !!document.querySelector('.kx-shell.rail'),
    padRaiz: m ? parseFloat(getComputedStyle([...m.children].find(e => !e.matches('.ta')) || m).paddingLeft) : null }; };
const margenOk = g => g.h1 >= 20 && g.padRaiz === 20;

async function sesion(b, u, pw, w, h) {
  const ctx = await b.newContext({ viewport: { width: w, height: h }, isMobile: w < 600, hasTouch: w < 600 }); const p = await ctx.newPage(); p.setDefaultTimeout(30000);
  p.__err = []; p.__5xx = [];
  p.on('pageerror', e => p.__err.push(String(e).slice(0, 160))); p.on('response', r => { if (r.status() >= 500) p.__5xx.push(`${r.status()} ${new URL(r.url()).pathname}`); });
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', u); await p.fill('input[type=password]', pw);
  await Promise.all([p.waitForURL(x => !x.pathname.startsWith('/login')), p.keyboard.press('Enter')]); return { ctx, p };
}
const ir = async (p, r) => { await p.goto(BASE + r); await p.waitForLoadState('networkidle').catch(() => {}); await p.waitForTimeout(400); };

(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  try {
    let { ctx, p } = await sesion(b, 'admin.uat', process.env.PW_ADMIN, 1440, 900);
    // 1. Menú contraído y expandido
    const rutas = ['/dashboard', '/almacen/compras?seccion=registro', '/documentos', '/auditoria'];
    await ir(p, '/dashboard'); await p.click('.nvb'); await p.waitForTimeout(300);
    const contraido = {}; for (const r of rutas) { await ir(p, r); contraido[r] = await p.evaluate(geo); }
    ok('menu_contraido_contenido_a_20px', Object.values(contraido).every(g => g.rail && g.aside === 56 && g.main === 56 && margenOk(g) && g.desborde <= 0), contraido);
    await p.click('.nvb'); await p.waitForTimeout(300);
    const expandido = {}; for (const r of rutas) { await ir(p, r); expandido[r] = await p.evaluate(geo); }
    ok('menu_expandido_contenido_a_20px', Object.values(expandido).every(g => !g.rail && g.aside === 216 && g.main === 216 && margenOk(g) && g.desborde <= 0), expandido);
    // 2. Teclado: enlace de salto y foco visible
    await ir(p, '/almacen/compras?seccion=registro'); await p.keyboard.press('Tab');
    const primerTab = await p.evaluate(() => document.activeElement && document.activeElement.className);
    await p.focus('a.skip-link'); const salto = await p.evaluate(() => { const e = document.activeElement; return e.className + (e.getBoundingClientRect().top >= 0 ? ' visible' : ' oculto'); });
    await p.keyboard.press('Enter'); await p.waitForTimeout(200);
    const enMain = await p.evaluate(() => document.activeElement && document.activeElement.id);
    ok('teclado_enlace_de_salto_al_contenido', String(salto) === 'skip-link visible' && enMain === 'main-content', { primerTab, salto, enMain });
    let foco = null; for (let i = 0; i < 6; i++) { await p.keyboard.press('Tab'); foco = await p.evaluate(() => { const e = document.activeElement, s = getComputedStyle(e), m = document.querySelector('#main-content').getBoundingClientRect();
      return { tag: e.tagName, texto: (e.textContent || '').trim().slice(0, 30), outline: s.outlineStyle + ' ' + s.outlineWidth, dentro: e.getBoundingClientRect().left >= m.left + 19 }; }); if (foco.tag === 'BUTTON') break; }
    ok('teclado_foco_visible_dentro_del_contenido', foco && foco.outline.startsWith('solid') && foco.dentro, foco);
    // 3. Pestañas de Compras
    const tabs = {}; for (const t of ['Nueva compra', 'Historial', 'Requerimientos', 'Cotizaciones', 'Órdenes']) {
      await p.getByRole('navigation', { name: 'Secciones de compras' }).getByRole('button', { name: t, exact: true }).click(); await p.waitForLoadState('networkidle').catch(() => {}); await p.waitForTimeout(300);
      tabs[t] = { ...(await p.evaluate(geo)), actual: await p.evaluate(() => document.querySelector('.compras-tabs [aria-current=page]')?.textContent.trim()) }; }
    ok('compras_pestanas_navegan_con_margen', Object.entries(tabs).every(([t, g]) => g.actual === t && g.h1 === 20 && g.desborde <= 0), tabs);
    // 4. Nuevo requerimiento: formulario guiado en línea; se vuelve con «Volver al listado» sin escribir nada
    await ir(p, '/almacen/compras?seccion=requerimientos'); await p.getByRole('button', { name: 'Nuevo requerimiento' }).click(); await p.waitForTimeout(600);
    const form = await p.evaluate(() => { const c = document.querySelector('.nuevo-requerimiento-card'), m = document.querySelector('#main-content'); if (!c) return null; const r = c.getBoundingClientRect(), mr = m.getBoundingClientRect();
      return { izq: Math.round(r.left - mr.left), der: Math.round(mr.left + m.clientWidth - r.right), foco: document.activeElement && document.activeElement.textContent.trim() }; });
    await p.getByRole('button', { name: 'Volver al listado' }).click(); await p.waitForTimeout(500);
    const lista = await p.evaluate(() => !document.querySelector('.nuevo-requerimiento-card') && !!document.querySelector('.req-page'));
    ok('nuevo_requerimiento_formulario_en_margen_y_volver', form && form.izq >= 20 && form.der >= 20 && form.foco === 'Nuevo requerimiento' && lista, { form, lista });
    // 5. Barra inferior de Compras al desplazar (ventana baja)
    await p.setViewportSize({ width: 1280, height: 600 }); await ir(p, '/almacen/compras?seccion=registro');
    await p.evaluate(() => { const m = document.querySelector('#main-content'); m.scrollTop = m.scrollHeight; }); await p.waitForTimeout(300);
    const barra = await p.evaluate(() => { const b = document.querySelector('.compras-bottom-bar'), m = document.querySelector('#main-content'); if (!b) return null; const r = b.getBoundingClientRect(), mr = m.getBoundingClientRect();
      return { izq: Math.round(r.left - mr.left), der: Math.round(mr.left + m.clientWidth - r.right), abajo: Math.round(innerHeight - r.bottom), visible: r.bottom <= innerHeight + 1 && r.top >= 0 }; });
    ok('compras_barra_inferior_alineada_al_contenido', barra && barra.visible && barra.izq === 20 && barra.der === 20, barra);
    await p.setViewportSize({ width: 1440, height: 900 });
    // 6. Filtros de Documentos
    p.__err.length = 0; p.__5xx.length = 0; await ir(p, '/documentos');
    const busq = p.locator('.documentos-search input').first(); await busq.fill('ZZZ-SIN-RESULTADOS'); await p.waitForTimeout(800);
    const vacio = await p.evaluate(() => /sin resultados|no hay|ningún|ninguna|no se encontr/i.test(document.querySelector('#main-content').innerText));
    await busq.fill(''); const fechas = p.locator('.documentos-date input'); const nf = await fechas.count(); if (nf) { await fechas.first().fill('2026-01-01'); await p.waitForTimeout(600); }
    ok('documentos_filtros_operan', vacio && !p.__err.length && !p.__5xx.length, { vacio, fechas: nf, js: p.__err, e5: p.__5xx });
    // 7. Filtros de Auditoría
    p.__err.length = 0; p.__5xx.length = 0; await ir(p, '/auditoria');
    await p.getByLabel('Acción exacta').fill('LOGIN'); await p.getByRole('button', { name: 'Aplicar filtros' }).click(); await p.waitForLoadState('networkidle').catch(() => {}); await p.waitForTimeout(500);
    await p.getByRole('button', { name: 'Limpiar filtros' }).click(); await p.waitForTimeout(400);
    const limpio = await p.getByLabel('Acción exacta').inputValue();
    ok('auditoria_filtros_aplican_y_limpian', limpio === '' && !p.__err.length && !p.__5xx.length, { limpio, js: p.__err, e5: p.__5xx });
    await ctx.close();
    // 8. Portal del proveedor y permisos visuales
    ({ ctx, p } = await sesion(b, 'proveedor.uat', process.env.PW_PROVEEDOR, 1440, 900));
    const prov = { url: new URL(p.url()).pathname, ...(await p.evaluate(geo)), menu: await p.evaluate(() => [...document.querySelectorAll('.kx-shell > aside a, .kx-shell > aside button')].map(e => e.textContent.trim()).filter(Boolean)) };
    await ir(p, '/almacen/compras'); const bloqueado = new URL(p.url()).pathname !== '/almacen/compras' || await p.evaluate(() => !document.querySelector('.compras-page'));
    ok('proveedor_portal_sin_modulos_internos', bloqueado && !prov.menu.some(t => /Compras|Stock|Auditor/.test(t)) && !p.__err.length, prov);
    await ctx.close();
    // 9. Móvil: menú «Más» y margen 16 px
    ({ ctx, p } = await sesion(b, 'admin.uat', process.env.PW_ADMIN, 390, 844));
    await ir(p, '/documentos'); const g1 = await p.evaluate(geo);
    await p.getByRole('button', { name: 'Más' }).click(); await p.waitForTimeout(300); const mas = await p.evaluate(() => !!document.querySelector('.mas') && document.querySelector('#main-content').hidden);
    await p.getByRole('button', { name: 'Más' }).click(); await p.waitForTimeout(300); const vuelve = await p.evaluate(() => !document.querySelector('#main-content').hidden);
    ok('movil_margen_16_y_menu_mas', g1.h1 === 16 && g1.desborde <= 0 && mas && vuelve && !p.__err.length, { g1, mas, vuelve });
    await ctx.close();
  } finally { await b.close(); }
  fs.writeFileSync(path.join(OUT, 'funcional_layout.json'), JSON.stringify(R, null, 1));
  console.log(`TOTAL ${R.length} PASS ${R.filter(r => r.pass).length} FAIL ${R.filter(r => !r.pass).length}`);
})().catch(e => { console.error(e); process.exit(2); });
