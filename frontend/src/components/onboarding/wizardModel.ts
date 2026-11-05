import type { LoteInicial } from '../../api/onboardingProductos';

export type PasoInicial = 1 | 2 | 3 | 4 | 5;
export const pasosIniciales = ['Preparación', 'Plantilla Excel', 'Revisar y confirmar productos', 'Inventario inicial (opcional)', 'Resultado'];
export const MAX_EXCEL_INICIAL = 10 * 1024 * 1024;

export function productosConfirmados(lote: LoteInicial | null) {
  return lote?.estado === 'PRODUCTOS' || lote?.estado === 'COMPLETADO';
}
export function pasoDisponible(paso: PasoInicial, lote: LoteInicial | null) {
  return paso <= 2 || (paso === 3 ? !!lote : productosConfirmados(lote));
}
export function pasoDesdeServidor(lote: LoteInicial | null): PasoInicial {
  return lote?.estado === 'COMPLETADO' ? 5 : lote?.estado === 'PRODUCTOS' ? 4 : lote ? 3 : 1;
}
/** Both snapshots came from the server; a late read cannot undo a confirmed POST. */
export function loteMasReciente(incoming: LoteInicial | null, confirmed: LoteInicial | null): LoteInicial | null {
  if (!incoming || !confirmed || incoming.id !== confirmed.id) return incoming;
  const rank = { VALIDADO: 1, PRODUCTOS: 2, COMPLETADO: 3 };
  return rank[confirmed.estado] > rank[incoming.estado] ? confirmed : incoming;
}
export function pasoRestaurado(lote: LoteInicial | null, vista: string | null): PasoInicial {
  const proposed = Number(vista);
  return Number.isInteger(proposed) && proposed >= 1 && proposed <= 5 && pasoDisponible(proposed as PasoInicial, lote)
    ? proposed as PasoInicial : pasoDesdeServidor(lote);
}
export function errorArchivoInicial(file: Pick<File, 'name' | 'size'>): string | null {
  if (!file.name.toLowerCase().endsWith('.xlsx')) return 'Selecciona un archivo .xlsx. No se admiten .xls ni otros formatos.';
  if (!file.size) return 'El archivo está vacío. Selecciona una plantilla completada.';
  if (file.size > MAX_EXCEL_INICIAL) return 'El archivo supera el límite de 10 MiB. Reduce su tamaño antes de validarlo.';
  return null;
}

/** Sum server-validated four-decimal amounts exactly; never use binary floats. */
export function sumarValoresIniciales(values: string[]): string | null {
  let total = 0n;
  for (const value of values) {
    if (!/^\d+(\.\d{1,4})?$/.test(value)) return null;
    const [whole, decimal = ''] = value.split('.');
    total += BigInt(whole) * 10000n + BigInt(decimal.padEnd(4, '0'));
  }
  return `${total / 10000n}.${(total % 10000n).toString().padStart(4, '0')}`;
}
export function importeInicial(value: string | null) {
  return value === null ? 'Consulta el detalle' : `S/ ${value}`;
}
