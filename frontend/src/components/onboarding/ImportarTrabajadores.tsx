import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { confirmarPersonal, plantillaPersonal, validarPersonal } from '../../api/configuracionIntegrada';
import type { ImportacionPersonal } from '../../api/configuracionIntegrada';
import { errorArchivoInicial } from './wizardModel';
import { mensajeApi } from '../../api/client';
import { ErpState } from '../erp/ErpFeedback';
import { ErpDataTable } from '../erp/ErpDataTable';
import { useErpConfirmation } from '../erp/useErpConfirmation';
import { ErroresIniciales } from './RevisionInicial';
import '../../pages/ConfiguracionProductosPage.css';
export function ImportarTrabajadores({ onDone, expanded, onExpandedChange, onBusyChange, hideTrigger = false }: {
  onDone: () => void; expanded?: boolean; onExpandedChange?: (open: boolean) => void;
  onBusyChange?: (busy: boolean) => void; hideTrigger?: boolean;
}) {
  const { hash } = useLocation();
  const [internalOpen, setInternalOpen] = useState(() => hash === '#importar-trabajadores'), [file, setFile] = useState<File | null>(null), [batch, setBatch] = useState<ImportacionPersonal>();
  const open = expanded ?? internalOpen;
  const setOpen = onExpandedChange ?? setInternalOpen;
  useEffect(() => { if (hash === '#importar-trabajadores') setOpen(true); }, [hash, setOpen]);
  useEffect(() => { if (hash === '#importar-trabajadores' && open) document.getElementById('importar-trabajadores')?.scrollIntoView({ block: 'center' }); }, [hash, open]);
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const lock = useRef(false), { request, dialog } = useErpConfirmation();
  useEffect(() => { onBusyChange?.(busy); }, [busy, onBusyChange]);
  async function action(fn: () => Promise<void>) { if (lock.current) return; lock.current = true; setBusy(true); setError(''); try { await fn(); } catch (e) { setError(mensajeApi(e)); } finally { lock.current = false; setBusy(false); } }
  return <section id="importar-trabajadores" className="wizard-card" hidden={hideTrigger && !open}>{dialog}{!hideTrigger && <button className="erp-button" aria-expanded={open} disabled={busy} onClick={() => setOpen(!open)}>Importar Excel de trabajadores</button>}
    {open && <><h3>Importación independiente de trabajadores</h3><p>Usa cargos existentes. Esta operación no registra usuarios, permisos ni inventario.</p>
      {error && <ErpState kind="error" title="Revisa el archivo" description={error} />}
      <button className="erp-button" disabled={busy} onClick={() => void action(plantillaPersonal)}>Descargar plantilla de trabajadores</button>
      <label>Archivo de trabajadores (.xlsx)<input type="file" accept=".xlsx" disabled={busy} onChange={e => { const next = e.target.files?.[0]; if (!next) return; const invalid = errorArchivoInicial(next); setError(invalid ?? ''); setFile(invalid ? null : next); setBatch(undefined); }} /></label>
      <button className="erp-button" disabled={busy || !file} onClick={() => void action(async () => setBatch(await validarPersonal(file!)))}>Validar trabajadores</button>
      {batch?.validacion && <>{batch.validacion.errores.length > 0 && <ErroresIniciales rows={batch.validacion.errores} />}
        <ErpDataTable rows={batch.validacion.trabajadores} rowKey={r => r.fila} caption="Trabajadores propuestos" columns={[{ key: 'fila', label: 'Fila', render: r => r.fila }, { key: 'documento', label: 'Documento', render: r => r.datos.documento ?? 'Sin documento: revisar identidad' }, { key: 'nombre', label: 'Nombre completo', render: r => r.datos.nombre_completo }, { key: 'cargo', label: 'Cargo', render: r => r.cargo }, { key: 'accion', label: 'Resultado propuesto', render: r => r.accion === 'CREAR' ? 'Crear' : 'Vincular existente' }]} />
        <button className="erp-button erp-button-primary" disabled={busy || !!batch.validacion.errores.length} onClick={() => void action(async () => { if (!await request({ title: 'Confirmar trabajadores', confirmLabel: 'Confirmar trabajadores', body: <p>Se registrará el personal revisado usando el maestro HSE. No se crearán cuentas, roles o asignaciones.</p> })) return; setBatch(await confirmarPersonal(batch)); onDone(); })}>Confirmar trabajadores</button></>}
      {batch?.estado === 'CONFIRMADO' && <><p role="status">Trabajadores confirmados en el maestro compartido de HSE.</p><ErpDataTable rows={batch.resultado} rowKey={r => r.fila} caption="Resultado de trabajadores" columns={[{ key: 'id', label: 'ID', render: r => r.id }, { key: 'nombre', label: 'Nombre completo', render: r => r.nombre_completo }, { key: 'cargo', label: 'Cargo', render: r => r.cargo }, { key: 'accion', label: 'Resultado', render: r => r.accion }]} /></>}
    </>}
  </section>;
}
