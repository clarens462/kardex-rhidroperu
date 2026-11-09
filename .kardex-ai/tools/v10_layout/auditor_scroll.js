// UAT-003 scroll/height auditor, evaluated inside the page. Returns findings; legitimate inner regions are exempt.
// Exempt: open dialogs (own scroll), sidebar nav (.nvl/.rg, separate column), textarea/select, combobox popups,
// horizontal-only table scrollers (.erp-table-scroll / role=region with overflow-x).
window.__auditarScroll = function () {
  const vw = innerWidth, vh = innerHeight, F = [];
  const visible = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const nombre = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 3).join('.') : '');
  const dentroDialogo = e => !!e.closest('dialog[open], [role=dialog]');
  const exento = e => e.matches('textarea, select, .nvl, .rg, .compra-combobox-popup, [role=listbox]') || !!e.closest('.na');
  // Justified inner region: accessible (named region, keyboard focusable) and bounded by max-height.
  const justificada = e => e.matches('[role=region][aria-label][tabindex="0"], [role=region][aria-labelledby][tabindex="0"]') && getComputedStyle(e).maxHeight !== 'none';
  const regionesJustificadas = [];
  const doc = document.scrollingElement;
  const modalAbierto = [...document.querySelectorAll('dialog[open]')].some(d => d.matches(':modal'));
  const docV = doc.scrollHeight > vh + 1, docH = doc.scrollWidth > vw + 1;
  // 1) vertical scrollers outside dialogs
  const scrollers = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!visible(e) || exento(e) || dentroDialogo(e)) continue;
    const s = getComputedStyle(e);
    const oy = s.overflowY;
    if ((oy === 'auto' || oy === 'scroll') && e.scrollHeight > e.clientHeight + 2) { if (justificada(e)) regionesJustificadas.push(nombre(e)); else scrollers.push(e); }
    if (oy === 'scroll' && !(e.scrollHeight > e.clientHeight + 2)) F.push({ tipo: 'BARRA_SIEMPRE_VISIBLE', el: nombre(e) });
    if (s.overflowX === 'scroll' && !(e.scrollWidth > e.clientWidth + 2)) F.push({ tipo: 'BARRA_SIEMPRE_VISIBLE', el: nombre(e) + ' (x)' });
  }
  const verticales = scrollers.map(nombre);
  if (docV) verticales.unshift('documento');
  // nested: any two vertical scrollers where one contains the other, or document + an inner one.
  const anidados = [];
  for (const a of scrollers) for (const b of scrollers) if (a !== b && a.contains(b)) anidados.push(`${nombre(a)} > ${nombre(b)}`);
  if (docV && scrollers.length) anidados.push(`documento + ${scrollers.map(nombre).join(', ')}`);
  for (const n of anidados) F.push({ tipo: 'SCROLL_VERTICAL_ANIDADO', el: n });
  if (scrollers.length + (docV ? 1 : 0) > 1 && !anidados.length) F.push({ tipo: 'VARIAS_REGIONES_VERTICALES', el: verticales.join(' | ') });
  // 2) global horizontal scroll
  const main = document.querySelector('main') || document.body;
  if (docH) F.push({ tipo: 'SCROLL_HORIZONTAL_GLOBAL', el: `documento ${doc.scrollWidth}>${vw}` });
  if (main.scrollWidth > main.clientWidth + 2 && getComputedStyle(main).overflowX !== 'hidden') F.push({ tipo: 'SCROLL_HORIZONTAL_GLOBAL', el: `main ${main.scrollWidth}>${main.clientWidth}` });
  // 3) controls clipped/out of reach
  for (const c of document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [tabindex="0"]')) {
    if (modalAbierto) break; // background is inert while a modal dialog is open (by design)
    if (!visible(c) || dentroDialogo(c) || c.closest('.na, .skip-link, .vh') || c.matches('.skip-link')) continue;
    const r = c.getBoundingClientRect();
    let p = c.parentElement, recortado = null;
    while (p && p !== document.body) {
      const s = getComputedStyle(p);
      const pr = p.getBoundingClientRect();
      const fueraX = r.right > pr.right + 1 || r.left < pr.left - 1, fueraY = r.bottom > pr.bottom + 1 || r.top < pr.top - 1;
      if (/auto|scroll/.test(s.overflowX) && fueraX && p.scrollWidth > p.clientWidth) break; // reachable by scrolling this region
      if (/auto|scroll/.test(s.overflowY) && fueraY && p.scrollHeight > p.clientHeight) break;
      if ((s.overflowX === 'hidden' || s.overflowX === 'clip') && fueraX) { recortado = p; break; }
      if ((s.overflowY === 'hidden' || s.overflowY === 'clip') && fueraY) { recortado = p; break; }
      p = p.parentElement;
    }
    if (recortado) { // keyboard check: a visually hidden control that is revealed on focus (e.g. mobile thead :focus-within) is reachable
      const previo = document.activeElement; c.focus({ preventScroll: true }); const f = c.getBoundingClientRect(), pr = recortado.getBoundingClientRect();
      const visibleConFoco = document.activeElement === c && f.width > 2 && f.height > 2 && f.right <= pr.right + 1 && f.left >= pr.left - 1 && f.bottom <= pr.bottom + 1 && f.top >= pr.top - 1;
      c.blur(); previo?.focus?.({ preventScroll: true }); if (visibleConFoco) recortado = null; }
    if (recortado && !c.closest('.vh, [aria-hidden=true]')) F.push({ tipo: 'CONTROL_RECORTADO', el: `${nombre(c)} "${(c.getAttribute('aria-label') || c.textContent || c.name || '').trim().slice(0, 30)}" en ${nombre(recortado)}` });
    if (r.left < -1 || r.right > vw + 1) { const hs = c.closest('.erp-table-scroll, [role=region]'); if (!hs) F.push({ tipo: 'CONTROL_FUERA_VIEWPORT', el: `${nombre(c)} "${(c.textContent || '').trim().slice(0, 30)}" x=${Math.round(r.left)}..${Math.round(r.right)}` }); }
  }
  // 4) elements wider than viewport (not inside a horizontal scroller)
  for (const e of main.querySelectorAll('*')) {
    if (!visible(e) || dentroDialogo(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.right > vw + 1 && !e.closest('.erp-table-scroll, [role=region], .history-table, table') ) { let hs = e.parentElement, ok = false; while (hs && hs !== main) { const s = getComputedStyle(hs); if ((s.overflowX === 'auto' || s.overflowX === 'scroll')) { ok = true; break; } hs = hs.parentElement; } if (!ok) { F.push({ tipo: 'DESBORDA_VIEWPORT', el: `${nombre(e)} right=${Math.round(r.right)}` }); break; } }
  }
  // 5) excessive empty space: inside the main scroll region, space below the last content
  const region = scrollers.find(e => e.matches('main, .kx-main')) || (docV ? doc : null);
  let vacio = 0, alturaContenido = 0;
  {
    const raiz = main; let fondo = 0;
    for (const e of raiz.querySelectorAll('*')) {
      if (!visible(e) || dentroDialogo(e) || e.children.length) continue;
      const r = e.getBoundingClientRect(); fondo = Math.max(fondo, r.bottom + (region === doc ? scrollY : 0) + (region && region !== doc ? region.scrollTop : 0));
    }
    const top = main.getBoundingClientRect().top;
    alturaContenido = Math.round(fondo - top);
    const total = region ? (region === doc ? doc.scrollHeight - top : region.scrollHeight) : main.clientHeight;
    vacio = Math.round(total - alturaContenido);
    if (region && vacio > 160) F.push({ tipo: 'ESPACIO_VACIO_EXCESIVO', el: `${vacio}px bajo el contenido (desplazable)` });
  }
  // 6) forced heights: in-flow boxes inside main at least as tall as the viewport with little content
  for (const e of main.querySelectorAll('*')) {
    if (!visible(e) || dentroDialogo(e)) continue;
    const s = getComputedStyle(e), mh = parseFloat(s.minHeight), h = parseFloat(s.height);
    if ((mh >= vh * 0.95 || (s.height.endsWith('px') && h >= vh * 0.95 && /vh|dvh/.test(e.getAttribute('style') || ''))) && e !== main) F.push({ tipo: 'ALTURA_FORZADA', el: `${nombre(e)} min-height=${s.minHeight}` });
  }
  return { vw, vh, verticales, regionesJustificadas, documentoV: docV, alturaContenido, vacio, hallazgos: F.filter((x, i, a) => a.findIndex(y => y.tipo === x.tipo && y.el === x.el) === i) };
};
