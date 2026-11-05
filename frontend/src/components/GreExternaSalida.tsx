import type { GreExternaParaSalida } from '../api/entregas';

const fechaHora = (valor: string | null) => valor ? new Date(valor).toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'short' }) : '—';

interface Props {
  disponibles: GreExternaParaSalida[];
  elegida: GreExternaParaSalida | null;
  soloLectura: boolean;
  deshabilitado: boolean;
  onElegir: (gre: GreExternaParaSalida) => void;
  onQuitar: () => void;
}

// La salida la confirma la misma operación de entregas; aquí solo se elige y se muestra el documento.
export function GreExternaSalida({ disponibles, elegida, soloLectura, deshabilitado, onElegir, onQuitar }: Props) {
  if (elegida) return <div className="sc stk">
    <h3>GRE emitida en SUNAT</h3>
    <dl className="dl">
      <dt>GRE</dt><dd>{elegida.numero}</dd>
      <dt>RUC emisor</dt><dd>{elegida.ruc_emisor}</dd>
      <dt>Traslado</dt><dd>{elegida.fecha_traslado}</dd>
      <dt>Estado</dt><dd><span className="st si">Verificada manualmente</span></dd>
      <dt>Verificó</dt><dd>{elegida.verificado_por_nombre ?? '—'}</dd>
      <dt>Cuándo</dt><dd>{fechaHora(elegida.verificado_en)}</dd>
    </dl>
    <div className="msg mi" role="note"><p><b>Salida de ensayo.</b> Verificación humana: no equivale a una CDR y no autoriza un despacho real.</p></div>
    {!soloLectura && <button type="button" className="btn" disabled={deshabilitado} onClick={onQuitar}>Quitar esta GRE</button>}
  </div>;
  if (soloLectura) return null;
  if (!disponibles.length) return null;
  if (!disponibles[0].salida_ensayo_disponible) return <div className="sc"><h3>GRE emitida en SUNAT</h3><div className="msg mi" role="note"><p>Tienes {disponibles.length === 1 ? 'una GRE verificada' : `${disponibles.length} GRE verificadas`}, pero aún no autoriza{disponibles.length === 1 ? '' : 'n'} la salida: requiere validación del responsable tributario.</p></div></div>;
  return <div className="sc stk">
    <h3>GRE emitida en SUNAT</h3>
    <div className="f"><label htmlFor="gre-externa">Salir con una GRE verificada</label>
      <select id="gre-externa" className="in" disabled={deshabilitado} value="" onChange={e => { const gre = disponibles.find(g => g.id === Number(e.target.value)); if (gre) onElegir(gre); }}>
        <option value="">Elige una GRE</option>
        {disponibles.map(g => <option key={g.id} value={g.id}>{g.numero}, traslado {g.fecha_traslado}</option>)}
      </select>
    </div>
    <p style={{ color: 'var(--txt2)' }}>Trae su proyecto, fecha y materiales. Solo en ensayo.</p>
  </div>;
}
