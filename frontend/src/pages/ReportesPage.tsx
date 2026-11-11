import {
  ArrowDownRight,
  ArrowUpRight,
  CalendarDays,
  FilterX,
  Lightbulb,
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

/* UAT-009: tablero ejecutivo de inventario y consumo. Todos los valores salen de la respuesta confirmada del servidor
   (/api/reportes/inventario); la página solo calcula proporciones entre esos valores y nunca extrapola meses parciales. */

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

function Kpi({ titulo, valor, tono, children, spark }: { titulo: string; valor: string; tono?: 'pos' | 'neg'; children?: ReactNode; spark?: ReactNode }) {
  return <article className="rp-kpi">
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

interface FilaRanking { id: number; nombre: string; detalle?: string; valor: number }

function Ranking({ titulo, subtitulo, filas, total, totalTexto, vacio }: { titulo: string; subtitulo: string; filas: FilaRanking[]; total: number; totalTexto: string; vacio: string }) {
  const max = Math.max(1, ...filas.map(f => f.valor));
  const primero = filas[0] && total > 0 ? filas[0].valor / total * 100 : null;
  return <Panel titulo={titulo} subtitulo={subtitulo} className="rp-ranking">
    {filas.length ? <ol className="rp-lista">
      {filas.map((f, i) => <li className="rp-fila" key={f.id}>
        <span className="rp-pos" aria-hidden="true">{i + 1}</span>
        <div className="rp-fila-texto"><strong title={f.nombre}>{f.nombre}</strong>{f.detalle && <small title={f.detalle}>{f.detalle}</small>}</div>
        <div className="rp-fila-valor"><b>{moneda(f.valor)}</b>{total > 0 && <span className="rp-share">{pct(f.valor / total * 100)}</span>}</div>
        <div className="rp-barra" aria-hidden="true"><i style={{ width: `${Math.max(1.5, f.valor / max * 100)}%` }} /></div>
      </li>)}
    </ol> : <p className="rp-vacio">{vacio}</p>}
    <footer className="rp-panel-pie"><span>{totalTexto}</span><b>{moneda(total)}</b>{primero != null && <small>El primero concentra {pct(primero)}</small>}</footer>
  </Panel>;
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
  const [verTodosProductos, setVerTodosProductos] = useState(false);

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
    const k = reporte.kpis, a = reporte.anterior ?? null;
    const compras = numero(k.compras_valor), consumo = numero(k.consumo_neto), entregas = numero(k.entregas_valor), devoluciones = numero(k.devoluciones_valor);
    const tasa = entregas > 0 ? devoluciones / entregas * 100 : null;
    const tasaAnterior = a && numero(a.entregas_valor) > 0 ? numero(a.devoluciones_valor) / numero(a.entregas_valor) * 100 : null;
    const puntos: PuntoTendencia[] = reporte.tendencia.map(t => ({
      periodo: t.periodo, etiqueta: etiquetaMes(t.periodo), corta: etiquetaMes(t.periodo, true),
      compras: numero(t.compras), entregas: numero(t.entregas), devoluciones: numero(t.devoluciones),
      consumo: Math.max(0, numero(t.entregas) - numero(t.devoluciones)),
      parcial: esMesParcial(t.periodo, reporte.periodo.fecha_desde, reporte.periodo.fecha_hasta),
    }));
    const entradas = [
      { id: 'apertura', texto: 'Apertura (stock inicial)', valor: numero(k.apertura_valor) },
      { id: 'compras', texto: 'Compras', valor: compras },
      { id: 'devoluciones', texto: 'Devoluciones', valor: devoluciones },
      { id: 'ajustes-pos', texto: 'Ajustes positivos', valor: numero(k.ajustes_positivos_valor) },
    ];
    const salidas = [
      { id: 'entregas', texto: 'Entregas', valor: entregas },
      { id: 'ajustes-neg', texto: 'Ajustes negativos', valor: Math.abs(numero(k.ajustes_negativos_valor)) },
    ];
    return {
      compras, consumo, entregas, devoluciones, tasa, puntos, entradas, salidas,
      cobertura: consumo > 0 ? compras / consumo * 100 : null,
      brecha: compras - consumo,
      varCompras: variacion(compras, a ? numero(a.compras_valor) : null),
      varConsumo: k.variacion_consumo_pct,
      varTasa: tasa != null && tasaAnterior != null ? tasa - tasaAnterior : null,
      varMovimientos: variacion(k.total_movimientos, a ? a.total_movimientos : null),
      sinMovimientos: k.total_movimientos === 0 && puntos.every(p => !p.compras && !p.consumo),
    };
  }, [reporte]);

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
    const k = reporte.kpis, p = reporte.periodo;
    descargarCsv(`reporte-inventario-${p.fecha_desde}-${p.fecha_hasta}.csv`, [
      ['Reporte de inventario y consumo', 'Desde', p.fecha_desde, 'Hasta', p.fecha_hasta], [],
      ['Indicador', 'Valor (S/)'], ['Movimientos', k.total_movimientos], ['Valor movido', k.valor_movido], ['Compras', k.compras_valor], ['Entregas', k.entregas_valor], ['Devoluciones', k.devoluciones_valor], ['Apertura', k.apertura_valor], ['Ajustes positivos', k.ajustes_positivos_valor], ['Ajustes negativos', k.ajustes_negativos_valor], ['Consumo neto', k.consumo_neto], [],
      ['Distribución por tipo', 'Movimientos', 'Valor (S/)'], ...reporte.distribucion.map(i => [i.tipo, i.movimientos, i.valor]), [],
      ['Consumo por proyecto', 'Valor (S/)'], ...reporte.top_proyectos.map(i => [i.nombre, i.valor_consumo]), [],
      ['Producto', 'Descripción', 'Unidad', 'Cantidad neta', 'Valor consumo (S/)'], ...reporte.top_productos.map(i => [i.codigo, i.descripcion, i.unidad, i.cantidad_neta, i.valor_consumo]), [],
      ['Proveedor', 'Compras', 'Valor compras (S/)'], ...reporte.top_proveedores.map(i => [i.razon_social, i.compras, i.valor_compras]), [],
      ['Periodo', 'Compras', 'Entregas', 'Devoluciones', 'Apertura', 'Ajustes'], ...reporte.tendencia.map(i => [i.periodo, i.compras, i.entregas, i.devoluciones, i.apertura, i.ajustes]),
    ]);
  }

  const nombreFiltro = (lista: { id: number; nombre: string; codigo: string | null }[] | undefined, id: number | undefined, todos: string) =>
    !id ? todos : (lista?.find(i => i.id === id)?.nombre ?? `#${id}`);
  const productos = reporte ? (verTodosProductos ? reporte.top_productos : reporte.top_productos.slice(0, 5)) : [];
  const exportable = !!reporte && !cargando && !error;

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
      ) : reporte && datos ? (
        <>
          <p className="rp-contexto">
            <span>Periodo <strong>{fechaCorta(reporte.periodo.fecha_desde)} – {fechaCorta(reporte.periodo.fecha_hasta)}</strong></span>
            <span>Comparado con <strong>{fechaCorta(reporte.periodo.anterior_desde)} – {fechaCorta(reporte.periodo.anterior_hasta)}</strong></span>
            <span>Proyecto: <strong>{nombreFiltro(catalogos?.proyectos, filtros.proyecto_id, 'todos')}</strong></span>
            <span>Proveedor: <strong>{nombreFiltro(catalogos?.proveedores, filtros.proveedor_id, 'todos')}</strong></span>
            <span>Almacén: <strong>{nombreFiltro(catalogos?.almacenes, filtros.almacen_id, 'todos')}</strong></span>
          </p>

          <section className="rp-kpis" aria-label="Indicadores principales">
            <Kpi titulo="Compras del periodo" valor={moneda(datos.compras)} spark={<Sparkline valores={datos.puntos.map(p => p.compras)} etiqueta="Compras por mes" />}>
              <Delta valor={datos.varCompras} /></Kpi>
            <Kpi titulo="Consumo neto" valor={moneda(datos.consumo)} spark={<Sparkline valores={datos.puntos.map(p => p.consumo)} etiqueta="Consumo neto por mes" />}>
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
            <Panel titulo="Evolución mensual" subtitulo="Compras y consumo neto (entregas y EPP histórico menos devoluciones) por mes." className="rp-tendencia">
              {datos.sinMovimientos
                ? <div className="rp-vacio-grafico"><strong>Sin movimientos en el periodo</strong><span>Amplía el rango de fechas o quita filtros para ver la tendencia.</span></div>
                : <TendenciaReporte puntos={datos.puntos} moneda={moneda} compacta={monedaCompacta} />}
              <p className="rp-nota">Valores mensuales reales. Los meses incompletos se marcan como parciales y no se extrapolan.</p>
            </Panel>

            <Panel titulo="Lectura ejecutiva" subtitulo="Hallazgos calculados a partir del periodo seleccionado." className="rp-insights">
              {reporte.hallazgos.length || datos.cobertura != null ? <ul>
                {reporte.hallazgos.map((h, i) => <li key={`${i}-${h}`}><Lightbulb size={16} aria-hidden="true" /><p>{h}</p></li>)}
                {datos.cobertura != null && <li><Lightbulb size={16} aria-hidden="true" /><p>{datos.cobertura >= 100
                  ? `Las compras del periodo cubren el consumo neto registrado (${pct(datos.cobertura)}).`
                  : `El consumo supera las compras del periodo (${pct(datos.cobertura)}); parte de la demanda se atiende con existencias previas.`}</p></li>}
              </ul> : <p className="rp-vacio">Sin hallazgos: no hay movimientos confirmados en el periodo.</p>}
            </Panel>
          </div>

          <div className="rp-rankings">
            <Ranking titulo="Proyectos con mayor consumo" subtitulo="Consumo neto valorizado y participación." total={datos.consumo} totalTexto="Consumo neto del periodo" vacio="Sin consumo por proyecto."
              filas={reporte.top_proyectos.map(i => ({ id: i.proyecto_id, nombre: i.nombre, valor: numero(i.valor_consumo) }))} />
            <Ranking titulo="Productos de mayor impacto" subtitulo="Ranking económico de consumo." total={datos.consumo} totalTexto="Consumo neto del periodo" vacio="Sin consumo de productos."
              filas={productos.map(i => ({ id: i.producto_id, nombre: i.codigo, detalle: `${i.descripcion} · ${formatoNumero(i.cantidad_neta)} ${i.unidad}`, valor: numero(i.valor_consumo) }))} />
            <Ranking titulo="Principales proveedores" subtitulo="Concentración del valor comprado." total={datos.compras} totalTexto="Compras del periodo" vacio="Sin compras a proveedores."
              filas={reporte.top_proveedores.map(i => ({ id: i.proveedor_id, nombre: i.razon_social, detalle: `${i.compras} ${i.compras === 1 ? 'compra' : 'compras'} en el periodo`, valor: numero(i.valor_compras) }))} />
          </div>
          {reporte.top_productos.length > 5 && <button type="button" className="rp-mas" aria-expanded={verTodosProductos} onClick={() => setVerTodosProductos(v => !v)}>
            {verTodosProductos ? 'Mostrar solo los 5 productos principales' : `Ver los ${reporte.top_productos.length} productos del ranking`}</button>}

          <Panel titulo="Flujo valorizado del periodo" subtitulo="Entradas y salidas de stock valorizadas, separadas por tipo de movimiento." className="rp-flujo">
            {(() => {
              const te = datos.entradas.reduce((s, x) => s + x.valor, 0), ts = datos.salidas.reduce((s, x) => s + x.valor, 0), max = Math.max(1, te, ts);
              const barra = (titulo: string, partes: typeof datos.entradas, total: number, clase: string) => <div className="rp-flujo-fila">
                <span className="rp-flujo-titulo">{titulo}</span>
                <div className="rp-flujo-barra" role="img" aria-label={`${titulo}: ${partes.filter(p => p.valor).map(p => `${p.texto} ${moneda(p.valor)}`).join(', ') || 'sin valor'}`}>
                  {partes.map(p => p.valor > 0 && <i key={p.id} className={`${clase} rp-seg-${p.id}`} style={{ width: `${p.valor / max * 100}%` }} title={`${p.texto}: ${moneda(p.valor)}`} />)}
                </div>
                <b>{moneda(total)}</b>
              </div>;
              return <>
                {barra('Entradas', datos.entradas, te, 'rp-seg-entrada')}
                {barra('Salidas', datos.salidas, ts, 'rp-seg-salida')}
                <ul className="rp-flujo-leyenda">{[...datos.entradas, ...datos.salidas].map(p =>
                  <li key={p.id}><i className={`rp-seg-${p.id}`} aria-hidden="true" />{p.texto}<b>{moneda(p.valor)}</b></li>)}</ul>
                <p className="rp-nota">Movimiento neto del periodo: <strong>{moneda(te - ts)}</strong>. No es el stock final: el reporte no recibe el saldo valorizado al inicio del periodo, por eso el stock final no se muestra aquí (consúltalo en Stock).</p>
              </>;
            })()}
          </Panel>

          <details className="erp-card reportes-datos"><summary>Ver datos de la tendencia y distribución</summary>
            <p>Valores del servidor para el periodo confirmado. La tabla permite consultar el gráfico con teclado o lector de pantalla.</p>
            <ErpDataTable rows={reporte.tendencia} rowKey={item => item.periodo} caption="Tendencia mensual del reporte" columns={[
              { key: 'periodo', label: 'Periodo', render: item => item.periodo },
              { key: 'compras', label: 'Compras', render: item => moneda(item.compras) },
              { key: 'entregas', label: 'Entregas', render: item => moneda(item.entregas) },
              { key: 'devoluciones', label: 'Devoluciones', render: item => moneda(item.devoluciones) },
              { key: 'apertura', label: 'Apertura', render: item => moneda(item.apertura) },
              { key: 'ajustes', label: 'Ajustes', render: item => moneda(item.ajustes) },
            ]} />
            <ErpDataTable rows={reporte.distribucion} rowKey={item => item.tipo} caption="Distribución por tipo de movimiento" columns={[
              { key: 'tipo', label: 'Tipo', render: item => item.tipo },
              { key: 'movimientos', label: 'Movimientos', render: item => item.movimientos },
              { key: 'valor', label: 'Valor', render: item => moneda(item.valor) },
            ]} />
          </details>
        </>
      ) : null}
    </div>
  );
}
