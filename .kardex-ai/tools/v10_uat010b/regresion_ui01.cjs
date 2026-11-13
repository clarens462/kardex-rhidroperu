// UAT-010B-UI-01: regresión focalizada y de solo lectura de la pantalla Áreas tras corregir el selector de excepciones.
// Teclado y foco en el selector, Escape, calidad y scroll del diálogo (auditores existentes), lista de productos sin cambios. No guarda nada.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8');
fs.mkdirSync(OUT, { recursive: true });
const R = [];
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + JSON.stringify(info).slice(0, 300) : ''); }

async function sesion(browser, w, h) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 500, isMobile: w < 500 });
  await ctx.addInitScript(AUDITOR);
  const p = await ctx.newPage(); p.setDefaultTimeout(60000); p.__errores = []; p.on('pageerror', e => p.__errores.push(String(e).slice(0, 200)));
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
  await p.goto(BASE + '/maestros/areas'); await p.locator('.ar-lista table').waitFor();
  return { ctx, p };
}
async function abrirExcepcion(p) {
  await p.locator('tr.fila', { has: p.locator('strong', { hasText: /^Logística y almacén$/ }) }).click();
  await p.getByRole('tab', { name: 'Requerimientos' }).click();
  const boton = p.getByRole('button', { name: 'Agregar excepción' }); await boton.click();
  const d = p.locator('dialog.ar-dlg[open]'); await d.waitFor(); await d.locator('input[name=ar-exc]').first().waitFor(); return d;
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  try {
    for (const [w, h] of [[1440, 900], [1024, 768], [390, 844]]) {
      const { ctx, p } = await sesion(browser, w, h), id = String(w);
      const d = await abrirExcepcion(p), buscador = d.getByRole('searchbox', { name: 'Buscar usuario' });
      // Varios resultados: navegación con teclado dentro del grupo de radios.
      await buscador.fill('uat'); await p.waitForTimeout(200);
      const n = await d.locator('input[name=ar-exc]').count();
      await buscador.focus(); await p.keyboard.press('Tab');
      const enRadio = await p.evaluate(() => document.activeElement?.getAttribute('name') === 'ar-exc');
      await p.keyboard.press('Space'); const primero = await d.locator('input[name=ar-exc]:checked').count();
      let movio = true;
      if (n > 1) { const antes = await d.locator('input[name=ar-exc]:checked').evaluate(e => e.closest('label').innerText.split('\n')[0]); await p.keyboard.press('ArrowDown');
        const despues = await d.locator('input[name=ar-exc]:checked').evaluate(e => e.closest('label').innerText.split('\n')[0]); movio = antes !== despues; }
      ok(`TECLADO_${id}`, enRadio && primero === 1 && movio, { resultados: n, enRadio, movio });
      const foco = await p.evaluate(() => { const l = document.activeElement?.closest('label'); return l ? getComputedStyle(l).outlineStyle : 'none'; });
      ok(`FOCO_VISIBLE_${id}`, foco === 'solid', { foco });
      // La elegida queda fuera del filtro: se indica cuál es.
      await buscador.fill('zzz-sin-usuario'); await p.waitForTimeout(200);
      ok(`SELECCION_OCULTA_INDICADA_${id}`, await d.getByText(/^Seleccionado:/).isVisible());
      await buscador.fill('');
      // Calidad del diálogo y scroll con los auditores existentes.
      const q = await p.evaluate(() => { const dlg = document.querySelector('dialog[open]'); const nodos = [...dlg.querySelectorAll('*')];
        const cortados = nodos.filter(e => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return r.width > 0 && [...e.childNodes].some(x => x.nodeType === 3 && x.textContent.trim()) && ((e.scrollWidth > e.clientWidth + 1 && s.overflowX !== 'visible') || r.right > innerWidth + 1); }).map(e => e.className || e.tagName);
        return { desborde: document.documentElement.scrollWidth - innerWidth, cortados: cortados.slice(0, 5) }; });
      ok(`CALIDAD_${id}`, q.desborde <= 0 && !q.cortados.length && !p.__errores.length, { ...q, errores: p.__errores });
      const a = await p.evaluate(() => window.__auditarScroll());
      ok(`SCROLL_${id}`, a.hallazgos.length === 0, a.hallazgos.map(x => `${x.tipo}:${x.el}`).join(' ; '));
      await d.screenshot({ path: path.join(OUT, `REGRESION_${id}_varios.png`) });
      // Escape cierra sin cambios y devuelve el foco al botón.
      await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      ok(`ESCAPE_DEVUELVE_FOCO_${id}`, await p.evaluate(() => document.activeElement?.textContent?.trim()) === 'Agregar excepción');
      // La lista de productos (.ar-productos) conserva sus estilos.
      const prod = await p.evaluate(() => { const e = document.createElement('div'); e.className = 'ar-productos'; const l = document.createElement('label'); e.append(l); document.body.append(e);
        const s = getComputedStyle(e), sl = getComputedStyle(l), r = { maxHeight: s.maxHeight, overflow: s.overflowY, gap: s.rowGap, flexShrink: s.flexShrink, labelPadding: sl.padding }; e.remove(); return r; });
      ok(`PRODUCTOS_SIN_CAMBIOS_${id}`, prod.maxHeight === '320px' && prod.overflow === 'auto' && prod.gap === '4px' && prod.labelPadding === '4px 0px', prod);
      await ctx.close();
    }
  } finally { await browser.close(); }
  fs.writeFileSync(path.join(OUT, 'REGRESION_UI01.json'), JSON.stringify({ total: R.length, pass: R.filter(r => r.pass).length, resultados: R }, null, 1));
  console.log(`TOTAL ${R.filter(r => r.pass).length}/${R.length}`);
})().catch(e => { console.error('ERROR', String(e).split('\n')[0]); process.exitCode = 1; });
