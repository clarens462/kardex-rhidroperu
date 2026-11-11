import {
  ArrowDownRight,
  ArrowUpRight,
  CalendarDays,
  FilterX,
  Info,
  Minus,
  RefreshCw,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import { obtenerCatalogosReporte, obtenerReporteInventario } from "../api/reportes";
import type { ReporteCatalogos, ReporteFiltros, ReporteInventario } from "../types/reporte";

import "./ReportesPage.css";
import { descargarCsv } from '../utils/exportarCsv';
import { mensajeApi } from '../api/client';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';
import { TendenciaReporte } from '../components/reportes/TendenciaReporte';
import type { PuntoTendencia } from '../components/reportes/TendenciaReporte';
import { ParetoReporte, calcularPareto } from '../components/reportes/ParetoReporte';
import type { ElementoPareto } from '../components/reportes/ParetoReporte';

/* UAT-009: tablero ejecutivo de inventario y consumo. Todos los valores salen de la respuesta confirmada del servidor
   (/api/reportes/inventario); la página solo calcula proporciones entre esos valores y nunca extrapola meses parciales.
   UAT-009B: rankings mayor/menor, Pareto, devoluciones y movimientos por tipo con el campo aditivo `analitica`; sin él, la página usa los
   rankings de siempre y lo indica (Pareto parcial con «Resto», sin ranking inverso ni devoluciones por elemento). */

const iso = (d: Date) => [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
const fechaLocal = () => iso(new Date());
const inicioMesLocal = () => { const h = new Date(); return iso(new Date(h.getFullYear(), h.getMonth(), 1)); };

function numero(valor: number | string | null | undefined): number {
  const resultado = Number(valor);
  return Number.isFinite(resultado) ? resultado : 0;
}

const fmtMoneda = new Intl.NumberFormat("es-PE", { style: "currency", currency: "PEN", minimumFractionDigits: 2 });
const fmtCompacta = new Intl.NumberFormat("es-PE", { style: "currency", currency: "PEN", notation: "compact", maximumFractionDigits: 1 });
const fmtNumero = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 2 });
const moneda = (v: number | string) => fmtMoneda.format(numero(v));
const monedaCompacta = (v: number) => fmtCompacta.format(v);
const formatoNumero = (v: number | string) => fmtNumero.format(numero(v));
const pct = (v: number) => `${v.toFixed(1)}%`;
const fechaCorta = (s: string) => s.split("-").reverse().join("/");

function esMesParcial(periodo: string, fechaDesde: string, fechaHasta: string): boolean {
  const [yearText, monthText] = periodo.split("-");
  const ultimoDia = new Date(Number(yearText), Number(monthText), 0).getDate();
  return fechaDesde > `${yearText}-${monthText}-01` || fechaHasta < `${yearText}-${monthText}-${String(ultimoDia).padStart(2, "0")}`;
}

function etiquetaMes(periodo: string, corta = false): string {
  const [year, month] = periodo.split("-");
  const fecha = new Date(Number(year), Number(month) - 1, 1);
  return new Intl.DateTimeFormat("es-PE", corta ? { month: "short" } : { month: "short", year: "2-digit" }).format(fecha).replace(".", "");
}

/** Variación porcentual frente al periodo anterior; sin base cuando el anterior es cero. */
const variacion = (actual: number, anterior: number | null) => anterior == null || anterior === 0 ? null : (actual - anterior) / Math.abs(anterior) * 100;

const filtrosIniciales: ReporteFiltros = { fecha_desde: inicioMesLocal(), fecha_hasta: fechaLocal() };

const PRESETS: { id: string; texto: string; desde: () => string }[] = [
  { id: 'mes', texto: 'Este mes', desde: inicioMesLocal },
  { id: '3m', texto: 'Últimos 3 meses', desde: () => { const h = new Date(); return iso(new Date(h.getFullYear(), h.getMonth() - 2, 1)); } },
  { id: '6m', texto: 'Últimos 6 meses', desde: () => { const h = new Date(); return iso(new Date(h.getFullYear(), h.getMonth() - 5, 1)); } },
  { id: 'anio', texto: 'Este año', desde: () => `${new Date().getFullYear()}-01-01` },
];

/** UAT-009B: tipos de movimiento del servidor agrupados como se leen en el tablero (EPP histórico cuenta como entrega). */
const TIPOS_MOVIMIENTO: { id: string; texto: string; sentido: 'entrada' | 'salida'; tipos: string[]; siempre: boolean }[] = [
  { id: 'compras', texto: 'Compras', sentido: 'entrada', tipos: ['COMPRA'], siempre: true },
  { id: 'entregas', texto: 'Entregas', sentido: 'salida', tipos: ['ENTREGA', 'HISTORICO_EPP'], siempre: true },
  { id: 'devoluciones', texto: 'Devoluciones', sentido: 'entrada', tipos: ['DEVOLUCION'], siempre: true },
  { id: 'ajustes-pos', texto: 'Ajustes positivos', sentido: 'entrada', tipos: ['AJUSTE_POSITIVO'], siempre: true },
  { id: 'ajustes-neg', texto: 'Ajustes negativos', sentido: 'salida', tipos: ['AJUSTE_NEGATIVO'], siempre: true },
  { id: 'apertura', texto: 'Apertura (stock inicial)', sentido: 'entrada', tipos: ['APERTURA'], siempre: false },
];

function Delta({ valor, unidad = '%', texto = 'vs. periodo anterior' }: { valor: number | null; unidad?: '%' | 'pp'; texto?: string }) {
  if (valor == null) return <span className="rp-delta rp-delta-sin">Sin base de comparación</span>;
  const Icono = Math.abs(valor) < 0.05 ? Minus : valor > 0 ? ArrowUpRight : ArrowDownRight;
  return <span className="rp-delta"><Icono size={14} aria-hidden="true" />{`${valor > 0 ? '+' : ''}${valor.toFixed(1)}${unidad === 'pp' ? ' pp' : '%'}`} <small>{texto}</small></span>;
}

