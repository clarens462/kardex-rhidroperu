// GRE DEMO de extremo a extremo DESDE EL NAVEGADOR para UNA empresa (la de la obra OBRA) (simulador SUNAT local; datos ficticios).
// Inicio de sesión → entrega con GRE → datos GRE → validación → reserva de número → XML → envío simulado → ticket → consulta →
// CDR simulada verificada contra la autoridad DEMO → descargas rotuladas. Entorno: PWC, CHROMIUM_EXE, BASE, OUT, U_ADMIN, PW_ADMIN, ESCENARIO,
// OBRA (texto de la obra), LLEGADA (dirección de la obra), SERIE (serie GRE de su empresa), RAZON (razón social que debe ir en el XML).
const { chromium } = require(process.env.PWC);
const fs = require('fs'), path = require('path');
const BASE = process.env.BASE, OUT = process.env.OUT, ESC = process.env.ESCENARIO || 'OBSERVADA';
const OBRA = process.env.OBRA || 'Río Claro', LLEGADA = process.env.LLEGADA || 'Ficticio 200', SERIE = process.env.SERIE, RAZON = process.env.RAZON;
const escapar = t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const R = []; let n = 0;
const ok = (id, pass, info = '') => { R.push({ id, pass: !!pass, info: String(info).slice(0, 400) }); console.log(pass ? 'PASS' : 'FAIL', id, info ? '· ' + String(info).slice(0, 220) : ''); };
const foto = async (p, nombre) => p.screenshot({ path: path.join(OUT, `${String(++n).padStart(2, '0')}-${nombre}.png`), fullPage: true });
const visibles = async (p, sel) => [...new Set(await p.evaluate(s => [...document.querySelectorAll(s)].filter(e => e.offsetParent !== null)
  .map(e => (e.getAttribute('aria-label') || e.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 80)).filter(Boolean), sel))];
