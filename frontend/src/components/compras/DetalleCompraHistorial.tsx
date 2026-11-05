import { useEffect, useId, useRef, useState } from 'react';
import { IconCerrar } from '../../ui/iconBank';
import type { CompraHistorialDetalle } from '../../types/compra';
import type { DocumentosCompraListado } from '../../types/documentoCompra';
import { obtenerDetalleHistorialCompra } from '../../api/compras';
import { listarDocumentosCompra, obtenerArchivoDocumentoCompra } from '../../api/documentosCompra';
import { mensajeApi } from '../../api/client';
import { ErpState, ErpStatusBadge } from '../erp/ErpFeedback';
import { dineroHistorial } from './historialFormato';
import { AdjuntosOperativos } from '../AdjuntosOperativos';

const cantidad = (value: string | number) => Number(value).toLocaleString('es-PE', { maximumFractionDigits: 6 });
export function DetalleCompraHistorial({ id, trigger, onClose }: { id: number; trigger: HTMLButtonElement; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null), close = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const [retry, setRetry] = useState(0);
  const [response, setResponse] = useState<{ key: number; data: CompraHistorialDetalle | null; error: string } | null>(null);
  const [documents, setDocuments] = useState<{ data: DocumentosCompraListado | null; error: string } | null>(null);
  const [download, setDownload] = useState<number | null>(null), [fileError, setFileError] = useState('');
  useEffect(() => {
    const element = dialog.current, position = { x: window.scrollX, y: window.scrollY };
    element?.showModal(); close.current?.focus({ preventScroll: true });
    return () => { element?.close(); trigger.focus({ preventScroll: true }); window.scrollTo(position.x, position.y); };
  }, [trigger]);
  useEffect(() => {
    const controller = new AbortController(); let active = true;
    obtenerDetalleHistorialCompra(id, controller.signal).then(data => { if (active) setResponse({ key: retry, data, error: '' }); })
      .catch(e => { if (active) setResponse({ key: retry, data: null, error: mensajeApi(e) }); });
    return () => { active = false; controller.abort(); };
  }, [id, retry]);
  useEffect(() => {
    let active = true;
    listarDocumentosCompra(id).then(data => { if (active) setDocuments({ data, error: '' }); })
      .catch(e => { if (active) setDocuments({ data: null, error: mensajeApi(e, 'No se pudo consultar el expediente documental.') }); });
    return () => { active = false; };
  }, [id]);
  async function descargar(documentoId: number, nombre: string) {
    if (download !== null) return;
    setDownload(documentoId); setFileError('');
    try {
      const blob = await obtenerArchivoDocumentoCompra(documentoId, true), url = URL.createObjectURL(blob);
      const link = document.createElement('a'); link.href = url; link.download = nombre.replace(/[\\/:*?"<>|]/g, '_'); link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) { setFileError(mensajeApi(e, 'No se pudo descargar el documento privado.')); }
    finally { setDownload(null); }
  }
  const data = response?.key === retry ? response.data : null;
  return <dialog ref={dialog} className="erp-dialog compras-history-dialog" aria-labelledby={titleId} onCancel={e => { e.preventDefault(); onClose(); }}>
    <header className="erp-dialog-header"><h2 id={titleId}>Detalle de compra #{id}</h2><button ref={close} type="button" className="erp-button" aria-label="Cerrar detalle de compra" onClick={onClose}><IconCerrar size={18} aria-hidden="true" /></button></header>
    <div className="erp-dialog-body">
      {response?.key !== retry ? <ErpState kind="loading" title="Cargando compra…" /> : response.error ? <ErpState kind="error" title="Detalle no disponible" description={response.error} onRetry={() => setRetry(value => value + 1)} /> : data && <>
        <dl className="history-detail-data"><div><dt>Compra / fecha</dt><dd>#{data.id} · {data.fecha}</dd></div><div><dt>Proveedor</dt><dd>{data.proveedor ?? 'Sin proveedor registrado'}</dd></div>
          <div><dt>Documento</dt><dd>{data.tipo_documento} {data.numero_documento ?? 'Sin documento registrado'}</dd></div><div><dt>Estado</dt><dd><ErpStatusBadge tone={data.estado === 'ANULADO' ? 'danger' : data.estado === 'CONFIRMADO' ? 'success' : 'neutral'}>{data.estado}</ErpStatusBadge></dd></div>
          <div><dt>Almacén</dt><dd>{data.almacen_codigo} · {data.almacen}</dd></div><div><dt>Observación</dt><dd>{data.observacion || 'Sin observaciones'}</dd></div></dl>
        <div className="erp-table-scroll" role="region" aria-label="Productos de la compra" tabIndex={0}><table className="history-table"><caption>Productos registrados</caption><thead><tr><th scope="col">Producto</th><th scope="col">Unidad</th><th scope="col">Cantidad</th><th scope="col">Costo unitario PEN</th><th scope="col">Subtotal PEN</th></tr></thead><tbody>
          {data.detalles.map(linea => <tr key={linea.id}><td><strong>{linea.codigo}</strong><span>{linea.descripcion}</span></td><td>{linea.unidad}</td><td className="history-number">{cantidad(linea.cantidad)}</td><td className="history-number">{linea.costo_unitario === null ? 'No registrado' : cantidad(linea.costo_unitario)}</td><td className="history-number">{dineroHistorial(linea.subtotal)}</td></tr>)}
        </tbody></table></div><p className="history-detail-total">Total registrado <strong>{dineroHistorial(data.costo_total)}</strong></p>
        <section aria-label="Documentos asociados"><h3>Documentos asociados</h3>
          <AdjuntosOperativos entidad="compras" id={id} nombre={`Compra #${id}`} />
          {!documents ? <ErpState kind="loading" title="Cargando documentos…" /> : documents.error ? <ErpState kind="error" title="Expediente no disponible" description={documents.error} /> : !documents.data?.documentos.length ? <ErpState kind="empty" title="Sin documentos asociados" /> : <ul className="history-documents">{documents.data.documentos.map(doc => <li key={doc.id}><div><strong>{doc.tipo_documento} · v{doc.version}</strong><span>{doc.nombre_original} · {doc.activo ? 'Actual' : 'Histórica'}</span></div><button type="button" className="erp-button" disabled={download !== null} onClick={() => void descargar(doc.id, doc.nombre_original)}>{download === doc.id ? 'Descargando…' : 'Descargar'}</button></li>)}</ul>}
          {fileError && <p role="alert">{fileError}</p>}
        </section>
      </>}
    </div><footer className="erp-dialog-actions"><button type="button" className="erp-button" onClick={onClose}>Cerrar detalle</button></footer>
  </dialog>;
}
