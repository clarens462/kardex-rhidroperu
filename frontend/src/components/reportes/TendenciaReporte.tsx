import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';

/** UAT-009: evolución mensual del reporte. Barras de compras y línea de consumo neto sobre el mismo eje en soles, con detalle por mes al pasar
 *  el puntero, tocar o recorrer los meses con el teclado (Tab y flechas). Solo dibuja los valores confirmados por el servidor; los meses
 *  incompletos se marcan como parciales y no se extrapolan. */
export interface PuntoTendencia { periodo: string; etiqueta: string; corta: string; compras: number; consumo: number; entregas: number; devoluciones: number; parcial: boolean }

const ALTO = 260, ARRIBA = 16, ABAJO = 40, IZQUIERDA = 64, DERECHA = 12;

function escala(maximo: number) {
  // Tope "redondo" para el eje: 1, 2, 2.5 o 5 por potencia de diez.
  const base = 10 ** Math.floor(Math.log10(Math.max(maximo, 1)));
  const tope = [1, 2, 2.5, 5, 10].map(f => f * base).find(v => v >= maximo) ?? maximo;
  return { tope, marcas: [0, .25, .5, .75, 1].map(f => f * tope) };
}

export function TendenciaReporte({ puntos, moneda, compacta }: { puntos: PuntoTendencia[]; moneda: (v: number) => string; compacta: (v: number) => string }) {
  const caja = useRef<HTMLDivElement>(null);
  const [ancho, setAncho] = useState(720);
  const [activo, setActivo] = useState<number | null>(null);
  useEffect(() => {
    const e = caja.current; if (!e) return;
    const ro = new ResizeObserver(([x]) => setAncho(Math.max(280, Math.round(x.contentRect.width))));
    ro.observe(e); return () => ro.disconnect();
  }, []);
  if (!puntos.length) return null;
  const { tope, marcas } = escala(Math.max(1, ...puntos.map(p => Math.max(p.compras, p.consumo))));
  const anchoUtil = ancho - IZQUIERDA - DERECHA, paso = anchoUtil / puntos.length, barra = Math.min(44, paso * .46);
  const y = (v: number) => ARRIBA + (1 - v / tope) * (ALTO - ARRIBA - ABAJO);
  const cx = (i: number) => IZQUIERDA + paso * (i + .5);
  const angosto = paso < 50;  // en móvil el mes va sin año para que las etiquetas no se monten
  const linea = puntos.map((p, i) => `${cx(i)},${y(p.consumo)}`).join(' ');
  const sel = activo == null ? null : puntos[activo];
  function teclado(e: KeyboardEvent, i: number) {
    const destino = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? puntos.length - 1 : null;
    if (destino == null || destino < 0 || destino >= puntos.length) return;
    e.preventDefault(); (caja.current?.querySelectorAll<HTMLElement>('.rp-col')[destino])?.focus();
  }
  // Solo el ratón cierra el detalle al salir; con el dedo se cambia tocando otro mes (el toque emulado también dispara una salida).
  return <div className="rp-tendencia-grafico" ref={caja} onPointerLeave={e => { if (e.pointerType === 'mouse') setActivo(null); }}>
    <ul className="rp-leyenda" aria-label="Series del gráfico">
      <li><i className="rp-muestra rp-muestra-compras" aria-hidden="true" />Compras</li>
      <li><i className="rp-muestra rp-muestra-consumo" aria-hidden="true" />Consumo neto</li>
      {puntos.some(p => p.parcial) && <li><i className="rp-muestra rp-muestra-parcial" aria-hidden="true" />Mes parcial</li>}
    </ul>
    <svg width={ancho} height={ALTO} role="img" aria-label="Compras y consumo neto por mes. Use Tab y las flechas sobre los meses para leer cada valor.">
      {marcas.map(v => <g key={v}>
        <line x1={IZQUIERDA} x2={ancho - DERECHA} y1={y(v)} y2={y(v)} className={v === 0 ? 'rp-eje' : 'rp-rejilla'} />
        <text x={IZQUIERDA - 8} y={y(v) + 4} textAnchor="end" className="rp-eje-texto">{compacta(v)}</text>
      </g>)}
      {puntos.map((p, i) => <g key={p.periodo}>
        {activo === i && <rect x={cx(i) - paso / 2 + 2} y={ARRIBA - 6} width={paso - 4} height={ALTO - ARRIBA - ABAJO + 6} className="rp-foco-col" />}
        <rect x={cx(i) - barra / 2} y={y(p.compras)} width={barra} height={Math.max(0, y(0) - y(p.compras))} rx={3} className={p.parcial ? 'rp-bar rp-bar-parcial' : 'rp-bar'} />
        <text x={cx(i)} y={ALTO - ABAJO + 18} textAnchor="middle" className="rp-mes">{angosto ? p.corta : p.etiqueta}</text>
        {p.parcial && <text x={cx(i)} y={ALTO - ABAJO + 32} textAnchor="middle" className="rp-mes-parcial">{angosto ? 'parc.' : 'parcial'}</text>}
      </g>)}
      {puntos.length > 1 && <polyline points={linea} className="rp-linea" />}
      {puntos.map((p, i) => <circle key={p.periodo} cx={cx(i)} cy={y(p.consumo)} r={activo === i ? 6 : 4} className="rp-punto" />)}
    </svg>
    {/* Columnas transparentes encima del gráfico: dan puntero, toque y foco de teclado a cada mes. */}
    <div className="rp-cols" style={{ left: IZQUIERDA, width: anchoUtil, top: ARRIBA + 28, height: ALTO - ARRIBA - ABAJO + 24 }}>
      {puntos.map((p, i) => <button key={p.periodo} type="button" className="rp-col" aria-label={`${p.etiqueta}${p.parcial ? ' (mes parcial)' : ''}: compras ${moneda(p.compras)}, consumo neto ${moneda(p.consumo)}`}
        onMouseEnter={() => setActivo(i)} onFocus={() => setActivo(i)} onClick={() => setActivo(i)} onKeyDown={e => teclado(e, i)} />)}
    </div>
    {sel && activo != null && <div className="rp-tooltip" role="status"
      style={{ left: Math.min(Math.max(cx(activo), 104), ancho - 104), top: 34 }}>
      <strong>{sel.etiqueta}{sel.parcial ? ' · mes parcial' : ''}</strong>
      <dl>
        <div><dt><i className="rp-muestra rp-muestra-compras" aria-hidden="true" />Compras</dt><dd>{moneda(sel.compras)}</dd></div>
        <div><dt><i className="rp-muestra rp-muestra-consumo" aria-hidden="true" />Consumo neto</dt><dd>{moneda(sel.consumo)}</dd></div>
        <div className="rp-tooltip-sub"><dt>Entregas</dt><dd>{moneda(sel.entregas)}</dd></div>
        <div className="rp-tooltip-sub"><dt>Devoluciones</dt><dd>{moneda(sel.devoluciones)}</dd></div>
      </dl>
    </div>}
  </div>;
}
