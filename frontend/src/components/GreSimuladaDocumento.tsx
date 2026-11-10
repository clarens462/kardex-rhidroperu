import { CLASIFICACION_TEXTO } from '../api/greSimulada';
import type { ClasificacionUbicacion, PuntoSimulado, VistaGreSimulada } from '../api/greSimulada';
import './GreSimuladaDocumento.css';

/** UAT-008: la GRE simulada presentada como guía, con la misma distribución que su PDF (gre_simulada_pdf._generar_v2): cabecera con el emisor y
 *  el recuadro del documento, fechas y puntos, destinatario y transporte, bienes, observaciones, pie con motivo y totales, y el aviso de ensayo
 *  donde una guía real lleva el QR. Solo muestra lo que devuelve el servidor; nunca es oficial. */
const LEYENDAS = ['DOCUMENTO SIMULADO — SIN VALIDEZ TRIBUTARIA', 'No emitido por SUNAT', 'No autoriza traslado real'];
const DOCUMENTO: Record<string, string> = { '1': 'DNI', '4': 'Carné de extranjería', '6': 'RUC', '7': 'Pasaporte' };
type Persona = { tipo_documento?: string; documento?: string; nombre: string } | null | undefined;
type Llegada = { clasificacion?: ClasificacionUbicacion | null; punto_recepcion?: string | null };
const tipoDoc = (p: Persona) => (p?.tipo_documento && DOCUMENTO[p.tipo_documento]) || 'Documento';

function lugar(p: PuntoSimulado | null, extra?: Llegada) {
  if (!p) return <>No aplica en este motivo</>;
  const zona = p.lugar ? [p.lugar.departamento, p.lugar.provincia, p.lugar.distrito].filter(Boolean).join(' - ') : '';
  return <>{p.direccion}<small>{zona ? ` · ${zona}` : ''} · ubigeo {p.ubigeo}{p.establecimiento ? ` · código de establecimiento ${p.establecimiento}` : ''}</small>
    {extra?.clasificacion && <small className="guia-clase"> · {CLASIFICACION_TEXTO[extra.clasificacion]}</small>}
    {extra?.punto_recepcion && <small> · Recepción: {extra.punto_recepcion}</small>}</>;
}
const Linea = ({ etiqueta, children }: { etiqueta: string; children: React.ReactNode }) =>
  <div className="guia-linea"><dt>{etiqueta}</dt><dd>{children}</dd></div>;
const Fila = ({ etiqueta, children }: { etiqueta: string; children: React.ReactNode }) => <tr><th scope="row">{etiqueta}</th><td>{children}</td></tr>;
const Caja = ({ titulo, children }: { titulo: string; children: React.ReactNode }) =>
  <table className="guia-caja-datos"><caption>{titulo}</caption><tbody>{children}</tbody></table>;
const Personas = ({ titulo, p }: { titulo: string; p: Persona }) =>
  <Caja titulo={titulo}><Fila etiqueta="Razón social o nombre">{p?.nombre ?? '—'}</Fila><Fila etiqueta={tipoDoc(p)}>{p?.documento ?? '—'}</Fila></Caja>;

