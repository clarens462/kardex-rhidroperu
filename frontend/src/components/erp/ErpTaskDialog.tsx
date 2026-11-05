import { useEffect, useId, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { IconCerrar } from '../../ui/iconBank';
import './ErpTaskDialog.css';

/** Native ERP dialog for a multi-step task; confirmations stay inside this dialog. */
export function ErpTaskDialog({ title, description, busy, dirty, onClose, children, wide = false, discardDescription }: {
  title: string; description: string; busy: boolean; dirty: boolean; onClose: () => void; children: ReactNode; wide?: boolean; discardDescription?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null), cancelRef = useRef<HTMLButtonElement>(null);
  const warningTrigger = useRef<HTMLElement | null>(null);
  const titleId = useId(), descriptionId = useId();
  const [leaving, setLeaving] = useState(false);
  useEffect(() => {
    const dialog = ref.current, trigger = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    dialog?.showModal(); document.body.style.overflow = 'hidden';
    return () => { dialog?.close(); document.body.style.overflow = overflow; if (trigger?.isConnected) trigger.focus(); };
  }, []);
  useEffect(() => {
    if (leaving) cancelRef.current?.focus();
    else if (warningTrigger.current?.isConnected) { warningTrigger.current.focus(); warningTrigger.current = null; }
  }, [leaving]);
  useEffect(() => {
    if (!busy && !dirty) return;
    const beforeUnload = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    window.addEventListener('beforeunload', beforeUnload);
    return () => window.removeEventListener('beforeunload', beforeUnload);
  }, [busy, dirty]);
  function close() { if (!busy) { if (dirty) { warningTrigger.current = document.activeElement as HTMLElement; setLeaving(true); } else onClose(); } }
  return <dialog ref={ref} className={`erp-dialog erp-task-dialog${wide ? ' erp-task-dialog-wide' : ''}`} aria-labelledby={titleId} aria-describedby={descriptionId}
    onKeyDown={event => {
      if (event.key !== 'Tab' || event.ctrlKey || event.altKey || event.metaKey) return;
      const items = Array.from(ref.current?.querySelectorAll<HTMLElement>('button,input,select,textarea,a[href],summary,[tabindex]') ?? [])
        .filter(element => element.tabIndex >= 0 && !element.matches(':disabled') && element.getClientRects().length > 0);
      const first = items[0], last = items.at(-1), active = document.activeElement as HTMLElement;
      if (!first) { event.preventDefault(); ref.current?.focus(); return; }
      if (!items.includes(active) || event.shiftKey && active === first || !event.shiftKey && active === last) {
        event.preventDefault(); (event.shiftKey ? last : first)?.focus();
      }
    }}
    onCancel={event => { event.preventDefault(); if (leaving) setLeaving(false); else close(); }}>
    <header className="erp-dialog-header"><div><h2 id={titleId}>{title}</h2><p id={descriptionId}>{description}</p></div>
      <button type="button" className="erp-button" autoFocus aria-label="Cerrar ventana" disabled={busy} onClick={close}><IconCerrar size={20} aria-hidden="true" /></button>
    </header>
    <div className="erp-dialog-body erp-task-body">
      <div hidden={leaving}>{children}</div>
      {leaving && <section className="task-leaving" aria-labelledby="task-leaving-title"><h3 id="task-leaving-title">¿Cerrar esta operación?</h3>
        <p>{discardDescription ?? 'Los datos del formulario sin validar se descartarán. Si ya existe un lote validado, conservarás su enlace para recuperarlo; cerrar no confirma productos ni existencias.'}</p>
        <div className="wizard-result-actions"><button ref={cancelRef} className="erp-button erp-button-primary" onClick={() => setLeaving(false)}>Seguir editando</button><button className="erp-button" onClick={onClose}>Cerrar sin continuar</button></div>
      </section>}
    </div>
  </dialog>;
}
