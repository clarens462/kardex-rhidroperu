import { ArchivoDescargaError } from './client';

/** Formats Kardex renders inline. Anything else (XML, ZIP, SVG, HTML…) is only offered as a download. */
export type FormatoVista = 'pdf' | 'jpeg' | 'png' | 'webp';
export const MIME_VISTA: Record<FormatoVista, string> = { pdf: 'application/pdf', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp' };
export const ETIQUETA_FORMATO: Record<FormatoVista, string> = { pdf: 'PDF', jpeg: 'Imagen JPEG', png: 'Imagen PNG', webp: 'Imagen WebP' };
/** Larger files are still downloadable, but not rendered inside Kardex. */
export const LIMITE_VISTA_BYTES = 30 * 1024 * 1024;

export type ArchivoInspeccionado = { formato: FormatoVista | null; extension: string; demasiadoGrande: boolean };

const AVISO_ANTIVIRUS = 'Un antivirus o filtro web del equipo pudo bloquear la respuesta; intenta nuevamente o revisa su configuración.';

function formatoDeclarado(blob: Blob, nombre: string): FormatoVista | null {
  const mime = blob.type.split(';')[0].trim().toLowerCase(), ext = nombre.split('.').pop()?.toLowerCase() ?? '';
  if (mime === 'application/pdf' || ext === 'pdf') return 'pdf';
  if (mime === 'image/jpeg' || ext === 'jpg' || ext === 'jpeg') return 'jpeg';
  if (mime === 'image/png' || ext === 'png') return 'png';
  if (mime === 'image/webp' || ext === 'webp') return 'webp';
  return null;
}

function formatoReal(b: Uint8Array): FormatoVista | null {
  const ascii = (inicio: number, texto: string) => [...texto].every((c, i) => b[inicio + i] === c.charCodeAt(0));
  if (ascii(0, '%PDF-')) return 'pdf';
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return 'jpeg';
  if ([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a].every((v, i) => b[i] === v)) return 'png';
  if (ascii(0, 'RIFF') && ascii(8, 'WEBP')) return 'webp';
  return null;
}

/**
 * Checks the received bytes, not the declared type: an empty body (e.g. an intercepted 204), a truncated PDF
 * or a file whose content does not match its PDF/image name is rejected, so no fake document is shown or saved.
 */
export async function inspeccionarArchivo(blob: Blob, nombre: string): Promise<ArchivoInspeccionado> {
  const extension = nombre.includes('.') ? nombre.split('.').pop()!.toLowerCase() : '';
  if (!blob.size) throw new ArchivoDescargaError(`El archivo llegó vacío. ${AVISO_ANTIVIRUS}`);
  const declarado = formatoDeclarado(blob, nombre), real = formatoReal(new Uint8Array(await blob.slice(0, 16).arrayBuffer()));
  const esperaImagen = declarado !== null && declarado !== 'pdf';
  if (declarado === 'pdf' && real !== 'pdf') throw new ArchivoDescargaError(`El archivo no es un PDF válido o llegó dañado. ${AVISO_ANTIVIRUS}`);
  if (esperaImagen && (real === null || real === 'pdf')) throw new ArchivoDescargaError('La imagen llegó dañada o no corresponde a un formato JPG, PNG o WebP.');
  if (real === 'pdf' && !new TextDecoder().decode(await blob.slice(-2048).arrayBuffer()).includes('%%EOF'))
    throw new ArchivoDescargaError(`El PDF llegó incompleto o dañado. ${AVISO_ANTIVIRUS}`);
  return { formato: real, extension, demasiadoGrande: blob.size > LIMITE_VISTA_BYTES };
}

/** Direct download for formats without preview (e.g. XML): the bytes are verified first, so an empty response is never saved. */
export async function descargarArchivoVerificado(cargar: () => Promise<Blob>, nombre: string): Promise<void> {
  const blob = await cargar();
  await inspeccionarArchivo(blob, nombre);
  guardarArchivo(blob, nombre);
}

/** Saves the exact bytes received (no re-encoding) under a filesystem-safe name. */
export function guardarArchivo(blob: Blob, nombre: string): void {
  const url = URL.createObjectURL(blob), link = document.createElement('a');
  link.href = url; link.download = nombre.replace(/[\\/:*?"<>|]/g, '_'); link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}
