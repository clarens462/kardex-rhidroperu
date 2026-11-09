// UAT-003: runs the scroll auditor across every V10 screen and viewport. Env: PWC, OUT, BASE, PW_* (DPAPI, never printed), SOLO (optional route filter).
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
process.on('unhandledRejection', e => { if (!/TargetClosedError|has been closed/.test(String(e))) { console.error('UNHANDLED', e); process.exitCode = 1; } });
const BASE = process.env.BASE || 'http://127.0.0.1:5240', OUT = process.env.OUT, AUDITOR = fs.readFileSync(path.join(__dirname, 'auditor_scroll.js'), 'utf8');
const VIEWPORTS = [[1728, 900], [1440, 900], [1366, 768], [375, 812]];
const ADMIN = ['/dashboard', '/almacen/stock', '/maestros/productos', '/almacen/compras?seccion=registro', '/almacen/compras?seccion=historial', '/almacen/compras?seccion=requerimientos',
  '/almacen/compras?seccion=cotizaciones', '/almacen/compras?seccion=ordenes', '/almacen/movimientos', '/almacen/ajustes', '/almacen/inventario-fisico', '/almacen/entregas', '/almacen/devoluciones',
  '/almacen/guias', '/almacen/reportes', '/documentos', '/auditoria', '/administracion', '/administracion/perfil', '/administracion/roles', '/maestros/almacenes', '/maestros/areas-requerimiento',
  '/maestros/cargos', '/maestros/empresas', '/maestros/proveedores', '/maestros/proyectos', '/maestros/trabajadores', '/maestros/transporte', '/maestros/unidades', '/configuracion-inicial'];
const ROLES = { 'admin.uat': ADMIN, 'almacen.uat': ['/almacen/gre-externas'], 'hse.uat': ['/hse/epp', '/hse/trabajadores', '/hse/matrices', '/hse/activos', '/hse/inspecciones', '/hse/reposiciones', '/hse/inventario-fisico', '/maar'],
  'proveedor.uat': ['/proveedor', '/proveedor/ordenes', '/proveedor/empresa'] };
const CLAVE = { 'admin.uat': 'PW_ADMIN', 'almacen.uat': 'PW_ALMACEN', 'hse.uat': 'PW_HSE', 'proveedor.uat': 'PW_PROVEEDOR' };
const CAPTURAS = new Set(['/almacen/compras?seccion=ordenes', '/dashboard', '/almacen/stock', '/almacen/compras?seccion=cotizaciones', '/almacen/movimientos', '/hse/epp', '/almacen/gre-externas', '/proveedor/ordenes', '/maestros/productos', '/documentos', '/auditoria']);
const slug = r => r.replace(/[/?=]+/g, '_').replace(/^_/, '') || 'raiz';

async function asentar(p) {
  await p.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});
  await p.waitForFunction(() => ![...document.querySelectorAll('.erp-state-loading, [aria-busy=true]')].some(e => e.offsetParent), null, { timeout: 15000 }).catch(() => {});
  await p.waitForTimeout(600);
}
(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const R = [];
  for (const [usuario, rutas] of Object.entries(ROLES)) for (const [w, h] of VIEWPORTS) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: w < 500, isMobile: false }); await ctx.addInitScript(AUDITOR);
    const p = await ctx.newPage(); await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', process.env[CLAVE[usuario]]);
    await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 30000 }), p.keyboard.press('Enter')]);
    for (const ruta of rutas.filter(r => !process.env.SOLO || r.includes(process.env.SOLO))) {
      try {
        await p.goto(BASE + ruta); await asentar(p);
        const a = await p.evaluate(() => window.__auditarScroll()); R.push({ usuario, ruta, viewport: `${w}x${h}`, estado: 'lista', ...a });
        if (CAPTURAS.has(ruta) && (w === 1440 || w === 375)) await p.screenshot({ path: path.join(OUT, `${slug(ruta)}-${w}.png`) });
        if (ruta.endsWith('seccion=ordenes')) { // reported case: order detail open, then scrolled to the bottom
          const b = p.getByRole('button', { name: 'Ver detalle' }).first();
          if (await b.count()) { await b.click(); await asentar(p); const d = await p.evaluate(() => window.__auditarScroll()); R.push({ usuario, ruta, viewport: `${w}x${h}`, estado: 'detalle', ...d });
            if (w === 1440 || w === 375 || w === 1366) {
              await p.screenshot({ path: path.join(OUT, `ordenes-detalle-${w}.png`) });
              await p.evaluate(() => { const m = document.querySelector('.kx-main'); if (m) m.scrollTop = m.scrollHeight; document.scrollingElement.scrollTop = 1e6; for (const e of document.querySelectorAll('*')) if (e.scrollHeight > e.clientHeight + 2 && /auto|scroll/.test(getComputedStyle(e).overflowY) && !e.closest('.na')) e.scrollTop = e.scrollHeight; });
              await p.waitForTimeout(300); await p.screenshot({ path: path.join(OUT, `ordenes-detalle-final-${w}.png`) });
            } }
        }
      } catch (e) { R.push({ usuario, ruta, viewport: `${w}x${h}`, error: e.message.split('\n')[0] }); }
    }
    await ctx.close();
  }
  fs.writeFileSync(path.join(OUT, 'auditoria.json'), JSON.stringify(R, null, 1));
  const conHallazgos = R.filter(r => r.hallazgos?.length || r.error);
  const porTipo = {}; for (const r of R) for (const f of r.hallazgos || []) porTipo[f.tipo] = (porTipo[f.tipo] || 0) + 1;
  console.log(`PANTALLAS ${R.length} CON_HALLAZGOS ${conHallazgos.length} ERRORES ${R.filter(r => r.error).length}`, JSON.stringify(porTipo));
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
