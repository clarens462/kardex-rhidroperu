/** Only receipt/navigation metadata; business data is always recovered from the API. */
export function guardarContextoModal(scope: string, params: URLSearchParams) {
  if (!params.get('almacen') || !params.get('lote')) return;
  try { sessionStorage.setItem(`${scope}:${params.get('almacen')}`, JSON.stringify({ lote: params.get('lote'), paso: params.get('paso'), modo: params.get('modo') })); } catch { /* The current URL remains recoverable. */ }
}
export function cambiarContextoAlmacen(scope: string, params: URLSearchParams, id: number) {
  guardarContextoModal(scope, params);
  const next = new URLSearchParams(params);
  for (const key of ['modal', 'lote', 'paso', 'modo']) next.delete(key);
  next.set('almacen', String(id));
  try {
    const saved = JSON.parse(sessionStorage.getItem(`${scope}:${id}`) ?? 'null');
    if (saved && typeof saved.lote === 'string') {
      next.set('lote', saved.lote);
      if (typeof saved.paso === 'string') next.set('paso', saved.paso);
      if (saved.modo === 'manual') next.set('modo', 'manual');
    }
  } catch { /* Invalid local metadata cannot authorize a receipt. */ }
  return next;
}