export function GreSimuladaDocumento({ g }: { g: VistaGreSimulada }) {
  const t = g.traslado, r = g.remitente, campos = t.origen_datos?.campos ?? {}, llegada = campos.llegada as Llegada | undefined;
  const peso = campos.peso as { fuente?: string; confirmado_por_id?: number } | undefined, c = t.conductor;
  const numero = g.numero ?? (g.numero_previsto ? `N.º previsto ${g.numero_previsto}` : 'N.º se asigna al emitir');
  return <article className="guia-doc" aria-label={`Guía simulada ${g.numero ?? 'en vista previa'}`}>
    <div className="guia-marca" aria-hidden="true"><span>SIMULACIÓN · SIN VALIDEZ</span></div>
    <p className="guia-banda" role="note"><strong>{LEYENDAS[0]}</strong> <span>{LEYENDAS.slice(1).join(' · ')}</span></p>
    <header className="guia-cab">
      <div className="guia-emisor"><strong>{r.razon_social ?? r.nombre}</strong><span>RUC {r.ruc} · emisor de la instancia de ensayo</span>
        <span>Almacén de origen: {g.almacen_codigo ?? '—'}</span><span>Proyecto: {g.proyecto_nombre ?? '—'}</span></div>
      <div className="guia-caja"><span className="guia-ruc">R.U.C. {r.ruc}</span><strong>GUÍA DE REMISIÓN REMITENTE</strong><span className="guia-ensayo">ENSAYO · SIMULADA</span>
        <span className="guia-numero">{numero}</span>{g.numero == null ? <small>Se confirma al emitir</small> : <small>{g.estado_texto}</small>}</div>
    </header>
    <dl className="guia-lineas">
      <div className="guia-fechas"><Linea etiqueta="Fecha de emisión">{g.fecha_emision}</Linea><Linea etiqueta="Fecha de inicio del traslado">{g.fecha_traslado}</Linea></div>
      <Linea etiqueta="Punto de partida">{lugar(t.partida)}</Linea>
      <Linea etiqueta="Punto de llegada">{lugar(t.llegada, llegada)}</Linea>
    </dl>
    <div className="guia-partes">
      <div className="guia-columna">
        <Personas titulo="Destinatario" p={t.destinatario} />
        {t.comprador && <Personas titulo="Comprador" p={t.comprador} />}
        {t.proveedor && <Personas titulo="Proveedor" p={t.proveedor} />}
        <Caja titulo="Empresa de transportes">{t.transportista
          ? <><Fila etiqueta="Razón social">{t.transportista.razon_social}</Fila><Fila etiqueta="RUC">{t.transportista.ruc}</Fila></>
          : <Fila etiqueta="Razón social">No aplica: transporte privado</Fila>}</Caja>
      </div>
      <Caja titulo="Unidad de transporte y conductor">
        {t.vehiculo_m1_l ? <Fila etiqueta="Vehículo M1 o L">Sí: no se consignan vehículo ni conductor</Fila>
          : t.transportista && !t.vehiculo_placa ? <Fila etiqueta="Vehículo y conductor">Los registra el transportista</Fila>
          : <><Fila etiqueta="Placa del vehículo">{t.vehiculo_placa ?? '—'}</Fila><Fila etiqueta="Conductor">{c?.nombre ?? '—'}</Fila>
            <Fila etiqueta={tipoDoc(c)}>{c?.documento ?? '—'}</Fila><Fila etiqueta="Licencia de conducir">{c?.licencia ?? '—'}</Fila></>}
      </Caja>
    </div>
    <dl className="guia-lineas guia-relacionado"><Linea etiqueta="Referencia interna">Entrega del almacén {g.almacen_codigo ?? '—'} al proyecto {g.proyecto_nombre ?? '—'}</Linea></dl>
    <div className="erp-table-scroll guia-tabla" role="region" aria-label={`Detalle de bienes (${g.materiales_detalle.length})`} tabIndex={0}>
      <table><thead><tr><th scope="col" className="n">N.º</th><th scope="col">Código</th><th scope="col">Descripción</th><th scope="col" className="n">Cantidad</th><th scope="col">U.M.</th></tr></thead>
        <tbody>{g.materiales_detalle.map((m, i) => <tr key={m.producto_id}><td className="n">{i + 1}</td><td>{m.codigo}</td><td>{m.descripcion}</td><td className="n">{m.cantidad}</td><td>{m.unidad}</td></tr>)}</tbody></table>
    </div>
    <p className="guia-obs"><strong>Observaciones:</strong> {g.observacion || 'Sin observaciones.'}</p>
    <div className="guia-pie">
      <div className="guia-motivo"><span className="guia-rotulo">Motivo del traslado</span><span>{t.motivo} — {t.motivo_nombre}</span>
        {t.motivo_descripcion && <small>Sustento: {t.motivo_descripcion}</small>}</div>
      <dl className="guia-totales">
        <div><dt>Peso bruto total</dt><dd>{t.peso_bruto} {t.unidad_peso}{peso?.fuente === 'PRODUCTOS' ? <small> · calculado desde los productos</small> : peso?.confirmado_por_id ? <small> · declarado y confirmado</small> : null}</dd></div>
        <div><dt>N.º de ítems</dt><dd>{g.materiales_detalle.length}</dd></div>
        <div><dt>Modalidad de traslado</dt><dd>{t.modalidad} — {t.modalidad_nombre}</dd></div>
      </dl>
    </div>
    <footer className="guia-aviso" role="note"><strong>Representación de ensayo.</strong> Generada por el simulador local de Kardex sin contacto con SUNAT: sin QR, sin hash, sin firma digital
      ni CDR. No se envía a SUNAT, no tiene validez tributaria, no autoriza un traslado real y no puede convertirse en una guía oficial.</footer>
  </article>;
}
