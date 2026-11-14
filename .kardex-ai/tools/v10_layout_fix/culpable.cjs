// Lista los elementos visibles cuyo borde derecho supera el ancho útil de .kx-main (solo lectura).
const { chromium } = require(process.env.PWC);
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROMIUM_EXE, headless: true });
  const [w, h] = (process.env.VENTANA || '390x844').split('x').map(Number);
  const p = await (await b.newContext({ viewport: { width: w, height: h }, isMobile: w < 600, hasTouch: w < 600 })).newPage();
  await p.goto(process.env.BASE + '/login'); await p.fill('input[name=username]', 'admin.uat'); await p.fill('input[type=password]', process.env.PW_ADMIN);
  await Promise.all([p.waitForURL(u => !u.pathname.startsWith('/login')), p.keyboard.press('Enter')]);
  await p.goto(process.env.BASE + process.env.RUTA); await p.waitForLoadState('networkidle').catch(() => {}); await p.waitForTimeout(500);
  console.log(JSON.stringify(await p.evaluate(() => { const m = document.querySelector('#main-content'), lim = m.getBoundingClientRect().left + m.clientWidth;
    return [...m.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2 && r.right > lim + 1; }).slice(0, 8)
      .map(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return `${e.tagName}.${String(e.className).slice(0, 40)} L${Math.round(r.left)} R${Math.round(r.right)} vis=${s.visibility} clip=${s.clipPath} ov=${getComputedStyle(e.parentElement).overflowX}`; }); }), null, 1));
  await b.close();
})();
