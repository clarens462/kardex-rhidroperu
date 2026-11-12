// UAT-010 E2E: Maestros → Áreas de la empresa contra la instancia DESECHABLE DEV_UAT010 (5301), restaurada a respaldos/sembrada_uat010.dump.
// Cuatro recorridos aprobados (crear área, asignar trabajadores, configurar requerimientos, permisos efectivos), desactivación segura con
// reasignación, solo lectura, sin acceso, ruta anterior, teclado, nombres accesibles, desbordes y textos cortados a 1440, 1280, 1024 y 390 px.
// Contraseñas por entorno (DPAPI). Capturas en OUT/capturas: d_ (escritorio 1440) y m_ (móvil 390).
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

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  console.log('NAVEGADOR', browser.version());
  // ---------------------------------------------------------------- Escritorio 1440: los cuatro recorridos
  { const { ctx, p } = await sesion(browser, { width: 1440, height: 900 });
    await caso('LISTADO', async () => {
      await abrir(p); await captura(p, 'd_01_listado');
      const kpis = await p.locator('.ar-kpi').allInnerTexts();
      ok('LISTADO_INDICADORES', kpis.length === 4 && /Trabajadores sin área\s*8/.test(kpis[1]) && /Configuraciones sin área\s*2/.test(kpis[3]), kpis.join(' | ').replace(/\n/g, ' '));
      const cab = await p.locator('.ar-lista thead tr.c th').allInnerTexts();
      ok('PERSONAS_POR_SEPARADO', cab.includes('Trabajadores') && cab.includes('Usuarios') && !cab.includes('Personas'), cab.join(','));
      ok('AREA_TECNICA_OCULTA', !(await fila(p, 'Proveedores externos').count()) && (await p.locator('.ar-pie').innerText()).includes('1 área técnica'));
      ok('SUBAREA_BAJO_SU_SUPERIOR', (await p.locator('tr.fila strong').allInnerTexts()).join('|').includes('Operaciones de campo|Mantenimiento Norte'));
      await calidad(p, 'd_listado'); await scroll(p, 'd_listado');
    }, p);
    // Flujo 1: crear un área (código repetido → corrección → creada con siguientes pasos)
    await caso('FLUJO1_CREAR', async () => {
      await p.getByRole('button', { name: 'Nueva área' }).click(); await p.locator('#ar-ft', { hasText: 'Nueva área' }).waitFor();
      await p.fill('#ar-f1', 'operaciones'); await p.fill('#ar-f2', 'Mantenimiento Sur'); await p.fill('#ar-f3', 'Cuadrilla de la obra sur.');
      await p.selectOption('#ar-f4', { label: 'Operaciones de campo' }); await captura(p, 'd_A1_nueva_area');
      await p.getByRole('button', { name: 'Crear área' }).click(); await p.locator('#ar-f1e.err').waitFor();
      ok('FLUJO1_CODIGO_REPETIDO', (await p.locator('#ar-f1').getAttribute('aria-invalid')) === 'true' && /ya pertenece a «Operaciones de campo»/.test(await p.locator('#ar-f1e').innerText()));
      await captura(p, 'd_A2_codigo_repetido');
      await p.fill('#ar-f1', 'OPE-SUR'); await p.getByRole('button', { name: 'Crear área' }).click();
      await p.locator('#ar-pt', { hasText: 'Mantenimiento Sur' }).waitFor(); await p.locator('#ar-sig').waitFor();
      ok('FLUJO1_CREADA', (await toast(p).innerText()).includes('Área creada') && (await p.locator('.ar-pcab .cod').innerText()).includes('depende de Operaciones de campo'));
      await captura(p, 'd_A3_area_creada'); await calidad(p, 'd_creada');
    }, p);
    // Flujo 2: asignar trabajadores en dos pasos (sin asignación por texto) y cambiar el área de un usuario
    await caso('FLUJO2_ASIGNAR', async () => {
      await p.locator('#ar-sig').locator('..').getByRole('button', { name: 'Asignar' }).click(); const d = dialogo(p); await d.waitFor();
      await d.locator('tbody input[type=checkbox]').first().waitFor();
      ok('FLUJO2_SIN_PRESELECCION', (await d.locator('tbody input[type=checkbox]:checked').count()) === 0 && (await d.locator('.izq').innerText()).startsWith('0 seleccionados'));
      ok('FLUJO2_TEXTO_SOLO_REFERENCIA', (await d.locator('td.c-ref').allInnerTexts()).some(t => t.includes('«')));
      await d.getByLabel('Elegir a Julia Ramos Ficticia').check(); await d.getByLabel('Elegir a Raúl Chávez Ficticio').check();
      await d.getByRole('button', { name: /^Todos/ }).click(); await d.getByLabel('Elegir a Pedro Rojas Ficticio').waitFor(); await d.getByLabel('Elegir a Pedro Rojas Ficticio').check();
      await captura(p, 'd_B1_elegir_trabajadores');
      ok('FLUJO2_AVISA_OTRA_AREA', (await d.locator('.izq').innerText()).includes('3 seleccionados · 1 ya pertenece a otra área'));
      await d.getByRole('button', { name: 'Revisar asignación' }).click(); await d.getByRole('heading', { name: 'Confirmar asignación' }).waitFor();
      ok('FLUJO2_CONFIRMACION', (await d.locator('.ar-pasos li').count()) === 3 && (await d.innerText()).includes('Cambia de área') && (await d.innerText()).includes('Permisos de usuarios'));
      await captura(p, 'd_B2_confirmar_asignacion');
      await d.getByRole('button', { name: 'Asignar 3 trabajadores' }).click(); await d.waitFor({ state: 'detached' });
      await toast(p).waitFor(); ok('FLUJO2_ASIGNADOS', /3 trabajadores asignados \(1 cambiaron de área\)/.test(await toast(p).innerText()), await toast(p).innerText());
      await p.getByRole('tab', { name: 'Personas' }).click(); await p.locator('#ar-trab').waitFor();
      ok('FLUJO2_PERSONAS', await esperar(async () => (await p.locator('.ar-personas').first().locator('li').count()) === 3)); await captura(p, 'd_B3_personas_asignadas');
      // Cambiar el área de una cuenta (jefe.uat: Operaciones de campo → Mantenimiento Norte)
      await elegirArea(p, 'Operaciones de campo', 'Personas');
      await p.getByRole('button', { name: 'Cambiar área de Jefe UAT (ficticio)' }).click(); const u = dialogo(p); await u.waitFor();
      await u.locator('#ar-nueva').selectOption({ label: 'Mantenimiento Norte' }); await captura(p, 'd_B4_cambiar_area_usuario');
      await u.getByRole('button', { name: 'Cambiar área' }).click(); await u.waitFor({ state: 'detached' });
      ok('FLUJO2_USUARIO_MOVIDO', (await toast(p).innerText()).includes('Rol, proyectos y permisos sin cambios'));
      ok('FLUJO2_SIN_CAMBIO_PROPIO', !(await p.getByRole('button', { name: /Cambiar área de Administrador/ }).count()));
    }, p);
    // Flujo 3: configurar requerimientos (vincular una configuración existente, asociar almacén, elegir productos; crear otra)
    await caso('FLUJO3_REQUERIMIENTOS', async () => {
      await elegirArea(p, 'Mantenimiento Sur', 'Requerimientos'); await captura(p, 'd_C1_sin_configurar');
      await p.getByRole('button', { name: 'Elegir…' }).click(); const d = dialogo(p); await d.locator('.ar-radio').first().waitFor();
      ok('FLUJO3_SIN_SUGERENCIA', (await d.locator('input[type=radio]:checked').count()) === 0);
      await d.locator('.ar-radio', { hasText: 'SEGURIDAD' }).click(); await captura(p, 'd_C2_vincular');
      await d.getByRole('button', { name: 'Vincular' }).click(); await d.waitFor({ state: 'detached' }); await toast(p).waitFor();
      ok('FLUJO3_VINCULADA', await esperar(async () => (await p.locator('.ar-banda.abs').innerText()).includes('SEGURIDAD')));
      ok('FLUJO3_SOLO_AREA_DESHABILITADA', await p.locator('.ar-radio.off input[type=radio]').isDisabled());
      await captura(p, 'd_C3_requerimientos');
      await p.getByRole('tab', { name: 'Almacenes y productos' }).click(); await p.getByRole('button', { name: 'Asociar almacén' }).click();
      const a = dialogo(p); await a.locator('#ar-alm option').nth(1).waitFor({ state: 'attached' });
      await a.locator('#ar-alm').selectOption({ label: 'ALM-GEN · Almacén General (ficticio)' }); await captura(p, 'd_C4_asociar_almacen');
      await a.getByRole('button', { name: 'Asociar' }).click(); await a.waitFor({ state: 'detached' });
      await p.locator('.ar-alm', { hasText: 'ALM-GEN' }).getByRole('button', { name: 'Elegir productos' }).click(); const pr = dialogo(p); await pr.locator('.ar-productos label').first().waitFor();
      await pr.locator('.ar-productos input').nth(0).check(); await pr.locator('.ar-productos input').nth(1).check(); await captura(p, 'd_C5_elegir_productos');
      await pr.getByRole('button', { name: 'Guardar lista' }).click(); await pr.waitFor({ state: 'detached' }); await p.waitForTimeout(800);
      ok('FLUJO3_ALMACENES', await esperar(async () => (await p.locator('.ar-alm').count()) >= 2 && (await p.locator('.ar-alm', { hasText: 'ALM-GEN' }).innerText()).includes('2 productos')));
      await captura(p, 'd_C6_almacenes'); await calidad(p, 'd_almacenes');
      // Crear la configuración desde cero en un área sin configuración.
      await elegirArea(p, 'Seguridad y salud', 'Requerimientos'); await p.getByRole('button', { name: 'Habilitar…' }).click();
      const h = dialogo(p); await h.locator('#ar-cfg').waitFor(); ok('FLUJO3_CODIGO_PROPUESTO', (await h.locator('#ar-cfg').inputValue()) === 'SSOMA');
      await captura(p, 'd_C7_habilitar'); await h.getByRole('button', { name: 'Habilitar' }).click(); await h.waitFor({ state: 'detached' });
      ok('FLUJO3_CREADA', await esperar(async () => (await p.locator('.ar-banda.abs').innerText()).includes('SSOMA') && (await p.getByRole('switch', { name: /Puede registrar/ }).getAttribute('aria-checked')) === 'true'));
    }, p);
    // Flujo 4: permisos efectivos (solo lectura, origen rol / personal / área = 0)
    await caso('FLUJO4_PERMISOS', async () => {
      await elegirArea(p, 'Logística y almacén', 'Personas'); await p.getByRole('button', { name: 'Permisos efectivos de Almacen UAT (ficticio)' }).click();
      const d = dialogo(p); await d.locator('.ar-resumen').waitFor();
      const t = await d.innerText();
      ok('FLUJO4_ORIGEN', /Rol\s*Almacén\s*\d+ permisos/.test(t) && t.includes('0 permisos: las áreas no otorgan permisos'), t.slice(0, 200));
      ok('FLUJO4_SOLO_LECTURA', (await d.locator('input, select, [role=switch]').count()) === 0 && (await d.locator('.ar-tef tbody tr').count()) > 5);
      await captura(p, 'd_D1_permisos_efectivos'); await calidad(p, 'd_permisos');
      await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      ok('TECLADO_ESCAPE_DEVUELVE_FOCO', await p.evaluate(() => document.activeElement?.textContent?.includes('Permisos efectivos')));
    }, p);
    // Desactivación segura: bloqueos, reasignación de trabajadores y desactivación con motivo
    await caso('DESACTIVAR', async () => {
      await elegirArea(p, 'Operaciones de campo'); await p.getByRole('button', { name: 'Desactivar…' }).click(); let d = dialogo(p); await d.locator('.ar-pasos').waitFor();
      const t = await d.innerText();
      ok('DESACTIVAR_BLOQUEOS', t.includes('Subáreas activas: 2') && t.includes('Trabajadores activos: 1') && await d.getByRole('button', { name: 'Desactivar área' }).isDisabled(), t.replace(/\n/g, ' ').slice(0, 300));
      await captura(p, 'd_E1_desactivar_bloqueado'); await d.getByRole('button', { name: 'Cerrar' }).click(); await d.waitFor({ state: 'detached' });
      await elegirArea(p, 'Seguridad y salud'); await p.getByRole('button', { name: 'Desactivar…' }).click(); d = dialogo(p); await d.locator('.ar-pasos').waitFor();
      ok('DESACTIVAR_OFRECE_REASIGNAR', await d.getByRole('button', { name: 'Reasignar trabajadores…' }).isVisible());
      await d.getByRole('button', { name: 'Reasignar trabajadores…' }).click(); d = dialogo(p); await d.locator('#ar-destino').waitFor();
      await d.locator('#ar-destino').selectOption({ label: 'Logística y almacén · LOGISTICA' }); await captura(p, 'd_E2_reasignar');
      await d.getByRole('button', { name: /^Reasignar 1/ }).click(); await d.waitFor({ state: 'detached' });
      await p.getByRole('tab', { name: 'Personas' }).click(); await p.getByRole('button', { name: 'Cambiar área de Hse UAT (ficticio)' }).click();
      d = dialogo(p); await d.locator('#ar-nueva').selectOption({ label: 'Logística y almacén' }); await d.getByRole('button', { name: 'Cambiar área' }).click(); await d.waitFor({ state: 'detached' });
      await p.getByRole('tab', { name: 'Información general' }).click(); await p.getByRole('button', { name: 'Desactivar…' }).click(); d = dialogo(p); await d.locator('#ar-motivo').waitFor();
      ok('DESACTIVAR_MOTIVO_OBLIGATORIO', await d.getByRole('button', { name: 'Desactivar área' }).isDisabled());
      await d.locator('#ar-motivo').fill('Se integra a Logística y almacén.'); await captura(p, 'd_E3_desactivar_permitido');
      await d.getByRole('button', { name: 'Desactivar área' }).click(); await d.waitFor({ state: 'detached' }); await toast(p).waitFor();
      ok('DESACTIVADA', await esperar(async () => (await toast(p).innerText()).includes('quedó inactiva') && !(await fila(p, 'Seguridad y salud').count())));
      await p.selectOption('[aria-label=Estado]', 'todas'); await fila(p, 'Seguridad y salud').waitFor(); await captura(p, 'd_E4_inactiva_en_listado');
    }, p);
    // Teclado: fila con Enter, pestañas con flechas, foco dentro del diálogo
    await caso('TECLADO', async () => {
      await abrir(p); await fila(p, 'Logística y almacén').focus(); await p.keyboard.press('Enter'); await p.locator('#ar-pt', { hasText: 'Logística y almacén' }).waitFor();
      await p.getByRole('tab', { name: 'Información general' }).focus(); await p.keyboard.press('ArrowRight'); await p.waitForTimeout(300);
      ok('TECLADO_PESTANAS', (await p.evaluate(() => document.activeElement?.textContent)) === 'Personas' && (await p.getByRole('tab', { name: 'Personas' }).getAttribute('aria-selected')) === 'true');
      await p.getByRole('button', { name: 'Asignar trabajadores' }).focus(); await p.keyboard.press('Enter'); const d = dialogo(p); await d.waitFor();
      let dentro = true; for (let i = 0; i < 25; i++) { await p.keyboard.press('Tab'); dentro = dentro && await p.evaluate(() => !!document.activeElement?.closest('dialog[open]')); }
      ok('TECLADO_FOCO_EN_DIALOGO', dentro); await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
    }, p);
    for (const [w, h] of [[1280, 800], [1024, 768]]) await caso('ANCHO_' + w, async () => {
      await p.setViewportSize({ width: w, height: h }); await abrir(p, '?area=5&tab=alm'); await calidad(p, `d${w}`); await scroll(p, `d${w}`); await captura(p, `d_F_${w}`);
    }, p);
    await caso('RUTA_ANTERIOR', async () => { await p.goto(BASE + '/maestros/areas-requerimiento'); await p.waitForURL(u => u.pathname === '/maestros/areas'); ok('RUTA_ANTERIOR_REDIRIGE', true); }, p);
    await ctx.close(); }
  // ---------------------------------------------------------------- Solo lectura (areas.ver sin areas.gestionar) y sin acceso
  { const { ctx, p } = await sesion(browser, { width: 1440, height: 900 }, 'admin2.uat', process.env.PW_ADMIN2);
    await caso('SOLO_LECTURA', async () => {
      await abrir(p, '?area=5&tab=general');
      ok('SOLO_LECTURA_SIN_ACCIONES', await p.locator('.ar-ph').getByText('Solo lectura').isVisible() && !(await p.getByRole('button', { name: /Nueva área|Editar|Desactivar/ }).count()));
      await p.getByRole('tab', { name: 'Almacenes y productos' }).click(); await p.waitForTimeout(300);
      ok('SOLO_LECTURA_INTERRUPTORES', (await p.getByRole('switch').count()) > 0 && await p.getByRole('switch').first().isDisabled() && !(await p.getByRole('button', { name: 'Asociar almacén' }).count()));
      await captura(p, 'd_G1_solo_lectura');
    }, p); await ctx.close(); }
  { const { ctx, p } = await sesion(browser, { width: 1440, height: 900 }, 'almacen.uat', process.env.PW_ALMACEN);
    await caso('SIN_ACCESO', async () => {
      await p.waitForTimeout(1500); ok('SIN_ACCESO_SIN_MENU', !(await p.locator('nav a', { hasText: 'Áreas de la empresa' }).count()));
      await p.goto(BASE + '/maestros/areas'); await p.getByText('No tienes permiso para consultar las áreas de la empresa.').waitFor();
      ok('SIN_ACCESO_MENSAJE', !(await p.locator('.ar-lista table').count())); await captura(p, 'd_G2_sin_acceso');
    }, p); await ctx.close(); }
  // ---------------------------------------------------------------- Móvil 390
  { const { ctx, p } = await sesion(browser, { width: 390, height: 844 });
    await caso('MOVIL', async () => {
      await abrir(p); await captura(p, 'm_01_listado');
      const k = await p.locator('.ar-kpis').boundingBox(); const filas = await p.locator('.ar-kpi').evaluateAll(es => new Set(es.map(e => Math.round(e.getBoundingClientRect().top))).size);
      ok('MOVIL_INDICADORES_COMPACTOS', k.height < 120 && filas === 2 && (await p.locator('.ar-kpi').first().getAttribute('aria-label')).startsWith('Áreas activas'), `alto=${Math.round(k.height)} filas=${filas}`);
      await calidad(p, 'm_listado'); await scroll(p, 'm_listado');
      await fila(p, 'Operaciones de campo').click(); await p.locator('#ar-pt').waitFor(); await captura(p, 'm_02_detalle');
      ok('MOVIL_DETALLE_PANTALLA_COMPLETA', !(await p.locator('.ar-lista').isVisible()) && await p.getByRole('button', { name: '‹ Volver a las áreas' }).isVisible());
      await p.getByRole('tab', { name: 'Personas' }).click(); await p.waitForTimeout(300); await captura(p, 'm_03_personas'); await calidad(p, 'm_personas');
      await p.getByRole('button', { name: 'Asignar trabajadores' }).click(); let d = dialogo(p); await d.locator('tbody input[type=checkbox]').first().waitFor(); await captura(p, 'm_04_asignar');
      const b = await d.boundingBox(); ok('MOVIL_DIALOGO_COMPLETO', b.width >= 389 && b.height >= 840, JSON.stringify(b)); await calidad(p, 'm_asignar');
      await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      await abrir(p, '?area=5&tab=personas'); await p.getByRole('button', { name: /Permisos efectivos de/ }).first().click(); d = dialogo(p); await d.locator('.ar-resumen').waitFor(); await captura(p, 'm_05_permisos'); await calidad(p, 'm_permisos');
      await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      await abrir(p, '?area=3&tab=general'); await p.getByRole('button', { name: 'Desactivar…' }).click(); d = dialogo(p); await d.locator('.ar-pasos').waitFor();
      await captura(p, 'm_06_desactivar'); await p.keyboard.press('Escape'); await d.waitFor({ state: 'detached' });
      await p.getByRole('tab', { name: 'Requerimientos' }).click(); await p.waitForTimeout(300); await captura(p, 'm_07_requerimientos');
      await abrir(p, '?area=5&tab=alm'); await captura(p, 'm_08_almacenes'); await calidad(p, 'm_almacenes');
      await p.getByRole('button', { name: '‹ Volver a las áreas' }).click(); await p.locator('.ar-kpis').waitFor();
      await p.getByRole('button', { name: 'Nueva área' }).click(); await p.locator('#ar-ft').waitFor(); await captura(p, 'm_09_nueva_area'); await calidad(p, 'm_nueva');
    }, p); await ctx.close(); }
  await browser.close();
  const fallos = R.filter(r => !r.pass);
  fs.writeFileSync(path.join(OUT, 'E2E_UAT010.json'), JSON.stringify({ total: R.length, pass: R.length - fallos.length, fallos, inyeccion_antivirus_local: [...ANTIVIRUS], resultados: R }, null, 1));
  if (ANTIVIRUS.size) console.log('AVISO: el antivirus local inyecta un script en las páginas (no es una petición de Kardex):', [...ANTIVIRUS].join(', '));
  console.log(`TOTAL ${R.length - fallos.length}/${R.length}`); process.exitCode = fallos.length ? 1 : 0;
})();
