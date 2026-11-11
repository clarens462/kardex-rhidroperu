import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';

/** UAT-009B: Pareto de concentración. Barras con la participación de cada elemento y línea del acumulado, ambas en % del total sobre un
 *  único eje (0–100 %), con la referencia del 80 %. Los elementos que forman el 80 % van en color pleno; el resto, atenuado. Si hay más
 *  elementos que columnas, la cola se agrupa en «Resto». Detalle por puntero, toque o teclado (Tab y flechas), como en la tendencia. */
export interface ElementoPareto { id: number | string; etiqueta: string; nombre: string; valor: number }

interface Columna { id: number | string; etiqueta: string; nombre: string; valor: number; share: number; acumulado: number; vital: boolean; resto?: number }

const ALTO = 230, ARRIBA = 14, ABAJO = 34, IZQUIERDA = 40, DERECHA = 10, MAX_COLUMNAS = 10;

export function calcularPareto(elementos: ElementoPareto[]) {
  const positivos = elementos.filter(e => e.valor > 0).sort((a, b) => b.valor - a.valor);
  const total = positivos.reduce((s, e) => s + e.valor, 0);
  let acumulado = 0, vitales = 0;
  const filas = positivos.map(e => {
    const previo = acumulado; acumulado += e.valor;
    const vital = total > 0 && previo / total < .8;  // incluye el elemento que cruza el 80 %
    if (vital) vitales++;
    return { ...e, share: total ? e.valor / total * 100 : 0, acumulado: total ? acumulado / total * 100 : 0, vital };
  });
  let columnas: Columna[] = filas;
  if (filas.length > MAX_COLUMNAS) {
    const cola = filas.slice(MAX_COLUMNAS - 1), valor = cola.reduce((s, e) => s + e.valor, 0);
    columnas = [...filas.slice(0, MAX_COLUMNAS - 1), { id: 'resto', etiqueta: 'Resto', nombre: `Resto (${cola.length})`, valor, share: valor / total * 100, acumulado: 100, vital: false, resto: cola.length }];
  }
  return { columnas, total, vitales, cantidad: filas.length };
}

export function ParetoReporte({ elementos, nombreSerie, moneda, clase }: { elementos: ElementoPareto[]; nombreSerie: string; moneda: (v: number) => string; clase: string }) {
  const caja = useRef<HTMLDivElement>(null);
  const [ancho, setAncho] = useState(520);
  const [activo, setActivo] = useState<number | null>(null);
  useEffect(() => {
    const e = caja.current; if (!e) return;
    const ro = new ResizeObserver(([x]) => setAncho(Math.max(260, Math.round(x.contentRect.width))));
    ro.observe(e); return () => ro.disconnect();
  }, []);
  const { columnas } = calcularPareto(elementos);
  if (!columnas.length) return null;
  const anchoUtil = ancho - IZQUIERDA - DERECHA, paso = anchoUtil / columnas.length, barra = Math.min(36, paso * .62);
  const y = (v: number) => ARRIBA + (1 - v / 100) * (ALTO - ARRIBA - ABAJO);
  const cx = (i: number) => IZQUIERDA + paso * (i + .5);
  const angosto = paso < 46, letras = Math.max(6, Math.floor(paso / 7.5));  // caracteres que caben bajo cada columna (~7,5 px por letra)
  const sel = activo == null ? null : columnas[activo];
  function teclado(e: KeyboardEvent, i: number) {
    const destino = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? columnas.length - 1 : null;
    if (destino == null || destino < 0 || destino >= columnas.length) return;
    e.preventDefault(); (caja.current?.querySelectorAll<HTMLElement>('.rp-col')[destino])?.focus();
  }
  return <div className={`rp-pareto-grafico ${clase}`} ref={caja} onPointerLeave={e => { if (e.pointerType === 'mouse') setActivo(null); }}>
    <ul className="rp-leyenda" aria-label="Series del gráfico">
      <li><i className="rp-muestra rp-muestra-pareto" aria-hidden="true" />Participación ({nombreSerie})</li>
      <li><i className="rp-muestra rp-muestra-acumulado" aria-hidden="true" />% acumulado</li>
      <li><i className="rp-muestra rp-muestra-ref" aria-hidden="true" />80 %</li>
    </ul>
    <svg width={ancho} height={ALTO} role="img" aria-label={`Pareto de ${nombreSerie}: participación y porcentaje acumulado. Use Tab y las flechas sobre las columnas para leer cada valor.`}>
      {[0, 25, 50, 75, 100].map(v => <g key={v}>
        <line x1={IZQUIERDA} x2={ancho - DERECHA} y1={y(v)} y2={y(v)} className={v === 0 ? 'rp-eje' : 'rp-rejilla'} />
        <text x={IZQUIERDA - 6} y={y(v) + 4} textAnchor="end" className="rp-eje-texto">{v}%</text>
      </g>)}
      <line x1={IZQUIERDA} x2={ancho - DERECHA} y1={y(80)} y2={y(80)} className="rp-ref80" />
      {columnas.map((c, i) => <g key={c.id}>
        {activo === i && <rect x={cx(i) - paso / 2 + 1} y={ARRIBA - 4} width={paso - 2} height={ALTO - ARRIBA - ABAJO + 4} className="rp-foco-col" />}
        <rect x={cx(i) - barra / 2} y={y(c.share)} width={barra} height={Math.max(1, y(0) - y(c.share))} rx={3} className={c.vital ? 'rp-pbar' : 'rp-pbar rp-pbar-cola'} />
        <text x={cx(i)} y={ALTO - ABAJO + 16} textAnchor="middle" className="rp-mes">{angosto ? (c.resto ? '…' : i + 1) : c.etiqueta.length > letras ? `${c.etiqueta.slice(0, letras - 1)}…` : c.etiqueta}</text>
      </g>)}
      <polyline points={columnas.map((c, i) => `${cx(i)},${y(c.acumulado)}`).join(' ')} className="rp-acum" />
      {columnas.map((c, i) => <circle key={c.id} cx={cx(i)} cy={y(c.acumulado)} r={activo === i ? 5 : 3.5} className="rp-acum-punto" />)}
    </svg>
    <div className="rp-cols" style={{ left: IZQUIERDA, width: anchoUtil, top: ARRIBA + 24, height: ALTO - ARRIBA - ABAJO + 20 }}>
      {columnas.map((c, i) => <button key={c.id} type="button" className="rp-col" aria-label={`${i + 1}. ${c.nombre}: ${moneda(c.valor)}, ${c.share.toFixed(1)}% del total, acumulado ${c.acumulado.toFixed(1)}%`}
        onMouseEnter={() => setActivo(i)} onFocus={() => setActivo(i)} onClick={() => setActivo(i)} onKeyDown={e => teclado(e, i)} />)}
    </div>
    {sel && activo != null && <div className="rp-tooltip" role="status" style={{ left: Math.min(Math.max(cx(activo), 110), ancho - 110), top: 30 }}>
      <strong className="rp-tooltip-nombre">{sel.nombre}</strong>
      <dl>
        <div><dt>Valor</dt><dd>{moneda(sel.valor)}</dd></div>
        <div><dt><i className="rp-muestra rp-muestra-pareto" aria-hidden="true" />Participación</dt><dd>{sel.share.toFixed(1)}%</dd></div>
        <div><dt><i className="rp-muestra rp-muestra-acumulado" aria-hidden="true" />Acumulado</dt><dd>{sel.acumulado.toFixed(1)}%</dd></div>
      </dl>
    </div>}
  </div>;
}
