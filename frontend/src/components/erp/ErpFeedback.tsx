import { useEffect, useId, useRef } from 'react';
import type { ReactNode } from 'react';
import { IconActualizar, IconAdvertencia, IconCerrar, IconStockBuscar } from '../../ui/iconBank';

export function ErpPageHeader({ title, description, module, actions, level = 1 }: {
  title: string; description?: string; module?: string; actions?: ReactNode; level?: 1 | 2;
}) {
  const Heading = level === 1 ? 'h1' : 'h2';
  return <header className="erp-page-header">
    <div>{module && <span className="eyebrow">{module}</span>}<Heading>{title}</Heading>
      {description && <p>{description}</p>}</div>{actions && <div>{actions}</div>}
  </header>;
}

export function ErpState({ kind, title, description, onRetry }: {
  kind: 'loading' | 'empty' | 'error'; title: string; description?: string; onRetry?: () => void;
}) {
  const Icon = kind === 'error' ? IconAdvertencia : kind === 'loading' ? IconActualizar : IconStockBuscar;
  return <div className={`erp-state erp-state-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
    <Icon size={22} aria-hidden="true" />
    <div><strong>{title}</strong>{description && <p>{description}</p>}
      {onRetry && <div className="erp-state-actions"><button type="button" className="erp-button" onClick={onRetry}>Reintentar</button></div>}
    </div>
  </div>;
}

export function ErpStatusBadge({ children, tone = 'neutral' }: {
  children: ReactNode; tone?: 'neutral' | 'success' | 'warning' | 'danger';
}) {
  return <span className={`erp-badge erp-badge-${tone}`}>{children}</span>;
}

export function ErpConfirmationDialog({ open, title, children, busy = false, confirmDisabled = false, destructive = true, confirmLabel = 'Confirmar', cancelLabel = 'Cancelar', closeLabel = 'Cerrar confirmación', busyLabel = 'Procesando…', className = '', describeBody = true, trapFocus = false, onConfirm, onCancel }: {
  open: boolean; title: string; children: ReactNode; busy?: boolean; destructive?: boolean; confirmLabel?: string; cancelLabel?: string;
  onConfirm: () => void; onCancel: () => void;
  confirmDisabled?: boolean;
  closeLabel?: string; busyLabel?: string; className?: string; describeBody?: boolean; trapFocus?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const descriptionId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) { dialog.showModal(); cancelRef.current?.focus(); }
    if (!open && dialog.open) dialog.close();
  }, [open]);
  return <dialog ref={ref} className={`erp-dialog ${className}`} aria-modal="true" aria-labelledby={titleId} aria-describedby={describeBody ? descriptionId : undefined}
    onKeyDown={event => {
      if (trapFocus && event.key === 'Escape') {
        event.preventDefault(); event.stopPropagation();
        if (!busy) onCancel();
        return;
      }
      if (!trapFocus || event.key !== 'Tab') return;
      const controls = Array.from(ref.current?.querySelectorAll<HTMLElement>('button, input, select, textarea, a[href], [tabindex]') ?? [])
        .filter(e => e.tabIndex >= 0 && !e.matches(':disabled') && e.getClientRects().length > 0);
      const first = controls[0], last = controls.at(-1);
      if (!first) { event.preventDefault(); return; }
      if (!controls.includes(document.activeElement as HTMLElement) || (event.shiftKey ? document.activeElement === first : document.activeElement === last)) {
        event.preventDefault(); (event.shiftKey ? last : first)?.focus();
      }
    }}
    onCancel={event => { event.preventDefault(); if (!busy) onCancel(); }}>
    <header className="erp-dialog-header"><h2 id={titleId}>{title}</h2>
      <button type="button" className="erp-button" aria-label={closeLabel} disabled={busy} onClick={onCancel}><IconCerrar size={18} aria-hidden="true" /></button>
    </header>
    <div className="erp-dialog-body" id={descriptionId}>{children}</div>
    <footer className="erp-dialog-actions">
      <button ref={cancelRef} type="button" className="erp-button" disabled={busy} onClick={onCancel}>{cancelLabel}</button>
      <button type="button" className={`erp-button ${destructive ? 'erp-button-danger' : 'erp-button-primary'}`} disabled={busy || confirmDisabled} onClick={onConfirm}>{busy ? busyLabel : confirmLabel}</button>
    </footer>
  </dialog>;
}
