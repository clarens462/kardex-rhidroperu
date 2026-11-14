// Cadena de ancestros del h1 con su padding/margin efectivo: localiza qué regla da el margen interior en cada página. Solo lectura.
const { chromium } = require(process.env.PWC);
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await p.goto(process.env.BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
  for (const r of process.env.RUTAS.split(',')) {
    await p.goto(process.env.BASE + r); await p.waitForLoadState('networkidle').catch(() => {}); await p.waitForTimeout(400);
    console.log(r, JSON.stringify(await p.evaluate(() => { const o = []; for (let e = document.querySelector('#main-content h1'); e && e.id !== 'main-content'; e = e.parentElement) { const s = getComputedStyle(e); o.push(`${e.tagName.toLowerCase()}.${String(e.className).split(' ').join('.')} pad=${s.paddingLeft}/${s.paddingRight} mar=${s.marginLeft} maxw=${s.maxWidth}`); } return o; })));
  }
  await b.close();
})();
