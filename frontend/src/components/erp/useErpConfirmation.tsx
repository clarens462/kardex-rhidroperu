import { useCallback, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { ErpConfirmationDialog } from './ErpFeedback';

interface Confirmation { title: string; body: ReactNode; destructive?: boolean; confirmLabel?: string; cancelLabel?: string }

/** Adapt the existing native ERP dialog for async transaction handlers. */
export function useErpConfirmation(inline = false) {
  const [options, setOptions] = useState<Confirmation | null>(null);
  const pending = useRef<((confirmed: boolean) => void) | null>(null);
  const section = useRef<HTMLElement>(null);
  useEffect(() => { if (inline && options) section.current?.focus(); }, [inline, options]);
  useEffect(() => () => { pending.current?.(false); pending.current = null; }, []);
  const request = useCallback((next: Confirmation): Promise<boolean> => {
    if (pending.current) return Promise.resolve(false);
    return new Promise(resolve => { pending.current = resolve; setOptions(next); });
  }, []);
  const finish = (confirmed: boolean) => {
    const resolve = pending.current;
    pending.current = null; setOptions(null); resolve?.(confirmed);
  };
  const dialog = inline ? options && <section className="task-confirmation" ref={section} tabIndex={-1} aria-label={options.title} onKeyDown={event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); finish(false); } }}>
    <h3>{options.title}</h3><div>{options.body}</div><div className="wizard-result-actions">
      <button type="button" className="erp-button" onClick={() => finish(false)}>Volver a revisión</button>
      <button type="button" className="erp-button erp-button-primary" onClick={() => finish(true)}>{options.confirmLabel ?? 'Confirmar'}</button>
    </div></section> : <ErpConfirmationDialog open={!!options} title={options?.title ?? 'Confirmar operación'}
    destructive={options?.destructive ?? false} confirmLabel={options?.confirmLabel ?? 'Confirmar'} cancelLabel={options?.cancelLabel}
    onConfirm={() => finish(true)} onCancel={() => finish(false)}>{options?.body}</ErpConfirmationDialog>;
  return { request, dialog, confirming: !!options };
}
