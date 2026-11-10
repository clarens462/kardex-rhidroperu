import { CLASIFICACION_TEXTO } from '../api/greSimulada';
import type { ClasificacionUbicacion, PuntoSimulado, VistaGreSimulada } from '../api/greSimulada';
import './GreSimuladaDocumento.css';

/** UAT-008: la GRE simulada presentada como guía, en el mismo orden que su PDF (gre_simulada_pdf._generar_v2): cabecera con el emisor y el recuadro
 *  del documento, datos del traslado, transporte, bienes, observaciones y advertencias. Solo muestra lo que devuelve el servidor; nunca es oficial. */
const LEYENDAS = ['Documento de ensayo — sin validez tributaria', 'No se envía a SUNAT', 'No autoriza traslado real'];

function lugar(p: PuntoSimulado | null, extra?: { clasificacion?: ClasificacionUbicacion | null; punto_recepcion?: string | null }) {
  if (!p) return <>No aplica en este motivo</>;
  const zona = p.lugar ? [p.lugar.departamento, p.lugar.provincia, p.lugar.distrito].filter(Boolean).join(' - ') : '';
  return <>{p.direccion}<br /><small>{zona ? `${zona} · ` : ''}ubigeo {p.ubigeo}{p.establecimiento ? ` · establecimiento ${p.establecimiento}` : ''}</small>
    {extra?.clasificacion && <><br /><small className="guia-clase">{CLASIFICACION_TEXTO[extra.clasificacion]}</small></>}
    {extra?.punto_recepcion && <><br /><small>Recepción: {extra.punto_recepcion}</small></>}</>;
}
const Celda = ({ etiqueta, children, ancha }: { etiqueta: string; children: React.ReactNode; ancha?: boolean }) =>
  <div className={ancha ? 'guia-celda ancha' : 'guia-celda'}><dt>{etiqueta}</dt><dd>{children}</dd></div>;

export function GreSimuladaDocumento({ g }: { g: VistaGreSimulada }) {
  const t = g.traslado, r = g.remitente, campos = t.origen_datos?.campos ?? {}, llegada = campos.llegada as { clasificacion?: ClasificacionUbicacion | null; punto_recepcion?: string | null } | undefined;
  const persona = (p?: { tipo_documento: string; documento: string; nombre: string } | null) => p ? `${p.nombre} · ${p.tipo_documento === '6' ? 'RUC' : 'Doc.'} ${p.documento}` : '—';
  const peso = campos.peso as { fuente?: string; confirmado_por_id?: number } | undefined;
  return <article className="guia-doc" aria-label={`Guía simulada ${g.numero ?? 'en vista previa'}`}>
    <div className="guia-marca" aria-hidden="true"><span>SIMULACIÓN · SIN VALIDEZ</span></div>
    <header className="guia-cab">
      <div className="guia-emisor"><strong>{r.razon_social ?? r.nombre}</strong><span>RUC {r.ruc} · emisor de la instancia de ensayo</span>
        <span>Almacén de origen: {g.almacen_codigo ?? '—'} · Proyecto: {g.proyecto_nombre ?? '—'}</span></div>
      <div className="guia-caja"><span>R.U.C. {r.ruc}</span><strong>GUÍA DE REMISIÓN REMITENTE</strong><span className="guia-ensayo">ENSAYO · SIMULADA</span>
        <span className="guia-numero">{g.numero ?? 'Número: se asigna al emitir'}</span></div>
    </header>
    <p className="guia-banda" role="note">{LEYENDAS.join(' · ')}</p>
    <section aria-labelledby="guia-traslado"><h4 id="guia-traslado">Datos del traslado</h4>
      <dl className="guia-rejilla">
        <Celda etiqueta="Fecha de emisión">{g.fecha_emision}</Celda><Celda etiqueta="Fecha de inicio del traslado">{g.fecha_traslado}</Celda>
        <Celda etiqueta="Motivo de traslado">{t.motivo} — {t.motivo_nombre}{t.motivo_descripcion && <><br /><small>Sustento: {t.motivo_descripcion}</small></>}</Celda>
        <Celda etiqueta="Destinatario">{persona(t.destinatario)}</Celda>
        <Celda etiqueta="Punto de partida">{lugar(t.partida)}</Celda><Celda etiqueta="Punto de llegada">{lugar(t.llegada, llegada)}</Celda>
        {t.comprador && <Celda etiqueta="Comprador">{persona(t.comprador)}</Celda>}
      </dl></section>
    <section aria-labelledby="guia-transporte"><h4 id="guia-transporte">Datos del transporte</h4>
      <dl className="guia-rejilla">
        <Celda etiqueta="Modalidad de transporte">{t.modalidad} — {t.modalidad_nombre}</Celda>
        <Celda etiqueta="Peso bruto total">{t.peso_bruto} {t.unidad_peso}{peso?.fuente === 'PRODUCTOS' ? ' · calculado desde los productos' : peso?.confirmado_por_id ? ' · declarado y confirmado' : ''}</Celda>
        {t.transportista && <Celda etiqueta="Transportista">{t.transportista.razon_social} · RUC {t.transportista.ruc}</Celda>}
        {t.vehiculo_placa && <Celda etiqueta="Vehículo (placa)">{t.vehiculo_placa}</Celda>}
        {t.conductor && <Celda etiqueta="Conductor">{t.conductor.nombre} · licencia {t.conductor.licencia}</Celda>}
        {t.vehiculo_m1_l && <Celda etiqueta="Vehículo M1 o L">Sí: no se consignan vehículo ni conductor</Celda>}
      </dl></section>
    <section aria-labelledby="guia-bienes"><h4 id="guia-bienes">Detalle de bienes ({g.materiales_detalle.length})</h4>
      <div className="erp-table-scroll guia-tabla" role="region" aria-labelledby="guia-bienes" tabIndex={0}>
        <table><thead><tr><th scope="col" className="n">N.º</th><th scope="col">Código</th><th scope="col">Descripción</th><th scope="col">Unidad</th><th scope="col" className="n">Cantidad</th></tr></thead>
          <tbody>{g.materiales_detalle.map((m, i) => <tr key={m.producto_id}><td className="n">{i + 1}</td><td>{m.codigo}</td><td>{m.descripcion}</td><td>{m.unidad}</td><td className="n">{m.cantidad}</td></tr>)}</tbody></table>
      </div></section>
    <section aria-labelledby="guia-obs"><h4 id="guia-obs">Observaciones</h4><p>{g.observacion || 'Sin observaciones.'}</p></section>
    <footer className="guia-aviso" role="note"><strong>Documento de ensayo.</strong> Generado por el simulador local de Kardex sin contacto con SUNAT: no se envía a SUNAT, no tiene validez tributaria,
      no autoriza un traslado real y no puede convertirse en una guía oficial.</footer>
  </article>;
}
