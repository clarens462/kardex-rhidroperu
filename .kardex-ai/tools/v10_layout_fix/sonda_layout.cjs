// DEV_LAYOUT: mide la geometría real del espaciado entre el menú lateral y el contenido. Solo lectura: abre, mide y captura; no pulsa acciones que escriban.
// Por página y ventana: borde derecho del menú, borde izquierdo de .kx-main, margen interior efectivo izquierdo y derecho del contenido visible,
// alineación título/tarjetas, desborde horizontal del documento y de .kx-main, barras sticky/fixed dentro del ancho útil y controles recortados.
// Entorno: PWC, CHROMIUM_EXE, BASE, OUT, PW_ADMIN; RUTAS y VENTANAS (opcionales, separadas por comas); ETIQUETA (antes/despues); MIN_GAP y MAX_GAP en px.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, ETQ = process.env.ETIQUETA || 'medida';
const MIN_GAP = +(process.env.MIN_GAP || 16), MAX_GAP = +(process.env.MAX_GAP || 40);
const TODAS = ['/dashboard', '/almacen/compras?seccion=registro', '/almacen/compras?seccion=historial', '/almacen/compras?seccion=requerimientos', '/almacen/compras?seccion=cotizaciones',
  '/almacen/compras?seccion=ordenes', '/documentos', '/auditoria', '/administracion', '/administracion/entregas', '/administracion/perfil', '/administracion/roles',
  '/almacen/stock', '/almacen/entregas', '/almacen/devoluciones', '/almacen/movimientos', '/almacen/reportes', '/almacen/guias', '/almacen/gre-externas', '/almacen/ajustes',
  '/almacen/inventario-fisico', '/maestros/areas', '/maestros/areas-requerimiento', '/maestros/productos', '/maestros/almacenes', '/maestros/proyectos', '/maestros/proveedores',
  '/maestros/trabajadores', '/maestros/cargos', '/maestros/unidades', '/maestros/transporte', '/maestros/empresas', '/hse/epp', '/hse/trabajadores', '/hse/matrices', '/hse/activos',
  '/hse/inspecciones', '/hse/reposiciones', '/hse/inventario-fisico', '/maar'];
const RUTAS = process.env.RUTAS ? process.env.RUTAS.split(',') : TODAS;
const VENT = (process.env.VENTANAS || '1440x900').split(',').map(v => v.split('x').map(Number));
const CAPTURAR = (process.env.CAPTURAR || '').split(',').filter(Boolean);
fs.mkdirSync(OUT, { recursive: true });

