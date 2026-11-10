// UAT-008 E2E desde la interfaz real contra la instancia DESECHABLE DEV_UAT008 (5280), restaurada a la sembrada. Datos ficticios; contraseñas por entorno (DPAPI).
// Escritorio 1440: Maestros → Proyectos (condición fiscal, punto de recepción, código solo si es propio), emisión hacia obra de cliente con vista previa tipo
// guía, volver a editar y emitir, aviso del 04 hacia obra de cliente, 04 entre establecimientos propios, visor documental. Móvil 375: vista previa y emisión.
// Auditoría de scroll de UAT-003 en cada estado.
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, AUDITOR = fs.readFileSync(process.env.AUDITOR, 'utf8');
process.on('unhandledRejection', e => { console.error('UNHANDLED', String(e).slice(0, 300)); process.exitCode = 1; });
const R = []; fs.mkdirSync(path.join(OUT, 'capturas'), { recursive: true });
function ok(id, pass, info = '') { R.push({ id, pass: !!pass, info: String(info).slice(0, 500) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); }
async function caso(id, fn, p) { try { await fn(); } catch (e) { ok(id, false, 'EXCEPCION ' + e.message.split('\n')[0]); if (p) await captura(p, 'ERROR_' + id).catch(() => {}); } }
const CLAVES = { 'admin.uat': process.env.PW_ADMIN, 'almacen.uat': process.env.PW_ALMACEN };
const T = 60000;

async function sesion(browser, usuario, viewport) {
  const ctx = await browser.newContext({ viewport, hasTouch: viewport.width < 500, isMobile: viewport.width < 500 });
  await ctx.addInitScript(AUDITOR);
  const p = await ctx.newPage(); p.setDefaultTimeout(T);
  p.__externas = []; p.on('request', q => { const u = new URL(q.url()); if (!['127.0.0.1', 'localhost'].includes(u.hostname) && !u.protocol.startsWith('blob') && !u.protocol.startsWith('data')) p.__externas.push(q.url()); });
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', usuario); await p.fill('input[type=password]', CLAVES[usuario]);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: T }), p.keyboard.press('Enter')]);
  return { ctx, p };
}
const captura = (p, nombre) => p.screenshot({ path: path.join(OUT, 'capturas', nombre + '.png') });
const panel = p => p.locator('.sim-panel');
const tarea = p => p.locator('dialog.erp-task-dialog[open]');
async function api(p, metodo, ruta, cuerpo) {
  return p.evaluate(async ([metodo, ruta, cuerpo]) => { const t = localStorage.getItem('kardex_access_token');
    const x = await fetch(ruta, { method: metodo, headers: { Authorization: 'Bearer ' + t, 'Content-Type': 'application/json' }, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
    const ct = x.headers.get('content-type') || ''; return { status: x.status, json: ct.includes('json') ? await x.json() : null }; }, [metodo, ruta, cuerpo]);
}
async function auditar(p, id) {
  await p.waitForTimeout(400); const a = await p.evaluate(() => window.__auditarScroll());
  const ancho = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  ok('SCROLL_' + id, a.hallazgos.length === 0 && ancho <= 0, (a.hallazgos.map(h => `${h.tipo}:${h.el}`).join(' ; ') || `verticales=${a.verticales.length}`) + ` desborde_horizontal=${ancho}`);
}
async function elegir(p, etiqueta, texto, opcion) {
  const cb = p.getByRole('combobox', { name: etiqueta }); await cb.click(); await cb.fill(texto);
  await p.getByRole('option', { name: opcion }).first().click();
}
async function prepararEntrega(p, proyecto, codigo, cantidad) {
  await p.goto(BASE + '/almacen/entregas'); await p.getByText('Entorno de prueba').waitFor({ timeout: T });
  await elegir(p, 'Proyecto', proyecto.slice(0, 18), new RegExp(proyecto));
  await elegir(p, 'Agregar material', codigo, new RegExp(codigo));
  const q = p.locator('.entregas-lineas input.q').first(); await q.fill(String(cantidad)); await q.blur();
}
async function opcion(d, etiqueta, texto) { const v = await d.getByLabel(etiqueta).locator('option', { hasText: texto }).first().getAttribute('value'); await d.getByLabel(etiqueta).selectOption(v); }
async function abrirEmision(p) {
  await panel(p).getByRole('button', { name: 'Emitir GRE simulada' }).click();
  const d = tarea(p); await d.getByLabel(/^Punto de partida/).waitFor({ timeout: T }); await p.waitForTimeout(500); return d;
}
async function datosBasicos(d, motivo, descripcion) {
  await opcion(d, /^Punto de partida/, 'ALM-GEN'); await d.getByLabel(/^Motivo de traslado/).selectOption(motivo);
  if (descripcion) await d.getByLabel(/^Descripción del motivo/).fill(descripcion);
  await d.getByLabel(/^Modalidad de transporte/).selectOption('02'); await opcion(d, /^Vehículo/, 'ZZZ998');
}
function externas(vista, urls) {
  const otras = urls.filter(u => !/\.kaspersky-labs\.com\//.test(u));
  ok('UI_CERO_PETICIONES_SUNAT_' + vista, !urls.some(u => /sunat/i.test(u))); ok('UI_SIN_PETICIONES_EXTERNAS_' + vista, otras.length === 0, otras.slice(0, 3).join(' '));
}

(async () => {
  const browser = process.env.CHROMIUM_EXE ? await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true }) : await chromium.launch({ channel: 'msedge', headless: true });
  console.log('NAVEGADOR', browser.version());
  const { ctx: cB, p: b } = await sesion(browser, 'admin.uat', { width: 1440, height: 900 });
  const { ctx: cA, p: a } = await sesion(browser, 'almacen.uat', { width: 1440, height: 900 });

  await caso('UI_MAESTRO_CONDICION_FISCAL', async () => {
    await b.goto(BASE + '/maestros/proyectos'); await b.getByRole('button', { name: 'Editar proyecto Obra Ficticia Cerro Azul' }).click();
    const d = b.locator('dialog[open]').first(); await d.getByLabel(/^Condición fiscal del lugar/).waitFor();
    ok('MAESTRO_SIN_CODIGO_SIN_CLASIFICAR', await d.getByLabel(/^Código de establecimiento SUNAT/).count() === 0, 'sin clasificar y sin código: no se ofrece el código');
    await d.getByLabel(/^Condición fiscal del lugar/).selectOption('ESTABLECIMIENTO_PROPIO');
    ok('MAESTRO_CODIGO_SOLO_SI_PROPIO', await d.getByLabel(/^Código de establecimiento SUNAT/).count() === 1);
    await d.getByLabel(/^Condición fiscal del lugar/).selectOption('OBRA_CLIENTE');
    ok('MAESTRO_OBRA_CLIENTE_SIN_CODIGO', await d.getByLabel(/^Código de establecimiento SUNAT/).count() === 0);
    await d.getByLabel(/^Punto de recepción interno/).fill('Espacio asignado en obra del cliente');
    await d.getByLabel(/^Condición fiscal del lugar/).scrollIntoViewIfNeeded(); await captura(b, 'DESPUES_1440_01_maestro_obra_cliente'); await auditar(b, 'MAESTRO_1440');
    await d.getByRole('button', { name: 'Revisar y guardar' }).click();
    await b.getByRole('button', { name: 'Confirmar cambios' }).click(); await b.getByText('Proyecto guardado correctamente.').waitFor();
    const lista = (await api(b, 'GET', '/api/proyectos?limite=100')).json; const items = Array.isArray(lista) ? lista : lista.items ?? [];
    const cerro = items.find(x => x.nombre === 'Obra Ficticia Cerro Azul');
    ok('MAESTRO_GUARDADO', cerro?.clasificacion_ubicacion === 'OBRA_CLIENTE' && cerro?.punto_recepcion === 'Espacio asignado en obra del cliente', JSON.stringify({ c: cerro?.clasificacion_ubicacion, p: cerro?.punto_recepcion }));
  }, b);
  // Río Claro como establecimiento propio (por API, ya probado en la UI el mismo formulario).
  const rio = (await api(b, 'GET', '/api/proyectos?limite=100')).json; const rioId = (Array.isArray(rio) ? rio : rio.items).find(x => x.nombre === 'Obra Ficticia Río Claro').id;
  await api(b, 'PUT', `/api/maestros-gre/proyectos/${rioId}/recepcion`, { clasificacion_ubicacion: 'ESTABLECIMIENTO_PROPIO', codigo_establecimiento_sunat: '0002', punto_recepcion: 'Almacén de obra Río Claro' });

  let d;
  await caso('UI_DESTINO_OBRA_CLIENTE', async () => {
    await prepararEntrega(a, 'Obra Ficticia Cerro Azul', 'MAT-CEM', 2); d = await abrirEmision(a);
    await datosBasicos(d, '04');
    const nota = await d.locator('[data-clasificacion]').first().textContent();
    ok('UI_CONDICION_DEL_LUGAR_VISIBLE', /Obra o ubicación de cliente/.test(nota) && /Espacio asignado en obra del cliente/.test(nota) && /no lleva código de establecimiento de llegada/.test(nota), nota);
    ok('UI_04_A_OBRA_CLIENTE_AVISA', await d.getByRole('alert').filter({ hasText: 'solo corresponde a traslados entre establecimientos de la misma empresa' }).count() === 1
       && await d.getByLabel(/^Código de establecimiento de llegada/).count() === 0, 'aviso del motivo real; no pide código de llegada');
    await d.locator('[data-clasificacion]').first().scrollIntoViewIfNeeded(); await captura(a, 'DESPUES_1440_02_04_hacia_obra_cliente');
    await d.getByLabel(/^Motivo de traslado/).selectOption('13'); await d.getByLabel(/^Descripción del motivo/).fill('Materiales propios para ejecución de la obra del cliente');
    ok('UI_13_SIN_AVISO_04', await d.getByRole('alert').filter({ hasText: 'solo corresponde a traslados entre establecimientos' }).count() === 0);
  }, a);

  await caso('UI_VISTA_PREVIA_GUIA', async () => {
    const n0 = (await api(a, 'GET', '/api/gre-simulada')).json.length;
    await d.getByRole('button', { name: 'Revisar resumen' }).click(); await d.getByRole('heading', { name: 'Revisa antes de emitir' }).waitFor();
    const guia = d.locator('article.guia-doc'); await guia.waitFor(); const t = await guia.textContent();
    ok('PREVIA_BLOQUES_DE_GUIA', ['DOCUMENTO SIMULADO — SIN VALIDEZ TRIBUTARIA', 'GUÍA DE REMISIÓN REMITENTE', 'ENSAYO · SIMULADA', 'Destinatario', 'Empresa de transportes', 'Unidad de transporte y conductor', 'Observaciones:',
      'Motivo del traslado', 'Peso bruto total', 'N.º de ítems', 'Modalidad de traslado', 'sin QR', 'No se envía a SUNAT', 'No autoriza traslado real']
      .every(x => t.includes(x)), t.slice(0, 160));
    ok('PREVIA_DATOS_A_VALIDAR', ['RUC', 'Fecha de inicio del traslado', 'Punto de partida', 'Punto de llegada', '13 — ', 'Sustento: Materiales propios', 'ZZZ998', 'Carlos Ficticio Ramos', 'MAT-CEM', 'Obra o ubicación de cliente', 'N.º previsto ENSAYO-SIM-', 'Se confirma al emitir']
      .every(x => t.includes(x)), t.slice(0, 160));
    ok('PREVIA_NO_GUARDA', (await api(a, 'GET', '/api/gre-simulada')).json.length === n0);
    ok('PREVIA_ORIGENES_DISPONIBLES', /Desde almacén/.test(await d.locator('.sim-resumen').textContent()));
    await captura(a, 'DESPUES_1440_03_vista_previa_guia'); await auditar(a, 'PREVIA_1440');
    await guia.locator('.guia-tabla').scrollIntoViewIfNeeded(); await captura(a, 'DESPUES_1440_04_vista_previa_bienes');
    await guia.locator('.guia-aviso').scrollIntoViewIfNeeded(); await captura(a, 'DESPUES_1440_07_vista_previa_pie');
    await d.getByRole('button', { name: 'Volver a editar' }).click(); await d.getByLabel(/^Observaciones/).fill('Entregar al responsable del espacio asignado.');
    await d.getByRole('button', { name: 'Revisar resumen' }).click(); await d.locator('article.guia-doc').waitFor();
    ok('PREVIA_REFLEJA_EDICION', /Entregar al responsable del espacio asignado/.test(await d.locator('article.guia-doc').textContent()));
    await d.getByRole('button', { name: 'Confirmar y emitir GRE simulada' }).click(); await panel(a).locator('.sim-estado').waitFor();
    const id = Number(new URL(a.url()).searchParams.get('gre_simulada')); const g = (await api(a, 'GET', `/api/gre-simulada/${id}`)).json;
    ok('EMISION_IGUAL_A_PREVIA', /^ENSAYO-SIM-\d{6}$/.test(g.numero) && g.observacion === 'Entregar al responsable del espacio asignado.' && g.traslado.origen_datos.campos.llegada.clasificacion === 'OBRA_CLIENTE'
       && !g.traslado.llegada.establecimiento, g.numero);
    await captura(a, 'DESPUES_1440_05_gre_emitida');
    await panel(a).getByRole('button', { name: 'Ver documento' }).click();
    const nativo = await a.evaluate(() => navigator.pdfViewerEnabled !== false);
    await (nativo ? a.locator('dialog.erp-private-file-preview[open] iframe.erp-preview-pdf') : a.locator('dialog.erp-private-file-preview[open]').getByText('Vista previa no disponible')).waitFor();
    const pdf = await a.evaluate(async id => { const r = await fetch(`/api/gre-simulada/${id}/pdf`, { headers: { Authorization: 'Bearer ' + localStorage.getItem('kardex_access_token') } });
      const b = new Uint8Array(await r.arrayBuffer()); const txt = new TextDecoder('latin1').decode(b); return { s: r.status, cab: txt.slice(0, 5), v2: txt.includes('Kardex UAT-008') }; }, id);
    ok('VISOR_DOCUMENTAL', pdf.s === 200 && pdf.cab === '%PDF-' && pdf.v2, `visor_nativo=${nativo} ${JSON.stringify(pdf)}`);
    await a.locator('dialog.erp-private-file-preview[open]').getByRole('button', { name: 'Cerrar' }).click();
  }, a);

  await caso('UI_04_ENTRE_PROPIOS', async () => {
    await prepararEntrega(a, 'Obra Ficticia Río Claro', 'MAT-CEM', 1); d = await abrirEmision(a); await datosBasicos(d, '04');
    ok('UI_04_PROPIO_PRECARGA_CODIGO', await d.getByLabel(/^Código de establecimiento de llegada/).inputValue() === '0002' && /Establecimiento fiscal propio/.test(await d.locator('[data-clasificacion]').first().textContent()));
    await d.getByRole('button', { name: 'Revisar resumen' }).click(); const guia = d.locator('article.guia-doc'); await guia.waitFor();
    ok('UI_04_PREVIA_CON_ESTABLECIMIENTOS', /establecimiento 0001/.test(await guia.textContent()) && /establecimiento 0002/.test(await guia.textContent()));
    await captura(a, 'DESPUES_1440_06_previa_04_propio');
    await d.getByRole('button', { name: 'Volver a editar' }).click(); await tarea(a).getByRole('button', { name: 'Cancelar' }).click();
    const salir = tarea(a).getByRole('button', { name: 'Cerrar sin continuar' }); if (await salir.isVisible().catch(() => false)) await salir.click();
  }, a);
  externas('1440', [...a.__externas, ...b.__externas]); await cA.close(); await cB.close();

  const { ctx: cM, p: m } = await sesion(browser, 'almacen.uat', { width: 375, height: 812 });
  await caso('UI_MOVIL_PREVIA', async () => {
    await prepararEntrega(m, 'Obra Ficticia Cerro Azul', 'MAT-CEM', 1); d = await abrirEmision(m);
    await datosBasicos(d, '13', 'Materiales propios para ejecución de la obra del cliente');
    await d.getByRole('button', { name: 'Revisar resumen' }).click(); const guia = d.locator('article.guia-doc'); await guia.waitFor();
    await captura(m, 'DESPUES_375_01_vista_previa_cabecera'); await auditar(m, 'PREVIA_375');
    ok('MOVIL_PREVIA_SIN_DESBORDE', await guia.evaluate(e => e.scrollWidth <= e.clientWidth + 1));
    await guia.locator('.guia-partes').scrollIntoViewIfNeeded(); await captura(m, 'DESPUES_375_02_vista_previa_traslado');
    await guia.locator('.guia-tabla').scrollIntoViewIfNeeded(); await captura(m, 'DESPUES_375_03_vista_previa_bienes');
    await guia.locator('.guia-aviso').scrollIntoViewIfNeeded(); await captura(m, 'DESPUES_375_04_vista_previa_pie');
    await d.getByRole('button', { name: 'Confirmar y emitir GRE simulada' }).click(); await panel(m).locator('.sim-estado').waitFor();
    ok('MOVIL_EMISION', /ENSAYO-SIM-\d{6}/.test(await panel(m).locator('.sim-estado').textContent()));
  }, m);
  externas('375', m.__externas); await cM.close(); await browser.close();
  fs.writeFileSync(path.join(OUT, 'E2E_UAT008.json'), JSON.stringify(R, null, 1));
  const f = R.filter(r => !r.pass); console.log('TOTAL', R.length, 'PASS', R.length - f.length, 'FAIL', f.length, f.map(r => r.id).join(','));
})();
