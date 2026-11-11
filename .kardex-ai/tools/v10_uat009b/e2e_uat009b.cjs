// UAT-009B E2E del tablero de Reportes (segunda iteración) contra la instancia DESECHABLE DEV_UAT009B (5291), restaurada a la sembrada
// (demo + histórico ficticio may-nov 2026 + complemento UAT-009B). Viewports 1920, 1440, 1366 y 375. Contraseñas por entorno (DPAPI).
// Comprueba: KPI con jerarquía, tendencia y periodo de un solo mes, lectura ejecutiva compacta, rankings mayor/menor con participación, Pareto
// de productos y proveedores, devoluciones por proyecto y producto, movimientos por tipo, filtros, vacío, CSV, scroll, textos cortados y red.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8');
process.on('unhandledRejection', e => { console.error('UNHANDLED', String(e).slice(0, 300)); process.exitCode = 1; });
const R = []; fs.mkdirSync(path.join(OUT, 'capturas'), { recursive: true });
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info: String(info).slice(0, 500) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); }
async function caso(id, fn, p) { try { await fn(); } catch (e) { ok(id, false, 'EXCEPCION ' + e.message.split('\n')[0]); if (p) await captura(p, 'ERROR_' + id).catch(() => {}); } }
const T = 60000;
const captura = (p, nombre) => p.screenshot({ path: path.join(OUT, 'capturas', `${nombre}.png`) });
const capturaEl = (loc, nombre) => loc.screenshot({ path: path.join(OUT, 'capturas', `${nombre}.png`) });
// Kardex desplaza el contenedor principal, no el documento: la página completa se captura por tramos.
async function tramos(p, nombre) {
  const n = await p.evaluate(() => { const m = [...document.querySelectorAll('*')].find(e => e.scrollHeight > e.clientHeight + 4 && /(auto|scroll)/.test(getComputedStyle(e).overflowY) && e.clientHeight > innerHeight * .5) || document.scrollingElement;
    window.__rpScroll = m; m.scrollTop = 0; return Math.min(10, Math.ceil(m.scrollHeight / (m.clientHeight * .9))); });
  for (let i = 0; i < n; i++) {
    await p.evaluate(i => { const m = window.__rpScroll; m.scrollTop = i * m.clientHeight * .9; }, i); await p.waitForTimeout(150);
    await captura(p, `${nombre}_${String(i + 1).padStart(2, '0')}`);
  }
  await p.evaluate(() => { window.__rpScroll.scrollTop = 0; });
  return n;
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
  const r = e.getBoundingClientRect(); if (r.width <= 2) return false;
  return (e.scrollWidth > e.clientWidth + 1 && s.overflowX !== 'visible' && !e.title) || r.right > innerWidth + 1;
}).map(e => `${e.getAttribute('class') || e.tagName}:${e.textContent.trim().slice(0, 30)}`).slice(0, 6));
const cajas = loc => loc.evaluateAll(es => es.map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height)]; }));
const panel = (p, titulo) => p.locator('section.rp-panel', { has: p.locator('h2', { hasText: new RegExp(`^${titulo}$`) }) });

