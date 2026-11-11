// UAT-009 E2E del módulo Reportes contra la instancia DESECHABLE DEV_UAT009 (5290), restaurada a la sembrada (demo + histórico ficticio may-nov 2026).
// MODO=antes: solo capturas y auditoría de scroll (sirve para el código anterior). MODO=despues: además, el dashboard nuevo (KPI con comparativo, gráfico con
// tooltip por puntero y teclado, rankings con participación, flujo valorizado, lectura ejecutiva, estados vacío y parcial, filtros, exportación).
// Viewports 1920, 1440, 1366 y 375. Contraseñas por entorno (DPAPI). Sin peticiones externas.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8'), MODO = process.env.MODO || 'despues';
const PREF = MODO === 'antes' ? 'ANTES' : 'DESPUES';
process.on('unhandledRejection', e => { console.error('UNHANDLED', String(e).slice(0, 300)); process.exitCode = 1; });
const R = []; fs.mkdirSync(path.join(OUT, 'capturas'), { recursive: true });
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info: String(info).slice(0, 500) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); }
async function caso(id, fn, p) { try { await fn(); } catch (e) { ok(id, false, 'EXCEPCION ' + e.message.split('\n')[0]); if (p) await captura(p, 'ERROR_' + id).catch(() => {}); } }
const T = 60000;
const captura = (p, nombre, completa = false) => p.screenshot({ path: path.join(OUT, 'capturas', `${PREF}_${nombre}.png`), fullPage: completa });
// Kardex desplaza el contenedor principal, no el documento: la página completa se captura por tramos.
async function tramos(p, nombre) {
  const n = await p.evaluate(() => { const m = [...document.querySelectorAll('*')].find(e => e.scrollHeight > e.clientHeight + 4 && /(auto|scroll)/.test(getComputedStyle(e).overflowY) && e.clientHeight > innerHeight * .5) || document.scrollingElement;
    window.__rpScroll = m; m.scrollTop = 0; return Math.min(8, Math.ceil(m.scrollHeight / (m.clientHeight * .9))); });
  for (let i = 0; i < n; i++) {
    await p.evaluate(i => { const m = window.__rpScroll; m.scrollTop = i * m.clientHeight * .9; }, i); await p.waitForTimeout(150);
    await captura(p, `${nombre}_${String(i + 1).padStart(2, '0')}`);
  }
  await p.evaluate(() => { window.__rpScroll.scrollTop = 0; });
}
async function auditar(p, id) {
  await p.waitForTimeout(400); const a = await p.evaluate(() => window.__auditarScroll());
  const ancho = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  ok('SCROLL_' + id, a.hallazgos.length === 0 && ancho <= 0, (a.hallazgos.map(h => `${h.tipo}:${h.el}`).join(' ; ') || `verticales=${a.verticales.length}`) + ` desborde_horizontal=${ancho}`);
}
async function sesion(browser, viewport) {
  const ctx = await browser.newContext({ viewport, hasTouch: viewport.width < 500, isMobile: viewport.width < 500, acceptDownloads: true });
  await ctx.addInitScript(AUDITOR);
  const p = await ctx.newPage(); p.setDefaultTimeout(T);
  p.__externas = []; p.on('request', q => { const u = new URL(q.url()); if (!['127.0.0.1', 'localhost'].includes(u.hostname) && !u.protocol.startsWith('blob') && !u.protocol.startsWith('data')) p.__externas.push(q.url()); });
  p.__errores = []; p.on('pageerror', e => p.__errores.push(String(e).slice(0, 200)));
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: T }), p.keyboard.press('Enter')]);
  return { ctx, p };
}
const listo = p => p.waitForFunction(() => !document.body.innerText.includes('Generando reporte') && !document.body.innerText.includes('Actualizando reporte'), null, { timeout: T });
async function periodo(p, desde, hasta) {
  const f = p.locator('form.reportes-filters');
  await f.locator('input[type=date]').nth(0).fill(desde); await f.locator('input[type=date]').nth(1).fill(hasta);
  await f.getByRole('button', { name: 'Aplicar' }).click(); await p.waitForTimeout(300); await listo(p);
}
// Textos cortados: elementos con texto propio cuyo contenido no cabe y no tienen title que lo complete.
const cortados = p => p.evaluate(() => [...document.querySelectorAll('.reportes-page *')].filter(e => {
  if (!e.childNodes.length || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) return false;
  const s = getComputedStyle(e); if (s.display === 'none' || s.visibility === 'hidden' || e.closest('details:not([open])')) return false;
  const r = e.getBoundingClientRect(); if (r.width <= 2) return false;  // texto solo para lectores de pantalla
  return (e.scrollWidth > e.clientWidth + 1 && s.overflowX !== 'visible' && !e.title) || r.right > innerWidth + 1;
}).map(e => `${e.getAttribute('class') || e.tagName}:${e.textContent.trim().slice(0, 30)}`).slice(0, 6));