function Sparkline({ valores, etiqueta }: { valores: number[]; etiqueta: string }) {
  if (valores.length < 2) return null;
  const max = Math.max(1, ...valores), w = 72, h = 28;
  const pts = valores.map((v, i) => `${(i / (valores.length - 1)) * w},${h - 3 - (v / max) * (h - 6)}`).join(' ');
  return <svg className="rp-spark" width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={etiqueta}><polyline points={pts} /></svg>;
}

function Kpi({ titulo, valor, tono, children, spark, principal }: { titulo: string; valor: string; tono?: 'pos' | 'neg'; children?: ReactNode; spark?: ReactNode; principal?: 'compras' | 'consumo' }) {
  return <article className={principal ? `rp-kpi rp-kpi-principal rp-kpi-${principal}` : 'rp-kpi'}>
    <header><h3>{titulo}</h3>{spark}</header>
    <strong className={tono ? `rp-kpi-valor rp-tono-${tono}` : 'rp-kpi-valor'}>{valor}</strong>
    <div className="rp-kpi-pie">{children}</div>
  </article>;
}

function Panel({ titulo, subtitulo, className, children, acciones }: { titulo: string; subtitulo?: string; className?: string; children: ReactNode; acciones?: ReactNode }) {
  return <section className={`rp-panel ${className ?? ''}`} aria-label={titulo}>
    <header className="rp-panel-cab"><div><h2>{titulo}</h2>{subtitulo && <p>{subtitulo}</p>}</div>{acciones}</header>
    {children}
  </section>;
}

/** Selector de vista dentro de un panel (no filtra datos: elige qué lectura del mismo periodo se muestra). */
function Vista<T extends string>({ etiqueta, opciones, valor, cambiar }: { etiqueta: string; opciones: { id: T; texto: string; deshabilitado?: boolean }[]; valor: T; cambiar: (v: T) => void }) {
  return <div className="rp-vista" role="group" aria-label={etiqueta}>
    {opciones.map(o => <button key={o.id} type="button" aria-pressed={valor === o.id} disabled={o.deshabilitado}
      title={o.deshabilitado ? 'El servidor no envía la lista completa del periodo.' : undefined} onClick={() => cambiar(o.id)}>{o.texto}</button>)}
  </div>;
}

interface FilaRanking { id: number; nombre: string; detalle?: string; valor: number }

/** Ranking comparativo: valor, participación en el total y barra relativa al primero de la lista. */
function ListaRanking({ filas, total, vacio, limite, clase }: { filas: FilaRanking[]; total: number; vacio: string; limite: number; clase: string }) {
  const visibles = filas.slice(0, limite);
  const max = Math.max(1, ...filas.map(f => Math.abs(f.valor)));
  if (!visibles.length) return <p className="rp-vacio">{vacio}</p>;
  return <ol className={`rp-lista ${clase}`}>
    {visibles.map((f, i) => <li className="rp-fila" key={f.id}>
      <span className="rp-pos" aria-hidden="true">{i + 1}</span>
      <div className="rp-fila-texto"><strong title={f.nombre}>{f.nombre}</strong>{f.detalle && <small title={f.detalle}>{f.detalle}</small>}</div>
      <div className="rp-fila-valor"><b>{moneda(f.valor)}</b>{total > 0 && <span className="rp-share" title="Participación en el total del periodo">{pct(f.valor / total * 100)}</span>}</div>
      <div className="rp-barra" aria-hidden="true"><i style={{ width: `${Math.max(1.5, Math.max(0, f.valor) / max * 100)}%` }} /></div>
    </li>)}
  </ol>;
}

/** Pie del ranking: total del periodo y concentración de los 3 primeros (siempre del orden mayor). */
function PieRanking({ filas, total, totalTexto }: { filas: FilaRanking[]; total: number; totalTexto: string }) {
  const top3 = filas.slice(0, 3).reduce((s, f) => s + Math.max(0, f.valor), 0);
  return <footer className="rp-panel-pie"><span>{totalTexto}</span><b>{moneda(total)}</b>
    {total > 0 && filas.length > 1 && <small>{filas.length >= 3 ? 'Los 3 primeros concentran' : `Los ${filas.length} concentran`} <b>{pct(top3 / total * 100)}</b> del total</small>}</footer>;
}

type Orden = 'mayor' | 'menor';

function RankingConsumo({ titulo, subtitulo, mayor, menor, total, vacio, clase, notaMenor, ampliable }: {
  titulo: string; subtitulo: string; mayor: FilaRanking[]; menor: FilaRanking[] | null; total: number; vacio: string; clase: string; notaMenor: string; ampliable?: boolean;
}) {
  const [orden, setOrden] = useState<Orden>('mayor');
  const [ampliado, setAmpliado] = useState(false);
  const filas = orden === 'menor' && menor ? menor : mayor;
  return <Panel titulo={titulo} subtitulo={orden === 'menor' && menor ? notaMenor : subtitulo} className="rp-ranking"
    acciones={<Vista etiqueta={`Orden de ${titulo.toLowerCase()}`} valor={orden} cambiar={setOrden} opciones={[
      { id: 'mayor', texto: 'Mayor' }, { id: 'menor', texto: 'Menor', deshabilitado: !menor },
    ]} />}>
    <ListaRanking filas={filas} total={total} vacio={orden === 'menor' ? 'Sin entregas en el periodo.' : vacio} limite={ampliado ? 10 : 5} clase={clase} />
    {ampliable && filas.length > 5 && <button type="button" className="rp-mas" aria-expanded={ampliado} onClick={() => setAmpliado(v => !v)}>
      {ampliado ? 'Mostrar 5' : filas.length > 10 ? `Ver 10 de ${filas.length}` : `Ver todos (${filas.length})`}</button>}
    <PieRanking filas={mayor} total={total} totalTexto="Consumo neto del periodo" />
  </Panel>;
}

