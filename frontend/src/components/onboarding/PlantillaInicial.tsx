import { useRef, useState } from 'react';
import { IconDescargar, IconSubir } from '../../ui/iconBank';

export function PlantillaInicial({ file, busy, onDownload, onSelect, contexto, automaticos, onAutomaticos, stage }: {
  file: File | null; busy: boolean; onDownload: () => void; onSelect: (file: File) => void;
  contexto?: string; automaticos?: boolean; onAutomaticos?: (value: boolean) => void;
  stage?: 'plantilla' | 'archivo';
}) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  return <>
    <p className="wizard-callout">{contexto ? 'Si solo deseas registrar productos, deja vacías las columnas de cantidad, costo y fecha de apertura.' : 'Si solo deseas registrar productos, puedes dejar vacía la hoja de existencias iniciales.'}</p>
    <div className="wizard-template-grid" data-stage={stage}>
      {stage !== 'archivo' && <article className="wizard-card"><header><IconDescargar size={22} aria-hidden="true" /><h3>Descargar plantilla</h3></header>
        <p>Utiliza las tres hojas oficiales. Escribe los códigos como texto para conservar sus ceros iniciales.</p>
        <dl className="wizard-sheets"><div><dt>{contexto ? 'PRODUCTOS_INICIALES' : 'PRODUCTOS'}</dt><dd>Código, descripción, unidad y marca opcional.{contexto && ' Cantidad, costo y fecha opcionales para crear solo catálogo.'}</dd></div>
          <div><dt>{contexto ? 'INSTRUCCIONES' : 'EXISTENCIAS_INICIALES'}</dt><dd>{contexto ? `Plantilla profesional para ${contexto}. Explicación de campos, ejemplos separados y reglas de apertura.` : 'Producto, almacén, cantidad, costo unitario y fecha de apertura.'}</dd></div>
          <div><dt>CATALOGOS</dt><dd>Almacenes elegibles y unidades autorizadas para completar tu archivo.</dd></div></dl>
        <button type="button" className="erp-button" disabled={busy} onClick={onDownload}><IconDescargar size={18} aria-hidden="true" />Descargar plantilla Excel</button>
      </article>}
      {stage !== 'plantilla' && <article className="wizard-card"><header><IconSubir size={22} aria-hidden="true" /><h3>Subir archivo</h3></header>
        {contexto && <label><input type="checkbox" checked={automaticos} disabled={busy} onChange={e => onAutomaticos?.(e.target.checked)} />Generar códigos para productos sin código. Los revisaré antes de confirmar.</label>}
        <div className="wizard-file-zone" data-dragging={dragging} onDragOver={event => { event.preventDefault(); if (!busy) setDragging(true); }} onDragLeave={() => setDragging(false)}
          onDrop={event => { event.preventDefault(); setDragging(false); const dropped = event.dataTransfer.files[0]; if (!busy && dropped) onSelect(dropped); }}><IconSubir size={28} aria-hidden="true" />
          <p>{file ? 'Archivo seleccionado' : 'Selecciona o arrastra tu plantilla completada'}</p>
          <label className="wizard-file-label" htmlFor="wizard-file">Archivo Excel (.xlsx)</label>
          <input ref={input} id="wizard-file" type="file" accept=".xlsx" disabled={busy} onClick={e => { e.currentTarget.value = ''; }} onChange={e => { const selected = e.target.files?.[0]; if (selected) onSelect(selected); }} />
          {file && <p className="wizard-file-info" role="status"><strong>{file.name}</strong><span>{file.size.toLocaleString('es-PE')} bytes · Listo para validar</span></p>}
          {file && <button type="button" className="erp-button" disabled={busy} onClick={() => input.current?.click()}>Reemplazar archivo</button>}
        </div>
        <p className="wizard-help">Solo .xlsx · máximo 10 MiB · hasta 1.000 filas por hoja. No se admiten fórmulas ni macros.</p>
        <p>Seleccionar un archivo no registra productos ni existencias. Primero debes validarlo y revisar sus filas.</p>
      </article>}
    </div>
  </>;
}