(async () => {
  const browser = process.env.CHROMIUM_EXE ? await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true }) : await chromium.launch({ channel: 'msedge', headless: true });
  console.log('NAVEGADOR', browser.version(), 'MODO', MODO);
  for (const [w, h] of [[1920, 1080], [1440, 900], [1366, 768], [375, 812]]) {
    const { ctx, p } = await sesion(browser, { width: w, height: h });
    await caso(`REPORTES_${w}`, async () => {
      await p.goto(BASE + '/almacen/reportes'); await listo(p);
      await periodo(p, '2026-05-01', '2026-11-10');
      await tramos(p, `${w}`); await auditar(p, `REPORTES_${w}`);
      const c = await cortados(p); ok(`SIN_TEXTOS_CORTADOS_${w}`, c.length === 0, c.join(' | '));
      if (MODO !== 'antes') {
        const kpis = p.locator('.rp-kpi');
        ok(`KPI_SEIS_TARJETAS_${w}`, await kpis.count() === 6);
        const filas = await kpis.evaluateAll(es => es.map(e => Math.round(e.getBoundingClientRect().top)));
        const alturas = await kpis.evaluateAll(es => es.map(e => Math.round(e.getBoundingClientRect().height)));
        // Tarjetas alineadas: las de una misma fila comparten borde superior y altura.
        const porFila = {}; filas.forEach((t, i) => (porFila[t] = porFila[t] || []).push(alturas[i]));
        ok(`KPI_ALINEADAS_${w}`, Object.values(porFila).every(a => Math.max(...a) - Math.min(...a) <= 1), JSON.stringify(porFila));
        if (w >= 1366) {
          const r = await p.locator('.rp-ranking').evaluateAll(es => es.map(e => [Math.round(e.getBoundingClientRect().top), Math.round(e.getBoundingClientRect().height)]));
          ok(`RANKINGS_MISMA_FILA_Y_ALTURA_${w}`, r.length === 3 && new Set(r.map(x => x[0])).size === 1 && new Set(r.map(x => x[1])).size === 1, JSON.stringify(r));
        }
      }
    }, p);
    if (MODO !== 'antes' && w === 1440) {
      await caso('DASHBOARD_CONTENIDO', async () => {
        const t = await p.locator('.reportes-page').textContent();  // textContent: los títulos de KPI se muestran en mayúsculas por CSS
        ok('KPI_ETIQUETAS', ['Compras del periodo', 'Consumo neto', 'Tasa de devolución', 'Cobertura por compras', 'Brecha compras − consumo', 'Movimientos'].every(x => t.includes(x)), t.slice(0, 200));
        ok('PERIODO_Y_COMPARACION_VISIBLES', /01\/05\/2026/.test(t) && /Comparado con/.test(t));
        ok('FLUJO_VALORIZADO', /Apertura/.test(t) && /Entregas/.test(t) && await p.locator('.rp-flujo-barra').count() === 2);
        ok('STOCK_FINAL_NO_INVENTADO', /stock final/i.test(t));
        ok('RANKINGS', ['Proyectos con mayor consumo', 'Productos de mayor impacto', 'Principales proveedores'].every(x => t.includes(x)) && (await p.locator('.rp-barra').count()) >= 10);
        ok('PARTICIPACION_PORCENTUAL', (await p.locator('.rp-ranking .rp-share').count()) >= 8);
        ok('LECTURA_EJECUTIVA', (await p.locator('.rp-insights li').count()) >= 3);
        // Gráfico: barras de compras, línea de consumo, leyenda, mes parcial y tooltip por puntero y teclado.
        const g = p.locator('.rp-tendencia');
        ok('GRAFICO_SERIES', await g.locator('.rp-bar').count() === 7 && await g.locator('.rp-linea').count() === 1 && /Compras/.test(await g.locator('.rp-leyenda').innerText()));
        ok('GRAFICO_MES_PARCIAL', /parcial/.test(await g.innerText()));
        await g.locator('.rp-col').nth(2).hover(); const tip = g.locator('.rp-tooltip');
        await tip.waitFor(); const tt = await tip.innerText();
        ok('TOOLTIP_PUNTERO', /jul/i.test(tt) && /Compras/.test(tt) && /Consumo neto/.test(tt) && /S\/\s?[\d,]+/.test(tt), tt.replace(/\n/g, ' '));
        await captura(p, '1440_03_tooltip');
        await g.locator('.rp-col').nth(4).focus(); ok('TOOLTIP_TECLADO', /set|sep/i.test(await tip.innerText()));
        await p.keyboard.press('ArrowRight'); ok('TOOLTIP_FLECHAS', /oct/i.test(await tip.innerText()));
        ok('SIN_ERRORES_JS', p.__errores.length === 0, p.__errores.join(' | '));
        // Comparativo: agosto-noviembre frente a mayo-julio (el histórico ficticio empieza en mayo).
        await periodo(p, '2026-08-01', '2026-11-10');
        const deltas = await p.locator('.rp-kpi .rp-delta:not(.rp-delta-sin)').count(), tc = await p.locator('.rp-kpis').textContent();
        ok('KPI_COMPARATIVO', deltas >= 4 && /vs\. periodo anterior/.test(tc) && /pp/.test(tc), `deltas=${deltas}`);
        await captura(p, '1440_05_comparativo');
        await periodo(p, '2026-05-01', '2026-11-10');
      }, p);
      await caso('FILTROS', async () => {
        await p.locator('.rp-presets').getByRole('button', { name: 'Este mes' }).click(); await listo(p);
        const d = await p.locator('form.reportes-filters input[type=date]').nth(0).inputValue();
        ok('PRESET_ESTE_MES', /-01$/.test(d), d);
        await periodo(p, '2026-05-01', '2026-11-10');
        const f = p.locator('form.reportes-filters');
        const sel = f.getByLabel('Proyecto del reporte'); await sel.selectOption(await sel.locator('option', { hasText: 'Valle Verde' }).getAttribute('value'));
        await f.getByRole('button', { name: 'Aplicar' }).click(); await p.waitForTimeout(300); await listo(p);
        const t = await p.locator('.reportes-page').innerText();
        ok('FILTRO_PROYECTO_EN_RESUMEN', /Valle Verde/.test(await p.locator('.rp-contexto').innerText()));
        ok('FILTRO_PROYECTO_RANKING', await p.locator('.rp-ranking').first().locator('.rp-fila').count() === 1, t.slice(0, 80));
        await f.getByRole('button', { name: 'Limpiar' }).click(); await listo(p);
      }, p);
      await caso('VACIO_Y_EXPORTACION', async () => {
        await periodo(p, '2025-01-01', '2025-01-31');
        const t = await p.locator('.reportes-page').innerText();
        ok('ESTADO_VACIO', /Sin movimientos en el periodo/.test(t) && /Sin base/.test(t), t.slice(0, 160));
        await captura(p, '1440_04_vacio'); await auditar(p, 'VACIO_1440');
        await periodo(p, '2026-05-01', '2026-11-10');
        const [dl] = await Promise.all([p.waitForEvent('download'), p.getByRole('button', { name: 'Exportar reporte CSV (Excel)' }).click()]);
        ok('EXPORTA_CSV', /reporte-inventario-2026-05-01-2026-11-10\.csv/.test(dl.suggestedFilename()), dl.suggestedFilename());
      }, p);
    }
    if (MODO !== 'antes' && w === 375) {
      await caso('MOVIL', async () => {
        await p.locator('.rp-tendencia').scrollIntoViewIfNeeded(); await captura(p, '375_03_tendencia');
        await p.locator('.rp-ranking').first().scrollIntoViewIfNeeded(); await captura(p, '375_04_rankings');
        await p.locator('.rp-col').nth(3).tap(); ok('TOOLTIP_TACTIL', /ago/i.test(await p.locator('.rp-tooltip').innerText()));
        ok('MOVIL_KPI_UNA_COLUMNA', new Set(await p.locator('.rp-kpi').evaluateAll(es => es.map(e => Math.round(e.getBoundingClientRect().left)))).size === 1);
      }, p);
    }
    ok(`SIN_PETICIONES_EXTERNAS_${w}`, p.__externas.filter(u => !/\.kaspersky-labs\.com\//.test(u)).length === 0, p.__externas.slice(0, 2).join(' '));
    await ctx.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(OUT, `E2E_UAT009_${PREF}.json`), JSON.stringify(R, null, 1));
  const f = R.filter(r => !r.pass); console.log('TOTAL', R.length, 'PASS', R.length - f.length, 'FAIL', f.length, f.map(r => r.id).join(','));
})();