/** Periodo de un solo mes: el gráfico de evolución no tiene recorrido, así que se compara con el periodo anterior y se ofrece ampliar. */
function ComparativoPeriodo({ filas, parcial, ampliar }: { filas: { texto: string; actual: number; anterior: number | null; clase: string }[]; parcial: boolean; ampliar: (id: string) => void }) {
  const max = Math.max(1, ...filas.flatMap(f => [f.actual, f.anterior ?? 0]));
  const ancho = (v: number | null) => `${Math.max(0, v ?? 0) / max * 100}%`;  // un valor negativo (más devuelto que entregado) no tiene barra
  return <div className="rp-comparativo">
    <div className="rp-aviso" role="note"><Info size={16} aria-hidden="true" />
      <div><p>El periodo abarca un solo mes{parcial ? ', todavía en curso (parcial)' : ''}: no hay evolución que dibujar, así que se compara con el periodo anterior de igual duración.</p>
        <div className="rp-aviso-acciones"><button type="button" onClick={() => ampliar('3m')}>Ver últimos 3 meses</button><button type="button" onClick={() => ampliar('6m')}>Ver últimos 6 meses</button></div></div>
    </div>
    {filas.map(f => { const v = variacion(f.actual, f.anterior);
      return <div className="rp-comp-grupo" key={f.texto}>
        <span className="rp-comp-titulo">{f.texto}<Delta valor={v} texto="" /></span>
        <div className="rp-comp-fila"><span>Actual</span><div className="rp-comp-barra"><i className={f.clase} style={{ width: ancho(f.actual) }} /></div><b>{moneda(f.actual)}</b></div>
        <div className="rp-comp-fila rp-comp-anterior"><span>Anterior</span><div className="rp-comp-barra"><i className={f.clase} style={{ width: ancho(f.anterior) }} /></div><b>{f.anterior == null ? 'Sin dato' : moneda(f.anterior)}</b></div>
      </div>; })}
  </div>;
}

function ResumenPareto({ elementos, singular, plural, base }: { elementos: ElementoPareto[]; singular: string; plural: string; base: string }) {
  const { vitales, cantidad } = calcularPareto(elementos);
  if (!cantidad) return null;
  return <p className="rp-pareto-resumen"><b>{vitales} de {cantidad}</b> {vitales === 1 ? singular : plural} el 80 % {base}
    {cantidad > 1 && <small>{pct(vitales / cantidad * 100)} de los elementos</small>}</p>;
}