async function elegirOpcion(sel, patron) {
  const v = await sel.evaluate((s, pat) => { const o = [...s.options].find(o => new RegExp(pat, 'i').test(o.textContent) && o.value); return o ? o.value : null; }, patron);
  if (v === null) throw new Error('Sin opción ' + patron); await sel.selectOption(v);
}
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true }); const p = await ctx.newPage(); p.setDefaultTimeout(120000);
  const errores = []; p.on('pageerror', e => errores.push(e.message));
  // 1. Inicio de sesión
  await p.goto(BASE + '/login'); await p.fill('input[name=username]', process.env.U_ADMIN); await p.fill('input[type=password]', process.env.PW_ADMIN);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 30000 }), p.keyboard.press('Enter')]); ok('01_login', true);
  // 2. Entrega de prueba
  await p.goto(BASE + '/almacen/entregas'); await p.waitForLoadState('networkidle');
  const pr = p.getByRole('combobox', { name: /Proyecto/ }); await pr.click(); await pr.fill(OBRA.split(' ')[0]); await p.getByRole('option', { name: new RegExp(escapar(OBRA)) }).first().click();
  for (const [cod, cant] of [['MAT-VAL', '3'], ['MAT-FIE', '2']]) {   // UND: unit with a reviewed SUNAT equivalence
    const m = p.getByRole('combobox', { name: 'Agregar material' }); await m.click(); await m.fill(cod); await p.getByRole('option', { name: new RegExp(cod) }).first().click();
    const q = p.getByRole('textbox', { name: new RegExp('^Cantidad de .*' + (cod === 'MAT-VAL' ? 'Válvula' : 'Fierro')) }); await q.fill(cant); await q.blur();
  }
  ok('02_entrega_con_materiales', await p.getByRole('button', { name: /^Quitar/ }).count() === 2);
  // 3. Datos GRE
  await p.getByRole('checkbox', { name: /Preparar GRE/ }).check();
  await p.getByText('Cargando datos de la GRE').waitFor({ state: 'detached', timeout: 30000 }).catch(() => {});
  const a = p.locator('aside, .gre-panel').first();
  await elegirOpcion(p.getByLabel(/^Transporte/), 'privado');
  await elegirOpcion(p.getByLabel(/^Vehículo/), 'ENS100');
  const cond = p.getByLabel(/^Conductor/); if (!(await cond.inputValue())) await elegirOpcion(cond, 'Carlos');
  await p.getByLabel(/^Peso bruto/).fill('250.000');
  await elegirOpcion(p.getByLabel(/^Motivo/), '^Otros|13');
  const desc = p.getByLabel(/^Descripción/); if (await desc.count()) await desc.fill('Traslado DEMO a obra (sin validez tributaria)');
  await foto(p, 'formulario-gre');
  const faltan = await p.getByText(/Para preparar la GRE falta/).count();
  ok('03_formulario_gre_completo', faltan === 0, faltan ? await p.getByText(/Para preparar la GRE falta/).innerText() : 'sin faltantes');
  // 4. Validación de obligatorios: quitar el peso debe bloquear
  await p.getByLabel(/^Peso bruto/).fill(''); await p.waitForTimeout(300);
  ok('04_obligatorios_bloquean', await p.getByText(/Para preparar la GRE falta: .*peso/i).count() === 1 && await p.getByRole('button', { name: /Revisar y confirmar con GRE/ }).isDisabled());
  await p.getByLabel(/^Peso bruto/).fill('250.000'); await p.waitForTimeout(300);
  // 5. Revisar y confirmar
  await p.getByRole('button', { name: /Revisar y confirmar con GRE/ }).click(); await p.getByText(/Procesando/).first().waitFor({ state: 'detached', timeout: 90000 }).catch(() => {}); await p.waitForTimeout(1500);
  await foto(p, 'revision');
  ok('05_revision_antes_de_confirmar', await p.getByRole('dialog').getByText('Confirmar entrega').count() >= 1 || await p.getByText('Confirmar entrega').count() >= 1);
  await p.getByRole('button', { name: 'Confirmar y descontar stock' }).click();
  await p.getByText(/Procesando|Preparando/).first().waitFor({ state: 'detached', timeout: 120000 }).catch(() => {}); await p.waitForTimeout(2500);
  await foto(p, 'entrega-registrada');
  ok('06_entrega_registrada', await p.getByText(/Entrega registrada\. Movimiento #\d+/).count() === 1);
  // 6. Previsualización de los datos de la GRE antes de reservar número
  await p.getByText('Datos de la GRE (sin correlativo)').click(); await p.waitForTimeout(500); await foto(p, 'previsualizacion-gre');
  const prev = (await p.locator('details', { hasText: 'Datos de la GRE' }).innerText()).replace(/\s+/g, ' ');
  fs.writeFileSync(path.join(OUT, 'previsualizacion.txt'), prev);
  ok('07_previsualizacion', /Partida/.test(prev) && /Llegada/.test(prev) && new RegExp(escapar(LLEGADA)).test(prev) && /Destinatario/.test(prev) && /ENS100/.test(prev) && /Peso bruto 250/.test(prev) && /Motivo .*Traslado DEMO/.test(prev) && /Inicio del traslado \d{4}-\d{2}-\d{2}/.test(prev) && /Bienes 2 líneas/.test(prev), prev.slice(0, 220));
  await p.getByLabel('Serie GRE').selectOption({ label: SERIE });   // the company may have more than one active series
  ok('08_serie_demo', (await p.getByLabel('Serie GRE').inputValue()) !== '' && (await p.getByLabel('Serie GRE').locator('option:checked').textContent()).includes(SERIE));
  // 7. Reservar número y preparar XML firmado (DEMO: certificado sintético local)
  await p.getByRole('button', { name: 'Reservar número y preparar envío' }).click();
  const panel = p.locator('.gre-envio'); await panel.getByText('MODO DEMO').waitFor({ timeout: 90000 });
  await foto(p, 'envio-preparado');
  const reNum = new RegExp(SERIE + '-\\d+'); const num = ((await panel.innerText()).match(reNum) || [''])[0] || ((await p.locator('body').innerText()).match(reNum) || [''])[0];
  ok('09_xml_preparado', await panel.getByText('Pendiente de envío').count() >= 1 && await panel.getByText(/En cola de envío/).count() === 1, 'numero ' + num);
  // 8. Simular envío -> ticket
  await panel.getByLabel('Respuesta simulada').selectOption(ESC);
  await panel.getByRole('button', { name: 'Simular envío' }).click(); await panel.getByText(/Enviado, ticket recibido/).waitFor({ timeout: 60000 });
  const ticket = ((await panel.innerText()).match(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/) || [''])[0];
  ok('10_ticket_simulado', !!ticket && /sintético, no emitido por SUNAT/.test(await panel.innerText()), ticket); await foto(p, 'ticket');
  // 9. Consultar resultado -> CDR simulada verificada contra la autoridad DEMO
  await panel.getByRole('button', { name: /Consultar resultado/ }).click(); await panel.getByText(/Firma de la CDR/).waitFor({ timeout: 60000 });
  const txt = (await panel.innerText()).replace(/\s+/g, ' '); await foto(p, 'resultado-cdr');
  const esperado = { ACEPTADA: 'Simulación: Aceptada', OBSERVADA: 'Simulación: Aceptada con observaciones', RECHAZADA: 'Simulación: Rechazada' }[ESC];
  ok('11_estado_rotulado_simulado', txt.includes(esperado) && /sin validez ante SUNAT/.test(txt) && /Aceptación SUNAT No/.test(txt), txt.match(/Simulación:[^·]*/)?.[0]);
  ok('12_cdr_verificada_autoridad_demo', /Firma de la CDR verificada contra la autoridad DEMO FICTICIA/.test(txt) && /Validez tributaria: ninguna/.test(txt));
  ok('13_etapas_sunat_no_marcadas', await p.locator('.gre-envio-etapas li.is-done', { hasText: 'Aceptado por SUNAT' }).count() === 0);
  // 10. Descargas rotuladas
  for (const [boton, ext] of [['Descargar XML preparado', '.xml'], ['Descargar CDR de ensayo', '.zip']]) {
    const [d] = await Promise.all([p.waitForEvent('download', { timeout: 30000 }), panel.getByRole('button', { name: boton }).click()]);
    const destino = path.join(OUT, d.suggestedFilename()); await d.saveAs(destino); const b = fs.readFileSync(destino);
    const bien = d.suggestedFilename().startsWith('SIMULADO-') && d.suggestedFilename().endsWith(ext) && (ext === '.xml' ? b.includes('SignatureValue') && b.includes(RAZON) && b.includes(SERIE + '-') : b.slice(0, 2).toString() === 'PK');
    ok('14_descarga' + ext, bien, d.suggestedFilename() + ' ' + b.length + ' bytes');
  }
  await foto(p, 'final');
  fs.writeFileSync(path.join(OUT, 'RESULTADOS.json'), JSON.stringify(R, null, 1));
  ok('sin_errores_js', errores.length === 0, errores.join(' | '));
  await browser.close();
  process.exitCode = R.every(r => r.pass) ? 0 : 1;
})().catch(e => { console.error('EXCEPCION', e.message.split('\n')[0]); process.exit(2); });