(async () => {
  const browser = process.env.CHROMIUM_EXE ? await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true }) : await chromium.launch({ channel: 'msedge', headless: true });
  console.log('NAVEGADOR', browser.version());
  for (const [w, h] of [[1920, 1080], [1440, 900], [1366, 768], [375, 812]]) {
    const { ctx, p } = await sesion(browser, { width: w, height: h });
    await caso(`REPORTES_${w}`, async () => {
      await p.goto(BASE + '/almacen/reportes'); await listo(p);
      await periodo(p, '2026-05-01', '2026-11-10');
      const n = await tramos(p, `${w}`); console.log('TRAMOS', w, n);
      await auditar(p, `REPORTES_${w}`);
      const c = await cortados(p); ok(`SIN_TEXTOS_CORTADOS_${w}`, c.length === 0, c.join(' | '));
      const kpis = p.locator('.rp-kpi');
      ok(`KPI_SEIS_Y_DOS_PRINCIPALES_${w}`, await kpis.count() === 6 && await p.locator('.rp-kpi-principal').count() === 2);
      const k = await cajas(kpis), porFila = {}; k.forEach(([t, a]) => (porFila[t] = porFila[t] || []).push(a));
      ok(`KPI_ALINEADAS_${w}`, Object.values(porFila).every(a => Math.max(...a) - Math.min(...a) <= 1), JSON.stringify(porFila));
      if (w >= 1366) {
        const r = await cajas(p.locator('.rp-rankings > .rp-panel'));
        ok(`RANKINGS_MISMA_FILA_Y_ALTURA_${w}`, r.length === 3 && new Set(r.map(x => x[0])).size === 1 && new Set(r.map(x => x[1])).size === 1, JSON.stringify(r));
        for (const [i, nombre] of [[0, 'PARETOS'], [1, 'DEVOLUCIONES_Y_TIPOS']]) {
          const d = await cajas(p.locator('.rp-dos').nth(i).locator('> .rp-panel'));
          ok(`${nombre}_MISMA_FILA_Y_ALTURA_${w}`, d.length === 2 && d[0][0] === d[1][0] && d[0][1] === d[1][1], JSON.stringify(d));
        }
      } else {
        ok('MOVIL_KPI_UNA_COLUMNA', new Set(await kpis.evaluateAll(es => es.map(e => Math.round(e.getBoundingClientRect().left)))).size === 1);
        ok('MOVIL_PANELES_UNA_COLUMNA', new Set(await p.locator('.rp-dos > .rp-panel, .rp-rankings > .rp-panel').evaluateAll(es => es.map(e => Math.round(e.getBoundingClientRect().left)))).size === 1);
      }
      ok(`SIN_ERRORES_JS_${w}`, p.__errores.length === 0, p.__errores.join(' | '));
    }, p);

    if (w === 1440) {
      await caso('CONTENIDO', async () => {
        const t = await p.locator('.reportes-page').textContent();
        ok('PANELES_NUEVOS', ['Proyectos por consumo', 'Productos por consumo valorizado', 'Principales proveedores', 'Pareto de consumo por producto', 'Pareto de compras por proveedor', 'Devoluciones', 'Movimientos por tipo'].every(x => t.includes(x)));
        ok('SECCIONES', await p.locator('h2.rp-seccion').count() === 3);
        ok('RENOMBRADO_PRODUCTOS', !t.includes('Productos de mayor impacto') && t.includes('Productos por consumo valorizado'));
        ok('PARTICIPACION_Y_CONCENTRACION', (await p.locator('.rp-rankings .rp-share').count()) >= 10 && /Los 3 primeros concentran/.test(t));
        // Lectura ejecutiva compacta: titular de cobertura y como máximo 4 hallazgos, ampliables.
        const le = panel(p, 'Lectura ejecutiva');
        ok('LECTURA_TITULAR', await le.locator('.rp-titular').count() === 1 && /cobertura|cubren/.test(await le.locator('.rp-titular').innerText()));
        const nh = await le.locator('.rp-hallazgos li').count(); ok('LECTURA_COMPACTA', nh >= 3 && nh <= 4, `hallazgos=${nh}`);
        if (await le.locator('.rp-enlace').count()) { await le.locator('.rp-enlace').click(); ok('LECTURA_AMPLIABLE', await le.locator('.rp-hallazgos li').count() > nh); await capturaEl(le, '1440_lectura_ampliada'); await le.locator('.rp-enlace').click(); }
        // Rankings: vista Menor.
        const pr = panel(p, 'Proyectos por consumo');
        await pr.getByRole('button', { name: 'Menor' }).click();
        const primero = await pr.locator('.rp-fila').first().innerText();
        ok('PROYECTOS_MENOR_CONSUMO', /Mantenimiento Norte/.test(primero) && /Menor consumo neto/.test(await pr.innerText()), primero.replace(/\n/g, ' '));
        ok('PROYECTOS_MENOR_SOLO_CON_ACTIVIDAD', await pr.locator('.rp-fila').count() === 5, await pr.locator('.rp-fila').count());
        await capturaEl(pr, '1440_proyectos_menor');
        const pd = panel(p, 'Productos por consumo valorizado');
        const mayor1 = await pd.locator('.rp-fila strong').first().innerText();
        await pd.getByRole('button', { name: 'Menor' }).click();
        const menor1 = await pd.locator('.rp-fila strong').first().innerText();
        ok('PRODUCTOS_MENOR_CONSUMO', mayor1 !== menor1 && (await pd.locator('.rp-fila').count()) === 5, `${mayor1} -> ${menor1}`);
        await capturaEl(pd, '1440_productos_menor');
        await pd.getByRole('button', { name: /^Ver (10 de \d+|todos \(\d+\))$/ }).click(); ok('PRODUCTOS_AMPLIAR', (await pd.locator('.rp-fila').count()) > 5);
        await pd.getByRole('button', { name: 'Mostrar 5' }).click();
        await pr.getByRole('button', { name: 'Mayor' }).click(); await pd.getByRole('button', { name: 'Mayor' }).click();
        // Pareto: barras, acumulado, referencia del 80 % y resumen; tooltip por puntero y teclado.
        const pp = panel(p, 'Pareto de consumo por producto');
        ok('PARETO_PRODUCTOS', (await pp.locator('.rp-pbar').count()) >= 6 && await pp.locator('.rp-acum').count() === 1 && await pp.locator('.rp-ref80').count() === 1 && /de\s+\d+\s+productos?\s+explica/.test(await pp.innerText()));
        await pp.locator('.rp-col').nth(1).hover(); const tip = pp.locator('.rp-tooltip'); await tip.waitFor();
        const tt = await tip.innerText(); ok('PARETO_TOOLTIP_PUNTERO', /Participación/.test(tt) && /Acumulado/.test(tt) && /S\/\s?[\d,]+/.test(tt), tt.replace(/\n/g, ' '));
        await capturaEl(pp, '1440_pareto_productos_tooltip');
        await pp.locator('.rp-col').nth(0).focus(); await p.keyboard.press('ArrowRight'); ok('PARETO_TECLADO', (await tip.innerText()) === tt);
        const pv = panel(p, 'Pareto de compras por proveedor');
        ok('PARETO_PROVEEDORES', (await pv.locator('.rp-pbar').count()) === 4 && /de\s+4\s+proveedores\s+explican/.test(await pv.innerText()), await pv.locator('.rp-pareto-resumen').innerText());
        // Acumulado del último elemento = 100 %.
        ok('PARETO_ACUMULA_100', /100\.0%/.test(await pv.locator('.rp-col').last().getAttribute('aria-label')));
        // Devoluciones por proyecto y por producto.
        const dv = panel(p, 'Devoluciones');
        const ndp = await dv.locator('.rp-fila').count(); ok('DEVOLUCIONES_POR_PROYECTO', ndp >= 2 && /de lo entregado/.test(await dv.innerText()), `filas=${ndp}`);
        await dv.getByRole('button', { name: 'Por producto' }).click();
        const dprod = await dv.locator('.rp-fila strong').allInnerTexts();
        ok('DEVOLUCIONES_POR_PRODUCTO', dprod.length >= 4 && dprod.every(x => /^HIS-/.test(x)), dprod.join(','));
        await capturaEl(dv, '1440_devoluciones_producto');
        // Movimientos por tipo con los ajustes separados.
        const mt = panel(p, 'Movimientos por tipo'); const mtt = await mt.innerText();
        ok('MOVIMIENTOS_POR_TIPO', ['Compras', 'Entregas', 'Devoluciones', 'Ajustes positivos', 'Ajustes negativos'].every(x => mtt.includes(x)) && (await mt.locator('.rp-tipo').count()) === 5);
        ok('AJUSTES_CON_CONTEO', /Ajustes positivos\s*Entrada · 2 movimientos/.test(mtt) && /Ajustes negativos\s*Salida · 2 movimientos/.test(mtt), mtt.replace(/\n/g, ' ').slice(0, 300));
        ok('STOCK_FINAL_NO_INVENTADO', /no es el stock final/i.test(mtt));
        await capturaEl(mt, '1440_movimientos_tipo');
        // Tendencia (sin cambios de UAT-009).
        const g = panel(p, 'Evolución mensual');
        ok('TENDENCIA_7_MESES', await g.locator('.rp-bar').count() === 7 && /parcial/.test(await g.innerText()));
        ok('REJILLA_SOLIDA', await g.locator('.rp-rejilla').first().evaluate(e => getComputedStyle(e).strokeDasharray) === 'none');
        ok('SIN_ERRORES_JS_CONTENIDO', p.__errores.length === 0, p.__errores.join(' | '));
      }, p);
      await caso('UN_SOLO_MES', async () => {
        await p.locator('.rp-presets').getByRole('button', { name: 'Este mes' }).click(); await listo(p);
        const c = panel(p, 'Periodo frente al anterior'); await c.waitFor({ timeout: T }).catch(() => {});
        ok('UN_MES_COMPARATIVO', await c.count() === 1 && await c.locator('.rp-comp-grupo').count() === 2 && /un solo mes/.test(await c.innerText()) && /parcial/.test(await c.innerText()));
        await captura(p, '1440_un_solo_mes'); await capturaEl(c, '1440_un_solo_mes_panel'); await auditar(p, 'UN_MES_1440');
        await c.getByRole('button', { name: 'Ver últimos 6 meses' }).click(); await p.waitForTimeout(300); await listo(p);
        ok('UN_MES_AMPLIAR', await panel(p, 'Evolución mensual').locator('.rp-bar').count() === 6);
      }, p);
      await caso('FILTRO_Y_VACIO', async () => {
        await periodo(p, '2026-05-01', '2026-11-10');
        const f = p.locator('form.reportes-filters');
        const sel = f.getByLabel('Proyecto del reporte'); await sel.selectOption(await sel.locator('option', { hasText: 'Valle Verde' }).getAttribute('value'));
        await f.getByRole('button', { name: 'Aplicar' }).click(); await p.waitForTimeout(300); await listo(p);
        ok('FILTRO_PROYECTO_RANKING', await panel(p, 'Proyectos por consumo').locator('.rp-fila').count() === 1);
        await f.getByRole('button', { name: 'Limpiar' }).click(); await listo(p);
        await periodo(p, '2025-01-01', '2025-01-31');
        const t = await p.locator('.reportes-page').innerText();
        ok('ESTADO_VACIO', /Sin movimientos en el periodo/.test(t) && /Sin devoluciones|Sin consumo de productos/.test(t), t.slice(0, 160));
        await tramos(p, '1440_vacio'); await auditar(p, 'VACIO_1440');
        await periodo(p, '2026-05-01', '2026-11-10');
        const [dl] = await Promise.all([p.waitForEvent('download'), p.getByRole('button', { name: 'Exportar reporte CSV (Excel)' }).click()]);
        const csv = fs.readFileSync(await dl.path(), 'utf8');
        ok('EXPORTA_CSV_ANALITICA', /reporte-inventario-2026-05-01-2026-11-10\.csv/.test(dl.suggestedFilename()) && /Movimientos por tipo/.test(csv) && /AJUSTE_POSITIVO/.test(csv) && /Cantidad devuelta/.test(csv));
      }, p);
    }
    if (w === 375) {
      await caso('MOVIL', async () => {
        for (const [t, n] of [['Pareto de consumo por producto', 'pareto'], ['Devoluciones', 'devoluciones'], ['Movimientos por tipo', 'tipos'], ['Proyectos por consumo', 'proyectos']]) {
          const s = panel(p, t); await s.scrollIntoViewIfNeeded(); await capturaEl(s, `375_${n}`);
        }
        const pp = panel(p, 'Pareto de consumo por producto');
        await pp.locator('.rp-col').nth(2).tap(); ok('PARETO_TACTIL', /Acumulado/.test(await pp.locator('.rp-tooltip').innerText()));
        await panel(p, 'Proyectos por consumo').getByRole('button', { name: 'Menor' }).tap();
        ok('MOVIL_VISTA_MENOR', /Mantenimiento Norte/.test(await panel(p, 'Proyectos por consumo').locator('.rp-fila').first().innerText()));
        await p.locator('.rp-presets').getByRole('button', { name: 'Este mes' }).tap(); await listo(p);
        const c = panel(p, 'Periodo frente al anterior'); await c.scrollIntoViewIfNeeded(); await capturaEl(c, '375_un_solo_mes');
        await auditar(p, 'UN_MES_375'); const cc = await cortados(p); ok('UN_MES_375_SIN_CORTES', cc.length === 0, cc.join(' | '));
      }, p);
    }
    ok(`SIN_PETICIONES_EXTERNAS_${w}`, p.__externas.filter(u => !/\.kaspersky-labs\.com\//.test(u)).length === 0, p.__externas.slice(0, 2).join(' '));
    await ctx.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(OUT, 'E2E_UAT009B.json'), JSON.stringify(R, null, 1));
  const f = R.filter(r => !r.pass); console.log('TOTAL', R.length, 'PASS', R.length - f.length, 'FAIL', f.length, f.map(r => r.id).join(','));
})();
