import { useId, useState } from 'react';
import type { ReactNode } from 'react';
import { IconBuscar } from '../../ui/iconBank';
import './CompraCombobox.css';

interface Option { id: number; label: string; detail?: string; disabled?: boolean }
/** Local purchase catalogue control; selection stays on the transaction form. */
export function CompraCombobox({ label, value, onChange, options, onSelect, loading = false, error, placeholder, requireQuery = false, required = false, children, pagination }: {
  label: string; value: string; onChange: (value: string) => void; options: Option[];
  onSelect: (id: number) => void; loading?: boolean; error?: string; placeholder?: string;
  requireQuery?: boolean; required?: boolean; children?: ReactNode; pagination?: ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const expanded = open && (!requireQuery || !!value.trim());
  const activeOption = options[active];
  function choose(index: number) {
    const option = options[index];
    if (!option || option.disabled || loading) return;
    onSelect(option.id); setOpen(false); setActive(-1);
  }
  function move(direction: number) {
    setOpen(true);
    for (let n = 1; n <= options.length; n++) {
      const index = ((active < 0 ? (direction > 0 ? -1 : 0) : active) + direction * n + options.length) % options.length;
      if (!options[index].disabled) {
        setActive(index);
        requestAnimationFrame(() => document.getElementById(`${id}-${index}`)?.scrollIntoView({ block: 'nearest' }));
        return;
      }
    }
  }
  return <div className="compra-combobox" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) { setOpen(false); setActive(-1); } }}>
    <label htmlFor={id}>{label}{required && <span className="compra-combobox-required" aria-hidden="true">*</span>}</label>
    <div className="compra-combobox-control"><IconBuscar size={18} aria-hidden="true" />
      <input id={id} role="combobox" aria-autocomplete="list" aria-required={required || undefined} aria-expanded={expanded} aria-controls={expanded ? `${id}-list` : undefined}
        aria-activedescendant={expanded && activeOption && !loading ? `${id}-${active}` : undefined}
        aria-invalid={!!error} aria-describedby={error ? `${id}-error` : undefined}
        autoComplete="off" value={value} placeholder={placeholder}
        onFocus={() => setOpen(true)} onChange={e => { onChange(e.target.value); setActive(-1); setOpen(true); }}
        onKeyDown={e => {
          if (e.key === 'Escape') { e.preventDefault(); setOpen(false); setActive(-1); }
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (!loading) move(e.key === 'ArrowDown' ? 1 : -1); }
          if (e.key === 'Enter' && expanded) { e.preventDefault(); choose(active); }
        }} />{children}
    </div>
    {expanded && <div className="compra-combobox-popup">
      {loading && <p role="status">Buscando…</p>}
      {!loading && !options.length && <p role="status">Sin resultados. Prueba otra búsqueda.</p>}
      <ul id={`${id}-list`} role="listbox" aria-label={label} aria-busy={loading}>
        {!loading && options.map((option, index) => <li id={`${id}-${index}`} key={option.id} role="option"
          aria-selected={index === active} aria-disabled={option.disabled || undefined}
          className={index === active ? 'active' : ''} onMouseDown={e => e.preventDefault()} onClick={() => choose(index)}>
          <strong>{option.label}</strong>{option.detail && <span>{option.detail}</span>}{option.disabled && <small>Ya agregado</small>}
        </li>)}
      </ul>
      {pagination}
    </div>}
    {error && <small id={`${id}-error`} className="erp-field-error">{error}</small>}
  </div>;
}
