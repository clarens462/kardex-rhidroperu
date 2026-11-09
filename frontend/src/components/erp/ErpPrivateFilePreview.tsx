import { useEffect, useId, useRef, useState } from 'react';
import { mensajeApi } from '../../api/client';
import { ETIQUETA_FORMATO, LIMITE_VISTA_BYTES, MIME_VISTA, guardarArchivo, inspeccionarArchivo } from '../../api/archivoPrivado';
import type { FormatoVista } from '../../api/archivoPrivado';
import { IconDescargar } from '../../ui/iconBank';
import { ErpState } from './ErpFeedback';
import './ErpPrivateFilePreview.css';

/** A private document; `cargar` is the caller's authenticated API function (the backend enforces permissions and tenant). */
export type DocumentoPrivado = { nombre: string; cargar: () => Promise<Blob> };

type Vista =
  | { fase: 'cargando' }
  | { fase: 'error'; mensaje: string }
  | { fase: 'listo'; original: Blob; formato: FormatoVista | null; extension: string; url: string | null; aviso: string };

const ZOOM = [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4];
const tamano = (n: number) => n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024)).toLocaleString('es-PE')} KB` : `${(n / 1024 / 1024).toLocaleString('es-PE', { maximumFractionDigits: 1 })} MB`;
const nombreDescarga = (nombre: string, formato: FormatoVista | null) => /\.[a-z0-9]{2,5}$/i.test(nombre) || !formato ? nombre : `${nombre}.${formato === 'jpeg' ? 'jpg' : formato}`;
const visorPdfNativo =() => (navigator as Navigator & { pdfViewerEnabled?: boolean }).pdfViewerEnabled !== false;

/**
 * Shared document viewer (UAT-002): fetches through the authenticated API, validates the received bytes, previews
 * PDF/JPEG/PNG/WebP and downloads the original file only on request. Blob URLs are revoked on close, retry and unmount.
 */
export function ErpPrivateFilePreview({ documento, onClose }: { documento: DocumentoPrivado | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null), closeRef = useRef<HTMLButtonElement>(null), trigger = useRef<HTMLElement | null>(null), imgRef = useRef<HTMLImageElement>(null);
  const title = useId(), meta = useId();
  const [vista, setVista] = useState<Vista>({ fase: 'cargando' }), [intento, setIntento] = useState(0);
  const [zoom, setZoom] = useState<number | null>(null), [ancho, setAncho] = useState(0);
  const abierto = documento !== null;

  useEffect(() => {
    const dialog = ref.current; if (!dialog) return;
    if (abierto) {
      if (!dialog.open) { trigger.current = document.activeElement as HTMLElement | null; dialog.showModal(); closeRef.current?.focus(); }
      const overflow = document.body.style.overflow; document.body.style.overflow = 'hidden';
      return () => { document.body.style.overflow = overflow; };
    }
    if (dialog.open) dialog.close();
    if (trigger.current?.isConnected) trigger.current.focus(); // back to the exact control that opened the viewer
    trigger.current = null;
  }, [abierto]);

  useEffect(() => {
    if (!documento) return;
    let activo = true, url: string | null = null;
    setVista({ fase: 'cargando' }); setZoom(null); setAncho(0);
    documento.cargar()
      .then(async original => {
        const info = await inspeccionarArchivo(original, documento.nombre);
        if (!activo) return;
        const visible = info.formato !== null && !info.demasiadoGrande && (info.formato !== 'pdf' || visorPdfNativo());
        // The preview URL is typed from the verified bytes, never from the server's label: HTML/SVG are never rendered.
        if (visible) url = URL.createObjectURL(new Blob([original], { type: MIME_VISTA[info.formato!] }));
        const aviso = info.demasiadoGrande ? `El archivo supera ${tamano(LIMITE_VISTA_BYTES)}; descárgalo para revisarlo.`
          : info.formato === null ? 'Este formato no tiene vista previa en Kardex. Puedes descargar el archivo original.'
          : !visible ? 'Este navegador no muestra PDF integrados. Descarga el archivo para abrirlo en tu visor.' : '';
        setVista({ fase: 'listo', original, formato: info.formato, extension: info.extension, url, aviso });
      })
      .catch(error => { if (activo) setVista({ fase: 'error', mensaje: mensajeApi(error, 'No se pudo obtener el archivo. Intenta nuevamente.') }); });
    return () => { activo = false; if (url) URL.revokeObjectURL(url); };
  }, [documento, intento]);

  const listo = vista.fase === 'listo' ? vista : null;
  const tipo = listo ? (listo.formato ? ETIQUETA_FORMATO[listo.formato] : `Archivo ${listo.extension.toUpperCase()}`.trim()) : '';
  // From "Ajustar", zoom steps start at the real fitted scale (e.g. 69 % → 75 % or 50 %), never jump to a fixed level.
  const escala = () => zoom ?? (imgRef.current?.naturalWidth ? imgRef.current.clientWidth / imgRef.current.naturalWidth : 1);
  const mayor = () => ZOOM.find(z => z > escala() + 0.001), menor = () => [...ZOOM].reverse().find(z => z < escala() - 0.001);
  return <dialog ref={ref} className="erp-dialog erp-private-file-preview" aria-labelledby={title} aria-describedby={meta} aria-busy={vista.fase === 'cargando'}
    onCancel={event => { event.preventDefault(); onClose(); }}>
    <header className="erp-dialog-header">
      <h2 id={title}>{documento?.nombre || 'Vista previa de archivo'}</h2>
      <p id={meta} className="erp-preview-meta">{listo ? `${tipo} · ${tamano(listo.original.size)}` : vista.fase === 'cargando' ? 'Obteniendo archivo con tu sesión…' : 'Archivo no disponible'}</p>
    </header>
    <div className="erp-dialog-body erp-preview-body">
      {!abierto ? null : vista.fase === 'cargando' ? <ErpState kind="loading" title="Cargando vista previa…" description="El archivo se obtiene con tu sesión y se verifica antes de mostrarlo." />
        : vista.fase === 'error' ? <ErpState kind="error" title="No se puede mostrar el archivo" description={vista.mensaje} onRetry={() => setIntento(n => n + 1)} />
        : !vista.url ? <ErpState kind="empty" title="Vista previa no disponible" description={vista.aviso} />
        : vista.formato === 'pdf' ? <>
          <iframe className="erp-preview-pdf" title={`Vista previa de ${documento?.nombre}`} src={vista.url} referrerPolicy="no-referrer" />
          <p className="erp-preview-hint">Usa los controles del visor PDF para cambiar el zoom y recorrer las páginas.</p>
        </> : <>
          <div className="erp-preview-zoom" role="toolbar" aria-label="Tamaño de la imagen">
            <button type="button" className="erp-button" aria-label="Reducir imagen" disabled={zoom === ZOOM[0]} onClick={() => setZoom(menor() ?? ZOOM[0])}>−</button>
            <button type="button" className="erp-button" aria-pressed={zoom === null} onClick={() => setZoom(null)}>Ajustar</button>
            <button type="button" className="erp-button" aria-label="Ampliar imagen" disabled={zoom === ZOOM.at(-1)} onClick={() => setZoom(mayor() ?? ZOOM.at(-1)!)}>+</button>
            <span aria-live="polite">{zoom === null ? 'Ajustada a la ventana' : `${Math.round(zoom * 100)} %`}</span>
          </div>
          <div className="erp-preview-image" data-zoom={zoom === null ? 'ajustar' : 'libre'} tabIndex={0} role="region" aria-label="Imagen; desplázate para recorrerla">
            <img ref={imgRef} src={vista.url} alt={`Vista previa de ${documento?.nombre}`} referrerPolicy="no-referrer" style={zoom === null || !ancho ? undefined : { width: ancho * zoom }}
              onLoad={event => setAncho(event.currentTarget.naturalWidth)}
              onError={() => setVista({ fase: 'error', mensaje: 'La imagen está dañada y no se puede mostrar.' })} />
          </div>
        </>}
    </div>
    <footer className="erp-dialog-actions">
      <button ref={closeRef} type="button" className="erp-button" onClick={onClose}>Cerrar</button>
      <button type="button" className="erp-button erp-button-primary" disabled={!listo} onClick={() => { if (listo && documento) guardarArchivo(listo.original, nombreDescarga(documento.nombre, listo.formato)); }}>
        <IconDescargar size={18} aria-hidden="true" /> Descargar
      </button>
    </footer>
  </dialog>;
}