export function ReportesPage() {
  const [errorCatalogos, setErrorCatalogos] = useState('');
  const [catalogoVersion, setCatalogoVersion] = useState(0);
  const [reporte, setReporte] = useState<ReporteInventario | null>(null);
  const [catalogos, setCatalogos] = useState<ReporteCatalogos | null>(null);
  const [formulario, setFormulario] = useState<ReporteFiltros>(filtrosIniciales);
  const [filtros, setFiltros] = useState<ReporteFiltros>(filtrosIniciales);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [verTodosHallazgos, setVerTodosHallazgos] = useState(false);
  const [vistaDevolucion, setVistaDevolucion] = useState<'proyecto' | 'producto'>('proyecto');

  useEffect(() => {
    let activo = true;
    void obtenerCatalogosReporte()
      .then(respuesta => { if (activo) { setCatalogos(respuesta); setErrorCatalogos(''); } })
      .catch(error => { if (activo) setErrorCatalogos(mensajeApi(error, 'No se pudieron cargar los catálogos del reporte.')); });
    return () => { activo = false; };
  }, [catalogoVersion]);

  const cargar = useCallback(async (signal?: AbortSignal) => {
    setCargando(true);
    setError(null);
    try {
      const respuesta = await obtenerReporteInventario(filtros, signal);
      if (!signal?.aborted) setReporte(respuesta);
    } catch (error) {
      if (signal?.aborted) return;
      setError(mensajeApi(error, 'No se pudo generar el reporte ejecutivo.'));
    } finally {
      if (!signal?.aborted) setCargando(false);
    }
  }, [filtros]);

  useEffect(() => {
    const controller = new AbortController();
    void cargar(controller.signal);
    return () => { controller.abort(); };
  }, [cargar, version]);

  const datos = useMemo(() => {
    if (!reporte) return null;
    const k = reporte.kpis, a = reporte.anterior ?? null, an = reporte.analitica ?? null;
    const compras = numero(k.compras_valor), consumo = numero(k.consumo_neto), entregas = numero(k.entregas_valor), devoluciones = numero(k.devoluciones_valor);
    const tasa = entregas > 0 ? devoluciones / entregas * 100 : null;
    const tasaAnterior = a && numero(a.entregas_valor) > 0 ? numero(a.devoluciones_valor) / numero(a.entregas_valor) * 100 : null;
    const puntos: PuntoTendencia[] = reporte.tendencia.map(t => ({
      periodo: t.periodo, etiqueta: etiquetaMes(t.periodo), corta: etiquetaMes(t.periodo, true),
      compras: numero(t.compras), entregas: numero(t.entregas), devoluciones: numero(t.devoluciones),
      consumo: Math.max(0, numero(t.entregas) - numero(t.devoluciones)),
      parcial: esMesParcial(t.periodo, reporte.periodo.fecha_desde, reporte.periodo.fecha_hasta),
    }));

    // Rankings: con `analitica`, la lista completa del periodo; sin ella, los top del servidor (sin vista «Menor»).
    const proyectos = an ? an.proyectos.map(p => ({ id: p.proyecto_id, nombre: p.nombre, entregas: numero(p.valor_entregas), devuelto: numero(p.valor_devoluciones), valor: numero(p.valor_consumo) }))
      : reporte.top_proyectos.map(p => ({ id: p.proyecto_id, nombre: p.nombre, entregas: 0, devuelto: 0, valor: numero(p.valor_consumo) }));
    const productos = an ? an.productos.map(p => ({ id: p.producto_id, codigo: p.codigo, descripcion: p.descripcion, unidad: p.unidad, cantidad: numero(p.cantidad_neta), devueltas: numero(p.cantidad_devuelta), entregas: numero(p.valor_entregas), devuelto: numero(p.valor_devoluciones), valor: numero(p.valor_consumo) }))
      : reporte.top_productos.map(p => ({ id: p.producto_id, codigo: p.codigo, descripcion: p.descripcion, unidad: p.unidad, cantidad: numero(p.cantidad_neta), devueltas: 0, entregas: 0, devuelto: 0, valor: numero(p.valor_consumo) }));
    const proveedores = (an ? an.proveedores : reporte.top_proveedores).map(p => ({ id: p.proveedor_id, nombre: p.razon_social, compras: p.compras, valor: numero(p.valor_compras) }));
    const filaProyecto = (p: typeof proyectos[number]): FilaRanking => ({ id: p.id, nombre: p.nombre, valor: p.valor, detalle: an && p.devuelto > 0 ? `Entregado ${moneda(p.entregas)} · devuelto ${moneda(p.devuelto)}` : undefined });
    const filaProducto = (p: typeof productos[number]): FilaRanking => ({ id: p.id, nombre: p.codigo, valor: p.valor, detalle: `${p.descripcion} · ${formatoNumero(p.cantidad)} ${p.unidad}` });
    const desc = <T extends { valor: number }>(l: T[]) => [...l].sort((x, y) => y.valor - x.valor);
    const asc = <T extends { valor: number }>(l: T[]) => [...l].sort((x, y) => x.valor - y.valor);

    // Movimientos por tipo: conteo y valor por tipo del servidor; sin `analitica`, valores de los KPI y conteo de la distribución (ajustes juntos).
    const tipos = TIPOS_MOVIMIENTO.map(t => {
      if (an) {
        const filas = an.movimientos_tipo.filter(m => t.tipos.includes(m.tipo));
        return { ...t, movimientos: filas.reduce((s, m) => s + m.movimientos, 0) as number | null, valor: Math.abs(filas.reduce((s, m) => s + numero(m.valor), 0)) };
      }
      const categoria = ({ compras: 'COMPRA', entregas: 'CONSUMO', devoluciones: 'DEVOLUCION', apertura: 'APERTURA' } as Record<string, string>)[t.id];
      const valor = ({ compras, entregas, devoluciones, apertura: numero(k.apertura_valor), 'ajustes-pos': numero(k.ajustes_positivos_valor), 'ajustes-neg': numero(k.ajustes_negativos_valor) } as Record<string, number>)[t.id] ?? 0;
      return { ...t, movimientos: categoria ? (reporte.distribucion.find(d => d.tipo === categoria)?.movimientos ?? 0) : null, valor: Math.abs(valor) };
    }).filter(t => t.siempre || t.valor > 0 || (t.movimientos ?? 0) > 0);
    const totalEntradas = tipos.filter(t => t.sentido === 'entrada').reduce((s, t) => s + t.valor, 0);
    const totalSalidas = tipos.filter(t => t.sentido === 'salida').reduce((s, t) => s + t.valor, 0);

    const paretoProductos: ElementoPareto[] = productos.map(p => ({ id: p.id, etiqueta: p.codigo, nombre: `${p.codigo} · ${p.descripcion}`, valor: p.valor }));
    const paretoProveedores: ElementoPareto[] = proveedores.map(p => ({ id: p.id, etiqueta: p.nombre, nombre: p.nombre, valor: p.valor }));
    // Sin `analitica`, la cola que el servidor no lista se agrega como «Resto» para que el Pareto sume el total real.
    if (!an) {
      const restoProd = consumo - paretoProductos.reduce((s, p) => s + Math.max(0, p.valor), 0);
      if (restoProd > 0.005) paretoProductos.push({ id: 'resto', etiqueta: 'Resto', nombre: 'Productos fuera del top 8', valor: restoProd });
      const restoProv = compras - paretoProveedores.reduce((s, p) => s + p.valor, 0);
      if (restoProv > 0.005) paretoProveedores.push({ id: 'resto', etiqueta: 'Resto', nombre: 'Proveedores fuera del top 5 o sin proveedor', valor: restoProv });
    }

    return {
      compras, consumo, entregas, devoluciones, tasa, puntos, tipos, totalEntradas, totalSalidas, paretoProductos, paretoProveedores, completo: !!an, truncado: !!an?.truncado,
      proyectosMayor: desc(proyectos.filter(p => p.valor > 0)).map(filaProyecto),
      proyectosMenor: an ? asc(proyectos.filter(p => p.entregas > 0)).map(filaProyecto) : null,
      productosMayor: desc(productos.filter(p => p.valor > 0)).map(filaProducto),
      productosMenor: an ? asc(productos.filter(p => p.entregas > 0)).map(filaProducto) : null,
      proveedores: desc(proveedores).map(p => ({ id: p.id, nombre: p.nombre, valor: p.valor, detalle: `${p.compras} ${p.compras === 1 ? 'compra' : 'compras'} en el periodo` })),
      devProyectos: an ? [...proyectos].filter(p => p.devuelto > 0).sort((x, y) => y.devuelto - x.devuelto)
        .map(p => ({ id: p.id, nombre: p.nombre, valor: p.devuelto, detalle: p.entregas > 0 ? `${pct(p.devuelto / p.entregas * 100)} de lo entregado al proyecto` : 'Sin entregas en el periodo (devolución de periodos previos)' })) : null,
      devProductos: an ? [...productos].filter(p => p.devuelto > 0).sort((x, y) => y.devuelto - x.devuelto)
        .map(p => ({ id: p.id, nombre: p.codigo, valor: p.devuelto, detalle: `${formatoNumero(p.devueltas)} ${p.unidad} · ${p.entregas > 0 ? `${pct(p.devuelto / p.entregas * 100)} de lo entregado` : 'sin entregas en el periodo'}` })) : null,
      cobertura: consumo > 0 ? compras / consumo * 100 : null,
      brecha: compras - consumo,
      anteriorCompras: a ? numero(a.compras_valor) : null,
      anteriorConsumo: a ? numero(a.consumo_neto) : null,
      varCompras: variacion(compras, a ? numero(a.compras_valor) : null),
      varConsumo: k.variacion_consumo_pct,
      varTasa: tasa != null && tasaAnterior != null ? tasa - tasaAnterior : null,
      varMovimientos: variacion(k.total_movimientos, a ? a.total_movimientos : null),
      sinMovimientos: k.total_movimientos === 0 && puntos.every(p => !p.compras && !p.consumo),
    };
  }, [reporte]);

  // Lectura ejecutiva: titular con la cobertura y hallazgos del servidor, más la concentración (Pareto) calculada aquí.
  const lectura = useMemo(() => {
    if (!reporte || !datos) return null;
    const titular = datos.cobertura == null ? null : datos.cobertura >= 100
      ? `Las compras cubren el consumo neto del periodo (${pct(datos.cobertura)}).`
      : `El consumo supera a las compras (${pct(datos.cobertura)} de cobertura): parte de la demanda se atendió con existencias previas.`;
    const extra: string[] = [];
    if (datos.completo) {
      const { vitales, cantidad } = calcularPareto(datos.paretoProductos);
      if (cantidad > 1) extra.push(`${vitales} de ${cantidad} productos concentran el 80 % del consumo valorizado.`);
      const dev = datos.devProductos?.[0];
      if (dev && datos.devoluciones > 0) extra.push(`${dev.nombre} es el producto más devuelto: ${pct(dev.valor / datos.devoluciones * 100)} del valor de las devoluciones.`);
    }
    return { titular, hallazgos: [...reporte.hallazgos, ...extra] };
  }, [reporte, datos]);

  function cambiarFiltro(campo: keyof ReporteFiltros, valor: string) {
    setFormulario(actual => ({ ...actual, [campo]: campo.endsWith("_id") ? (valor ? Number(valor) : undefined) : valor }));
  }

  function aplicar(event: FormEvent) {
    event.preventDefault();
    if (formulario.fecha_desde && formulario.fecha_hasta && formulario.fecha_desde > formulario.fecha_hasta) {
      setError("La fecha desde no puede ser posterior a la fecha hasta.");
      return;
    }
    setFiltros({ ...formulario });
  }

  function preset(desde: string) {
    const nuevos = { ...formulario, fecha_desde: desde, fecha_hasta: fechaLocal() };
    setFormulario(nuevos); setFiltros(nuevos);
  }

  function limpiar() {
    const nuevos = { ...filtrosIniciales };
    setFormulario(nuevos);
    setFiltros(nuevos);
  }

  function exportarTendencia() {
    if (!reporte || cargando || error) return;
    descargarCsv(`tendencia-inventario-${reporte.periodo.fecha_desde}-${reporte.periodo.fecha_hasta}.csv`, [['Desde', 'Hasta', 'Periodo', 'Compras', 'Entregas', 'Devoluciones', 'Apertura', 'Ajustes'], ...reporte.tendencia.map(item => [reporte.periodo.fecha_desde, reporte.periodo.fecha_hasta, item.periodo, item.compras, item.entregas, item.devoluciones, item.apertura, item.ajustes])]);
  }
  // Full report as one Excel-compatible CSV: every value comes from the confirmed server response.
  function exportarReporte() {
    if (!reporte || cargando || error) return;
    const k = reporte.kpis, p = reporte.periodo, an = reporte.analitica;
    descargarCsv(`reporte-inventario-${p.fecha_desde}-${p.fecha_hasta}.csv`, [
      ['Reporte de inventario y consumo', 'Desde', p.fecha_desde, 'Hasta', p.fecha_hasta], [],
      ['Indicador', 'Valor (S/)'], ['Movimientos', k.total_movimientos], ['Valor movido', k.valor_movido], ['Compras', k.compras_valor], ['Entregas', k.entregas_valor], ['Devoluciones', k.devoluciones_valor], ['Apertura', k.apertura_valor], ['Ajustes positivos', k.ajustes_positivos_valor], ['Ajustes negativos', k.ajustes_negativos_valor], ['Consumo neto', k.consumo_neto], [],
      ['Distribución por tipo', 'Movimientos', 'Valor (S/)'], ...reporte.distribucion.map(i => [i.tipo, i.movimientos, i.valor]), [],
      ...(an ? [
        ['Movimientos por tipo', 'Movimientos', 'Valor (S/)'], ...an.movimientos_tipo.map(i => [i.tipo, i.movimientos, i.valor]), [],
        ['Proyecto', 'Entregas (S/)', 'Devoluciones (S/)', 'Consumo neto (S/)'], ...an.proyectos.map(i => [i.nombre, i.valor_entregas, i.valor_devoluciones, i.valor_consumo]), [],
        ['Producto', 'Descripción', 'Unidad', 'Cantidad neta', 'Cantidad devuelta', 'Entregas (S/)', 'Devoluciones (S/)', 'Consumo neto (S/)'], ...an.productos.map(i => [i.codigo, i.descripcion, i.unidad, i.cantidad_neta, i.cantidad_devuelta, i.valor_entregas, i.valor_devoluciones, i.valor_consumo]), [],
        ['Proveedor', 'Compras', 'Valor compras (S/)'], ...an.proveedores.map(i => [i.razon_social, i.compras, i.valor_compras]), [],
      ] : [
        ['Consumo por proyecto', 'Valor (S/)'], ...reporte.top_proyectos.map(i => [i.nombre, i.valor_consumo]), [],
        ['Producto', 'Descripción', 'Unidad', 'Cantidad neta', 'Valor consumo (S/)'], ...reporte.top_productos.map(i => [i.codigo, i.descripcion, i.unidad, i.cantidad_neta, i.valor_consumo]), [],
        ['Proveedor', 'Compras', 'Valor compras (S/)'], ...reporte.top_proveedores.map(i => [i.razon_social, i.compras, i.valor_compras]), [],
      ]),
      ['Periodo', 'Compras', 'Entregas', 'Devoluciones', 'Apertura', 'Ajustes'], ...reporte.tendencia.map(i => [i.periodo, i.compras, i.entregas, i.devoluciones, i.apertura, i.ajustes]),
    ]);
  }

  const nombreFiltro = (lista: { id: number; nombre: string; codigo: string | null }[] | undefined, id: number | undefined, todos: string) =>
    !id ? todos : (lista?.find(i => i.id === id)?.nombre ?? `#${id}`);
  const exportable = !!reporte && !cargando && !error;
  const presetDesde = (id: string) => { const p = PRESETS.find(x => x.id === id); if (p) preset(p.desde()); };

  return (
    <div className="erp-page reportes-page">
      <ErpPageHeader title="Inventario y consumo" module="Reportes" description="Tablero ejecutivo de compras, entregas, devoluciones y consumo valorizado, según el periodo confirmado por el servidor."
        actions={<div className="rp-acciones">
          <button type="button" className="erp-button" disabled={cargando} onClick={() => setVersion(v => v + 1)}><RefreshCw size={15} aria-hidden="true" />Actualizar reporte</button>
          <button type="button" className="erp-button" disabled={!exportable} onClick={exportarTendencia}>Exportar tendencia CSV</button>
          <button type="button" className="erp-button" disabled={!exportable} onClick={exportarReporte} title="Archivo CSV con todo el reporte; se abre en Excel.">Exportar reporte CSV (Excel)</button>
          <button type="button" className="erp-button" disabled={!exportable} onClick={() => window.print()} title="Abre el diálogo de impresión del navegador; elige «Guardar como PDF» para obtener el archivo. No es un PDF generado por el servidor.">Imprimir o guardar PDF (navegador)</button>
        </div>} />

      <form className="reportes-filters" onSubmit={aplicar} aria-label="Filtros del reporte">
        <div className="rp-presets" role="group" aria-label="Periodos rápidos">
          <CalendarDays size={16} aria-hidden="true" />
          {PRESETS.map(p => { const d = p.desde(); const actual = filtros.fecha_desde === d && filtros.fecha_hasta === fechaLocal();
            return <button key={p.id} type="button" aria-pressed={actual} className={actual ? 'activo' : ''} onClick={() => preset(d)}>{p.texto}</button>; })}
        </div>
        <div className="rp-campos">
          <label><span>Desde</span><input type="date" value={formulario.fecha_desde || ""} onChange={e => cambiarFiltro("fecha_desde", e.target.value)} /></label>
          <label><span>Hasta</span><input type="date" value={formulario.fecha_hasta || ""} onChange={e => cambiarFiltro("fecha_hasta", e.target.value)} /></label>
          <label><span>Proyecto</span><select aria-label="Proyecto del reporte" value={formulario.proyecto_id || ''} onChange={e => cambiarFiltro('proyecto_id', e.target.value)} disabled={!catalogos || !!errorCatalogos}><option value="">Todos los proyectos</option>{catalogos?.proyectos.map(item => <option key={item.id} value={item.id}>{item.nombre} - {item.estado}</option>)}</select></label>
          <label><span>Proveedor</span><select value={formulario.proveedor_id || ""} onChange={e => cambiarFiltro("proveedor_id", e.target.value)}><option value="">Todos los proveedores</option>{catalogos?.proveedores.map(item => <option key={item.id} value={item.id}>{item.nombre} - {item.estado}</option>)}</select></label>
          <label><span>Almacén</span><select value={formulario.almacen_id || ""} onChange={e => cambiarFiltro("almacen_id", e.target.value)}><option value="">Todos los almacenes</option>{catalogos?.almacenes.map(item => <option key={item.id} value={item.id}>{item.codigo} - {item.nombre}</option>)}</select></label>
          <div className="reportes-filter-actions">
            <button type="submit" className="erp-button erp-button-primary">Aplicar</button>
            <button type="button" className="erp-button" onClick={limpiar}><FilterX size={15} aria-hidden="true" />Limpiar</button>
          </div>
        </div>
      </form>

      {error && <div className="reportes-alert" role="alert">{error}</div>}
      {errorCatalogos && <ErpState kind="error" title="Catálogos del reporte no disponibles" description={errorCatalogos} onRetry={() => setCatalogoVersion(v => v + 1)} />}
      {cargando && reporte && <ErpState kind="loading" title="Actualizando reporte…" description="Los datos visibles pertenecen al último periodo confirmado. La exportación se habilitará al terminar." />}
      {error && reporte && <p role="status">Se conservan los datos del último periodo confirmado, indicado a continuación. Corrige los filtros o actualiza antes de exportar.</p>}

      {cargando && !reporte ? (
        <div className="reportes-loading"><RefreshCw size={24} className="reportes-spin" aria-hidden="true" />Generando reporte...</div>
      ) : reporte && datos && lectura ? (
        <>
          <p className="rp-contexto">
            <span>Periodo <strong>{fechaCorta(reporte.periodo.fecha_desde)} – {fechaCorta(reporte.periodo.fecha_hasta)}</strong></span>
            <span>Comparado con <strong>{fechaCorta(reporte.periodo.anterior_desde)} – {fechaCorta(reporte.periodo.anterior_hasta)}</strong></span>
            <span>Proyecto: <strong>{nombreFiltro(catalogos?.proyectos, filtros.proyecto_id, 'todos')}</strong></span>
            <span>Proveedor: <strong>{nombreFiltro(catalogos?.proveedores, filtros.proveedor_id, 'todos')}</strong></span>
            <span>Almacén: <strong>{nombreFiltro(catalogos?.almacenes, filtros.almacen_id, 'todos')}</strong></span>
          </p>

          <section className="rp-kpis" aria-label="Indicadores principales">
            <Kpi principal="compras" titulo="Compras del periodo" valor={moneda(datos.compras)} spark={<Sparkline valores={datos.puntos.map(p => p.compras)} etiqueta="Compras por mes" />}>
              <Delta valor={datos.varCompras} /></Kpi>
            <Kpi principal="consumo" titulo="Consumo neto" valor={moneda(datos.consumo)} spark={<Sparkline valores={datos.puntos.map(p => p.consumo)} etiqueta="Consumo neto por mes" />}>
              <Delta valor={datos.varConsumo} /><small>Entregas {moneda(datos.entregas)} menos devoluciones</small></Kpi>
            <Kpi titulo="Tasa de devolución" valor={datos.tasa == null ? 'Sin base' : pct(datos.tasa)}>
              <Delta valor={datos.varTasa} unidad="pp" /><small>Devoluciones {moneda(datos.devoluciones)} / entregas</small></Kpi>
            <Kpi titulo="Cobertura por compras" valor={datos.cobertura == null ? 'Sin base' : pct(datos.cobertura)}>
              {datos.cobertura != null && <div className="rp-medidor" aria-hidden="true"><i style={{ width: `${Math.min(100, datos.cobertura / 2)}%` }} /><b /></div>}
              <small>{datos.cobertura == null ? 'Sin consumo neto en el periodo' : datos.cobertura >= 100 ? 'Compras / consumo neto · cubren el consumo' : 'Compras / consumo neto · no cubren el consumo'}</small></Kpi>
            <Kpi titulo="Brecha compras − consumo" valor={`${datos.brecha > 0 ? '+' : ''}${moneda(datos.brecha)}`} tono={datos.brecha < 0 ? 'neg' : datos.brecha > 0 ? 'pos' : undefined}>
              <small>{datos.brecha >= 0 ? 'Compras por encima del consumo neto' : 'Consumo atendido con existencias previas'}</small></Kpi>
            <Kpi titulo="Movimientos" valor={String(reporte.kpis.total_movimientos)}>
              <Delta valor={datos.varMovimientos} /><small>Operaciones confirmadas · {moneda(reporte.kpis.valor_movido)} movidos</small></Kpi>
          </section>

          <div className="rp-fila-principal">
            <Panel titulo={datos.puntos.length === 1 && !datos.sinMovimientos ? 'Periodo frente al anterior' : 'Evolución mensual'}
              subtitulo="Compras y consumo neto (entregas y EPP histórico menos devoluciones)." className="rp-tendencia">
              {datos.sinMovimientos
                ? <div className="rp-vacio-grafico"><strong>Sin movimientos en el periodo</strong><span>Amplía el rango de fechas o quita filtros para ver la tendencia.</span></div>
                : datos.puntos.length === 1
                  ? <ComparativoPeriodo parcial={datos.puntos[0].parcial} ampliar={presetDesde} filas={[
                      { texto: 'Compras', actual: datos.compras, anterior: datos.anteriorCompras, clase: 'rp-c-compras' },
                      { texto: 'Consumo neto', actual: datos.consumo, anterior: datos.anteriorConsumo, clase: 'rp-c-consumo' },
                    ]} />
                  : <TendenciaReporte puntos={datos.puntos} moneda={moneda} compacta={monedaCompacta} />}
              <p className="rp-nota">Valores mensuales reales. Los meses incompletos se marcan como parciales y no se extrapolan.</p>
            </Panel>

            <Panel titulo="Lectura ejecutiva" className="rp-insights">
              {lectura.titular && <p className={datos.cobertura != null && datos.cobertura < 100 ? 'rp-titular rp-titular-alerta' : 'rp-titular'}>{lectura.titular}</p>}
              {lectura.hallazgos.length ? <ol className="rp-hallazgos">
                {(verTodosHallazgos ? lectura.hallazgos : lectura.hallazgos.slice(0, 4)).map((h, i) => <li key={`${i}-${h}`}>{h}</li>)}
              </ol> : <p className="rp-vacio">Sin hallazgos: no hay movimientos confirmados en el periodo.</p>}
              {lectura.hallazgos.length > 4 && <button type="button" className="rp-enlace" aria-expanded={verTodosHallazgos} onClick={() => setVerTodosHallazgos(v => !v)}>
                {verTodosHallazgos ? 'Ver menos' : `Ver ${lectura.hallazgos.length - 4} hallazgos más`}</button>}
            </Panel>
          </div>

          <h2 className="rp-seccion">Rankings del periodo</h2>
          <div className="rp-rankings">
            <RankingConsumo titulo="Proyectos por consumo" subtitulo="Consumo neto valorizado y participación en el total." clase="rp-c-consumo"
              notaMenor="Menor consumo neto entre los proyectos con entregas en el periodo." total={datos.consumo} vacio="Sin consumo por proyecto."
              mayor={datos.proyectosMayor} menor={datos.proyectosMenor} />
            <RankingConsumo titulo="Productos por consumo valorizado" subtitulo="Productos con mayor consumo neto en soles." clase="rp-c-consumo" ampliable
              notaMenor="Menor consumo neto entre los productos entregados en el periodo." total={datos.consumo} vacio="Sin consumo de productos."
              mayor={datos.productosMayor} menor={datos.productosMenor} />
            <Panel titulo="Principales proveedores" subtitulo="Concentración del valor comprado." className="rp-ranking">
              <ListaRanking filas={datos.proveedores} total={datos.compras} vacio="Sin compras a proveedores." limite={5} clase="rp-c-compras" />
              <PieRanking filas={datos.proveedores} total={datos.compras} totalTexto="Compras del periodo" />
            </Panel>
          </div>

          <h2 className="rp-seccion">Concentración (Pareto)</h2>
          <div className="rp-dos">
            <Panel titulo="Pareto de consumo por producto" subtitulo="Participación de cada producto en el consumo neto valorizado y su acumulado." className="rp-pareto">
              {datos.paretoProductos.some(p => p.valor > 0) ? <>
                <ResumenPareto elementos={datos.paretoProductos} singular="producto explica" plural="productos explican" base="del consumo" />
                <ParetoReporte elementos={datos.paretoProductos} nombreSerie="consumo" moneda={moneda} clase="rp-c-consumo" />
              </> : <p className="rp-vacio">Sin consumo de productos en el periodo.</p>}
              {!datos.completo && <p className="rp-nota">Parcial: el servidor solo envía los 8 primeros productos; el resto se agrupa.</p>}
            </Panel>
            <Panel titulo="Pareto de compras por proveedor" subtitulo="Participación de cada proveedor en el valor comprado y su acumulado." className="rp-pareto">
              {datos.paretoProveedores.some(p => p.valor > 0) ? <>
                <ResumenPareto elementos={datos.paretoProveedores} singular="proveedor explica" plural="proveedores explican" base="de las compras" />
                <ParetoReporte elementos={datos.paretoProveedores} nombreSerie="compras" moneda={moneda} clase="rp-c-compras" />
              </> : <p className="rp-vacio">Sin compras a proveedores en el periodo.</p>}
              {!datos.completo && <p className="rp-nota">Parcial: el servidor solo envía los 5 primeros proveedores; el resto se agrupa.</p>}
            </Panel>
          </div>

          <h2 className="rp-seccion">Devoluciones y movimientos</h2>
          <div className="rp-dos">
            <Panel titulo="Devoluciones" subtitulo={vistaDevolucion === 'proyecto' ? 'Valor devuelto por proyecto y su proporción sobre lo entregado.' : 'Productos más devueltos (valor) y su proporción sobre lo entregado.'}
              className="rp-ranking rp-devoluciones" acciones={datos.devProyectos && <Vista etiqueta="Ver devoluciones por" valor={vistaDevolucion} cambiar={setVistaDevolucion}
                opciones={[{ id: 'proyecto', texto: 'Por proyecto' }, { id: 'producto', texto: 'Por producto' }]} />}>
              <dl className="rp-flujo-resumen rp-dev-resumen">
                <div><dt>Valor devuelto</dt><dd>{moneda(datos.devoluciones)}</dd></div>
                <div><dt>Sobre lo entregado</dt><dd>{datos.tasa == null ? 'Sin entregas' : pct(datos.tasa)}</dd></div>
                <div><dt>Devoluciones</dt><dd>{datos.tipos.find(t => t.id === 'devoluciones')?.movimientos ?? '—'}</dd></div>
              </dl>
              {datos.devProyectos && datos.devProductos
                ? <ListaRanking filas={vistaDevolucion === 'proyecto' ? datos.devProyectos : datos.devProductos} total={datos.devoluciones} limite={5} clase="rp-c-devolucion"
                    vacio="Sin devoluciones en el periodo." />
                : <p className="rp-vacio">El servidor no envía el detalle de devoluciones por proyecto o producto.</p>}
              <p className="rp-nota">La participación de cada fila es sobre el total devuelto; el detalle indica qué parte de lo entregado se devolvió.</p>
            </Panel>

            <Panel titulo="Movimientos por tipo" subtitulo="Operaciones confirmadas y valor por tipo: entradas y salidas de stock valorizadas." className="rp-movtipos">
              <dl className="rp-flujo-resumen">
                <div><dt>Entradas</dt><dd>{moneda(datos.totalEntradas)}</dd></div>
                <div><dt>Salidas</dt><dd>{moneda(datos.totalSalidas)}</dd></div>
                <div><dt>Neto del periodo</dt><dd>{moneda(datos.totalEntradas - datos.totalSalidas)}</dd></div>
              </dl>
              <ul className="rp-tipos" aria-label="Movimientos por tipo">
                {datos.tipos.map(t => { const max = Math.max(1, ...datos.tipos.map(x => x.valor));
                  return <li key={t.id} className={`rp-tipo rp-tipo-${t.sentido}`}>
                    <span className="rp-tipo-nombre"><strong>{t.texto}</strong><small>{t.sentido === 'entrada' ? 'Entrada' : 'Salida'} · {t.movimientos == null ? 'conteo junto a los otros ajustes' : `${t.movimientos} ${t.movimientos === 1 ? 'movimiento' : 'movimientos'}`}</small></span>
                    <b>{moneda(t.valor)}</b>
                    <div className="rp-barra" aria-hidden="true"><i style={{ width: `${t.valor > 0 ? Math.max(1.5, t.valor / max * 100) : 0}%` }} /></div>
                  </li>; })}
              </ul>
              <p className="rp-nota">El neto no es el stock final: el reporte no recibe el saldo valorizado al inicio del periodo (consúltalo en Stock).</p>
            </Panel>
          </div>
          {datos.truncado && <p className="rp-aviso-linea" role="note">Algunas listas superan {reporte.analitica?.limite} filas: los rankings inversos y el Pareto usan las primeras {reporte.analitica?.limite} por valor. Acota el periodo o filtra para un detalle completo.</p>}

          <details className="erp-card reportes-datos"><summary>Ver datos de los gráficos</summary>
            <p>Valores del servidor para el periodo confirmado. Las tablas permiten consultar los gráficos con teclado o lector de pantalla.</p>
            <ErpDataTable rows={reporte.tendencia} rowKey={item => item.periodo} caption="Tendencia mensual del reporte" columns={[
              { key: 'periodo', label: 'Periodo', render: item => item.periodo },
              { key: 'compras', label: 'Compras', render: item => moneda(item.compras) },
              { key: 'entregas', label: 'Entregas', render: item => moneda(item.entregas) },
              { key: 'devoluciones', label: 'Devoluciones', render: item => moneda(item.devoluciones) },
              { key: 'apertura', label: 'Apertura', render: item => moneda(item.apertura) },
              { key: 'ajustes', label: 'Ajustes', render: item => moneda(item.ajustes) },
            ]} />
            <ErpDataTable rows={datos.tipos} rowKey={item => item.id} caption="Movimientos por tipo" columns={[
              { key: 'tipo', label: 'Tipo', render: item => item.texto },
              { key: 'sentido', label: 'Sentido', render: item => item.sentido === 'entrada' ? 'Entrada' : 'Salida' },
              { key: 'movimientos', label: 'Movimientos', render: item => item.movimientos ?? '—' },
              { key: 'valor', label: 'Valor', render: item => moneda(item.valor) },
            ]} />
            {[{ titulo: 'Pareto de consumo por producto', col: 'Producto', lista: datos.paretoProductos }, { titulo: 'Pareto de compras por proveedor', col: 'Proveedor', lista: datos.paretoProveedores }].map(t =>
              <ErpDataTable key={t.titulo} rows={calcularPareto(t.lista).columnas} rowKey={item => String(item.id)} caption={t.titulo} columns={[
                { key: 'nombre', label: t.col, render: item => item.nombre },
                { key: 'valor', label: 'Valor', render: item => moneda(item.valor) },
                { key: 'share', label: 'Participación', render: item => pct(item.share) },
                { key: 'acumulado', label: 'Acumulado', render: item => pct(item.acumulado) },
              ]} />)}
          </details>
        </>
      ) : null}
    </div>
  );
}
