// Shared CSV export (opens in Excel): UTF-8 BOM, CRLF, quoted cells and formula-injection protection.
// Extracted from the original ReportesPage trend exporter; output format unchanged.
export type CeldaCsv = string | number | null | undefined;

// Numeric text from the API (e.g. "-5.000") stays numeric; any other text that a spreadsheet could run as a formula
// (leading =, +, -, @, tab or carriage return, also after spaces) is neutralised with an apostrophe.
export function celdaCsv(value: CeldaCsv): string {
  let texto = value === null || value === undefined ? '' : String(value);
  if (typeof value === 'string' && !/^-?\d+(\.\d+)?$/.test(value) && /^[\s]*[=+\-@\t\r]/.test(texto)) texto = "'" + texto;
  return '"' + texto.replaceAll('"', '""') + '"';
}

export function contenidoCsv(rows: CeldaCsv[][]): string {
  return '﻿' + rows.map(row => row.map(celdaCsv).join(',')).join('\r\n');
}

export function descargarCsv(nombre: string, rows: CeldaCsv[][]): void {
  const blob = new Blob([contenidoCsv(rows)], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob), link = document.createElement('a');
  link.href = url; link.download = nombre.replace(/[\\/:*?"<>|]/g, '_'); link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}

/** Reads every server page with the active filters; refuses partial exports above the cap. */
export async function leerTodasLasPaginas<T>(cargar: (pagina: number, limite: number) => Promise<{ items: T[]; total: number }>, maximo = 10000): Promise<T[]> {
  const limite = 100, items: T[] = [];
  for (let pagina = 1; ; pagina++) {
    const data = await cargar(pagina, limite);
    if (data.total > maximo) throw new Error(`La exportación supera ${maximo.toLocaleString('es-PE')} registros. Acota los filtros (por ejemplo, el rango de fechas).`);
    items.push(...data.items);
    if (!data.items.length || items.length >= data.total) return items;
  }
}