function medir() {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity !== 0; };
  const aside = document.querySelector('.kx-shell > aside');
  const main = document.querySelector('#main-content');
  if (!main) return { error: 'SIN_MAIN' };
  const oculto = e => { for (let x = e; x && x !== main; x = x.parentElement) { const s = getComputedStyle(x); if (s.clipPath !== 'none' || /(^|\s)(vh|sr-only|visually-hidden)(\s|$)/.test(String(x.className))) return true; } return false; };
  const raiz = [...main.children].find(e => !e.matches('.ta,.erp-alert,[role=status],[role=alert]') && vis(e));
  const mr = main.getBoundingClientRect(); const utilDer = mr.left + main.clientWidth;
  const sidebarDer = aside && vis(aside) ? Math.round(aside.getBoundingClientRect().right) : null;
  // Elementos de contenido: texto y controles reales, fuera de diálogos y de regiones con scroll horizontal propio.
  const sel = 'h1,h2,h3,p,label,input,select,textarea,button,a,th,td,summary,legend,small,strong,[class*=card],[class*=summary],[class*=panel],[class*=filter],table';
  const enScrollX = e => { for (let x = e.parentElement; x && x !== main; x = x.parentElement) { const s = getComputedStyle(x); if ((s.overflowX === 'auto' || s.overflowX === 'scroll') && x.scrollWidth > x.clientWidth + 1) return true; } return false; };
  const items = [...main.querySelectorAll(sel)].filter(e => vis(e) && !e.closest('dialog,[role=dialog],.vh,.skip-link,.ta') && !oculto(e) && !enScrollX(e) && getComputedStyle(e).position !== 'fixed');
  let izq = Infinity, der = -Infinity, primero = null;
  for (const e of items) { const r = e.getBoundingClientRect(); if (r.top > innerHeight * 3) continue; if (r.left < izq) { izq = r.left; primero = e; } der = Math.max(der, r.right); }
  const h1 = [...main.querySelectorAll('h1')].find(vis);
  const tarjeta = [...main.querySelectorAll('[class*=card],.erp-surface,.erp-card,section,form,table')].find(e => vis(e) && e !== raiz && !e.closest('dialog,[role=dialog],.ta') && !oculto(e) && e.getBoundingClientRect().width > 120);
  const fijos = [...main.querySelectorAll('*')].filter(e => { const p = getComputedStyle(e).position; return (p === 'sticky' || p === 'fixed') && vis(e) && !e.closest('dialog,[role=dialog]') && !['TH', 'THEAD', 'TR'].includes(e.tagName); })
    .map(e => { const r = e.getBoundingClientRect(); return { clase: (e.className && String(e.className).slice(0, 50)) || e.tagName, pos: getComputedStyle(e).position, izq: Math.round(r.left), der: Math.round(r.right), dentro: r.left >= mr.left - 1 && r.right <= utilDer + 1 }; });
  const recortados = [...main.querySelectorAll('button,input,select,a.erp-button,a.btn')].filter(e => vis(e) && !e.closest('dialog,[role=dialog],.ta') && !oculto(e) && !enScrollX(e) && !document.querySelector('dialog[open]'))
    .filter(e => { const r = e.getBoundingClientRect(); return r.left < mr.left - 1 || r.right > utilDer + 1; }).map(e => (e.textContent || e.getAttribute('aria-label') || e.name || e.tagName).trim().slice(0, 40)).slice(0, 5);
  const desc = e => e ? `${e.tagName.toLowerCase()}${e.className ? '.' + String(e.className).trim().split(/\s+/).slice(0, 2).join('.') : ''}` : null;
  const variante = raiz && raiz.classList.contains('kx-page') ? 'kx-page' : 'pagina';
  return {
    sidebarDer, variante, raiz: desc(raiz), mainIzq: Math.round(mr.left), mainAncho: Math.round(main.clientWidth),
    gapIzq: isFinite(izq) ? Math.round(izq - mr.left) : null, gapDer: isFinite(der) ? Math.round(utilDer - der) : null, elementoMasIzq: desc(primero),
    h1Izq: h1 ? Math.round(h1.getBoundingClientRect().left - mr.left) : null, h1: h1 ? h1.textContent.trim().slice(0, 50) : null,
    tarjetaIzq: tarjeta ? Math.round(tarjeta.getBoundingClientRect().left - mr.left) : null, tarjeta: desc(tarjeta),
    desbordeDoc: document.documentElement.scrollWidth - innerWidth, desbordeMain: main.scrollWidth - main.clientWidth,
    fijos, recortados, url: location.pathname + location.search,
  };
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  const R = [];
  try {
    for (const [w, h] of VENT) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 600, isMobile: w < 600 });
      const p = await ctx.newPage(); p.setDefaultTimeout(60000);
      const err = [], e5 = [];
      p.on('pageerror', e => err.push(String(e).slice(0, 160)));
      p.on('response', r => { if (r.status() >= 500) e5.push(`${r.status()} ${new URL(r.url()).pathname}`); });
      await p.goto(BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
      await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
      for (const ruta of RUTAS) {
        err.length = 0; e5.length = 0;
        await p.goto(BASE + ruta); await p.waitForLoadState('networkidle').catch(() => {}); await p.waitForTimeout(500);
        const m = await p.evaluate(medir);
        const movil = m.sidebarDer === null;
        const fallos = [];
        if (m.error) { R.push({ etiqueta: ETQ, ventana: `${w}x${h}`, ruta, pass: false, fallos: [m.error] }); console.log('FAIL', `${w}x${h}`, ruta, m.error); continue; }
        const centrada = m.gapIzq > MAX_GAP && m.gapDer !== null && Math.abs(m.gapIzq - m.gapDer) <= 2;
        if (m.variante === 'kx-page') { if (m.h1Izq === null || m.h1Izq < MIN_GAP || m.h1Izq > MAX_GAP) fallos.push(`GAP_CABECERA ${m.h1Izq}`); }
        else {
          if (m.gapIzq === null || m.gapIzq < MIN_GAP || (m.gapIzq > MAX_GAP && !centrada)) fallos.push(`GAP_IZQ ${m.gapIzq}`);
          if (m.gapDer !== null && m.gapDer < MIN_GAP - 1) fallos.push(`GAP_DER ${m.gapDer}`);
          if (m.h1Izq !== null && m.tarjetaIzq !== null && m.tarjetaIzq < m.h1Izq - 1) fallos.push(`TARJETA_FUERA_DE_LINEA ${m.tarjetaIzq}<${m.h1Izq}`);
        }
        if (!movil && m.mainIzq < m.sidebarDer) fallos.push('CONTENIDO_BAJO_MENU');
        if (m.desbordeDoc > 0) fallos.push(`DESBORDE_DOC ${m.desbordeDoc}`);
        if (m.desbordeMain > 0) fallos.push(`DESBORDE_MAIN ${m.desbordeMain}`);
        if (m.fijos.some(f => !f.dentro)) fallos.push('BARRA_FUERA');
        if (m.recortados.length) fallos.push('RECORTADOS');
        if (err.length) fallos.push('JS'); if (e5.length) fallos.push('HTTP5XX');
        R.push({ etiqueta: ETQ, ventana: `${w}x${h}`, ruta, pass: !fallos.length, fallos, ...m, js: err.slice(0, 2), api5xx: e5.slice(0, 3) });
        console.log(fallos.length ? 'FAIL' : 'PASS', `${w}x${h}`, ruta, JSON.stringify({ v: m.variante, gapIzq: m.gapIzq, gapDer: m.gapDer, h1Izq: m.h1Izq, tarjetaIzq: m.tarjetaIzq, mas: m.elementoMasIzq, fallos }));
        if (CAPTURAR.includes(ruta)) await p.screenshot({ path: path.join(OUT, `${ETQ}_${w}x${h}${ruta.replace(/[/?=]/g, '_')}.png`) });
      }
      await ctx.close();
    }
  } finally { await browser.close(); }
  fs.writeFileSync(path.join(OUT, `geometria_${ETQ}.json`), JSON.stringify(R, null, 1));
  const f = R.filter(r => !r.pass).length; console.log(`TOTAL ${R.length} PASS ${R.length - f} FAIL ${f}`);
})().catch(e => { console.error(e); process.exit(2); });
