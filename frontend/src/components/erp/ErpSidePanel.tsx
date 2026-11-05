import { useEffect, useId, useRef } from 'react';
import type { ReactNode } from 'react';

/** Detalle de consulta: conserva la lista y devuelve el foco al cerrar. */
export function ErpSidePanel({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const titleId = useId(), ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const trigger = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    return () => { if (trigger?.isConnected) trigger.focus(); };
  }, []);
  return <aside className="erp-side-panel" ref={ref} tabIndex={-1} aria-labelledby={titleId}
    onKeyDown={event => { if (event.key === 'Escape') { event.stopPropagation(); onClose(); } }}>
    <header><h2 id={titleId}>{title}</h2><button type="button" className="erp-button" onClick={onClose}>Cerrar detalle</button></header>
    {children}
  </aside>;
}
