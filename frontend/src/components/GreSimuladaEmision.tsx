import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { mensajeApi } from '../api/client';
import { AVISO_ENSAYO, autocompletarGreSimulada, contextoGreSimulada, emitirGreSimulada, registrarConductorMaestro, registrarVehiculoMaestro, ubigeoInei, vistaPreviaGreSimulada } from '../api/greSimulada';
import type { Autocompletado, CampoMatriz, ClaseCampo, ContextoGreSimulada, FuenteDato, GreSimulada, LugarInei, VistaGreSimulada } from '../api/greSimulada';
import { CLASIFICACION_TEXTO } from '../api/greSimulada';
import { GreSimuladaDocumento } from './GreSimuladaDocumento';
import { ErpField, ErpFormActions } from './erp/ErpForm';
import { ErpTaskDialog } from './erp/ErpTaskDialog';
import type { DatosEntregaSimulada } from './GreSimuladaPanel';

/** UAT-005: «Emitir GRE simulada» con los datos que Kardex ya conoce. Precarga desde los maestros, muestra solo lo que el motivo y la modalidad
 *  exigen (matriz del servidor) y marca el origen de cada dato. Al emitir, el servidor relee cada maestro: la pantalla no decide el origen. */
const clave = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}-sim`;
const DOCUMENTOS = [['6', 'RUC'], ['1', 'DNI'], ['4', 'Carnet de extranjería'], ['7', 'Pasaporte']];
const MANUAL = 'MANUAL';
const igual = (a?: string | null, b?: string | null) => (a ?? '').split(/\s+/).join(' ').trim() === (b ?? '').split(/\s+/).join(' ').trim();
const id = (ref: string) => /^\d+$/.test(ref) ? Number(ref) : null;

const VACIO = { empresa_id: '', motivo: '', motivo_descripcion: '', partida_ref: '', partida_ubigeo: '', partida_direccion: '', partida_est: '',
  llegada_ref: '', llegada_ubigeo: '', llegada_direccion: '', llegada_est: '', dest_tipo: '6', dest_numero: '', dest_nombre: '', comp_tipo: '6', comp_numero: '', comp_nombre: '',
  modalidad: '', m1l: false, vehiculo_ref: '', placa: '', conductor_ref: '', cond_tipo: '1', cond_numero: '', cond_nombres: '', cond_apellidos: '', licencia: '',
  transportista_ref: '', transp_ruc: '', transp_nombre: '', peso_modo: 'MANUAL' as 'PRODUCTOS' | 'MANUAL', peso: '', unidad_peso: 'KGM', peso_confirmado: false, observacion: '' };
type Form = typeof VACIO;
type Grupo = 'partida' | 'partida_est' | 'llegada' | 'llegada_est' | 'destinatario' | 'vehiculo' | 'conductor' | 'transportista';
const NOMBRE_GRUPO: Record<Grupo, string> = { partida: 'la dirección de partida', partida_est: 'el establecimiento de partida', llegada: 'la dirección de llegada', llegada_est: 'el establecimiento de llegada',
  destinatario: 'el destinatario', vehiculo: 'la placa', conductor: 'los datos del conductor', transportista: 'los datos del transportista' };
const CLASE_TEXTO: Record<ClaseCampo, string> = { OBLIGATORIO: 'Obligatorio', OPCIONAL: 'Opcional', NO_APLICA: 'No aplica' };
const RUTAS: Record<string, string> = { '/maestros/almacenes': 'Maestros → Almacenes', '/maestros/proyectos': 'Maestros → Proyectos', '/maestros/productos': 'Maestros → Productos',
  '/maestros/transporte': 'Maestros → Transporte', '/maestros/proveedores': 'Maestros → Proveedores' };

function Origen({ fuente, auto }: { fuente: FuenteDato; auto: Autocompletado | null }) {
  return <span className={`sim-origen sim-origen-${fuente === 'MANUAL' ? 'manual' : 'maestro'}`}>{auto?.fuentes[fuente] ?? fuente}</span>;
}
function Falta({ que, ruta, puede }: { que: string; ruta: string; puede: boolean }) {
  return <p className="sim-falta" role="note">Falta en el maestro: {que}.{' '}
    {puede ? <a href={ruta} target="_blank" rel="noopener">Configurar en {RUTAS[ruta]} (otra pestaña)</a> : 'Pide a quien administra ese maestro que lo complete.'} Mientras tanto puedes escribirlo aquí.</p>;
}
/** Campo con el origen del dato visible junto a él (Desde almacén, Desde proyecto… o Ingresado manualmente). */
function Campo({ origen, label, required, hint, children }: { origen?: ReactNode; label: string; required?: boolean; hint?: string; children: ReactNode }) {
  return <div className="sim-campo"><ErpField label={label} required={required} hint={hint}>{children}</ErpField>{origen}</div>;
}
function Seccion({ titulo, children }: { titulo: string; children: ReactNode }) {
  return <section className="sim-seccion" aria-label={titulo}><h3>{titulo}</h3><div className="sim-grid">{children}</div></section>;
}

export function EmitirGreSimuladaDialog({ datos, onClose, onEmitida }: { datos: DatosEntregaSimulada; onClose: () => void; onEmitida: (g: GreSimulada) => void }) {
  const [ctx, setCtx] = useState<ContextoGreSimulada | null>(null), [auto, setAuto] = useState<Autocompletado | null>(null);
  const [f, setF] = useState<Form>({ ...VACIO, observacion: datos.observacion ?? '' });
  const [lugares, setLugares] = useState<Record<string, LugarInei | null>>({});
  const [vista, setVista] = useState<'datos' | 'resumen'>('datos');
  const [previa, setPrevia] = useState<VistaGreSimulada | null>(null);
  const [pendiente, setPendiente] = useState<{ texto: string; reemplazar: () => void; conservar: () => void } | null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [aviso, setAviso] = useState(''), [dirty, setDirty] = useState(false);
  const claveEmision = useRef(clave());
  const errorRef = useRef<HTMLDivElement>(null), resumenRef = useRef<HTMLHeadingElement>(null), pendienteRef = useRef<HTMLDivElement>(null);
  const lineas = datos.detalles.map(d => ({ producto_id: d.producto_id, cantidad: d.cantidad }));

  const origen = (ref: string, a = auto) => a?.origenes.find(o => String(o.almacen_id) === ref);
  const destino = (ref: string, a = auto) => a?.destinos.find(d => String(d.proyecto_id) === ref);
  const conductor = (ref: string, a = auto) => a?.transporte.conductores.find(c => String(c.id) === ref);
  const vehiculo = (ref: string, a = auto) => a?.transporte.vehiculos.find(v => String(v.id) === ref);
  const transportista = (ref: string, a = auto) => a?.transporte.transportistas.find(t => String(t.id) === ref);
  const vPartida = (ref: string, a = auto) => { const o = origen(ref, a); return { partida_ubigeo: o?.ubigeo ?? '', partida_direccion: o?.direccion ?? '' }; };
  const vLlegada = (ref: string, a = auto) => { const d = destino(ref, a); return { llegada_ubigeo: d?.ubigeo ?? '', llegada_direccion: d?.direccion ?? '' }; };
  const vConductor = (ref: string, a = auto) => { const c = conductor(ref, a); return { cond_tipo: c?.tipo_documento ?? '1', cond_numero: c?.documento ?? '', cond_nombres: c?.nombres ?? '', cond_apellidos: c?.apellidos ?? '', licencia: c?.licencia ?? '' }; };
  const vTransportista = (ref: string, a = auto) => { const t = transportista(ref, a); return { transp_ruc: t?.ruc ?? '', transp_nombre: t?.razon_social ?? '' }; };
  const vDestinatario = (a = auto) => a?.empresa ? { dest_tipo: '6', dest_numero: a.empresa.ruc, dest_nombre: a.empresa.razon_social } : { dest_tipo: '6', dest_numero: '', dest_nombre: '' };

  /** Origen que verá el servidor: igual al maestro elegido, o ingresado manualmente. */
  function fuente(g: Grupo | 'peso', v = f): FuenteDato {
    const o = origen(v.partida_ref), d = destino(v.llegada_ref), c = conductor(v.conductor_ref), ve = vehiculo(v.vehiculo_ref), t = transportista(v.transportista_ref);
    switch (g) {
      case 'partida': return o && igual(v.partida_ubigeo, o.ubigeo) && igual(v.partida_direccion, o.direccion) ? 'ALMACEN' : 'MANUAL';
      case 'partida_est': return o && v.partida_est && v.partida_est === o.establecimiento ? 'ALMACEN' : 'MANUAL';
      case 'llegada': return d && igual(v.llegada_ubigeo, d.ubigeo) && igual(v.llegada_direccion, d.direccion) ? 'PROYECTO' : 'MANUAL';
      case 'llegada_est': return d && v.llegada_est && v.llegada_est === d.establecimiento ? 'PROYECTO' : 'MANUAL';
      case 'destinatario': return auto?.empresa && v.dest_tipo === '6' && v.dest_numero === auto.empresa.ruc && igual(v.dest_nombre, auto.empresa.razon_social) ? 'EMPRESA' : 'MANUAL';
      case 'vehiculo': return ve && v.placa.toUpperCase() === ve.placa ? 'MAESTRO_TRANSPORTE' : 'MANUAL';
      case 'conductor': return c && v.cond_tipo === c.tipo_documento && v.cond_numero === c.documento && igual(v.cond_nombres, c.nombres) && igual(v.cond_apellidos, c.apellidos) && v.licencia.toUpperCase() === c.licencia ? 'MAESTRO_TRANSPORTE' : 'MANUAL';
      case 'transportista': return t && v.transp_ruc === t.ruc && igual(v.transp_nombre, t.razon_social) ? 'PROVEEDOR' : 'MANUAL';
      case 'peso': return v.peso_modo === 'PRODUCTOS' ? 'PRODUCTOS' : 'MANUAL';
    }
  }
  const CAMPOS: Record<Grupo, (keyof Form)[]> = { partida: ['partida_ubigeo', 'partida_direccion'], partida_est: ['partida_est'], llegada: ['llegada_ubigeo', 'llegada_direccion'], llegada_est: ['llegada_est'],
    destinatario: ['dest_numero', 'dest_nombre'], vehiculo: ['placa'], conductor: ['cond_numero', 'cond_nombres', 'cond_apellidos', 'licencia'], transportista: ['transp_ruc', 'transp_nombre'] };
  const editado = (g: Grupo, v = f) => fuente(g, v) === 'MANUAL' && CAMPOS[g].some(k => String(v[k]).trim() !== '');

  async function cargar(inicial: boolean) {
    setError('');
    try {
      const [c, a] = await Promise.all([ctx ? Promise.resolve(ctx) : contextoGreSimulada(), autocompletarGreSimulada(datos.proyecto_id, lineas)]);
      setCtx(c); setAuto(a);
      setF(v => {
        if (!inicial) {  // tras configurar un maestro en otra pestaña: se actualizan solo los datos que el usuario no editó
          const n = { ...v };
          if (!editado('partida', v)) Object.assign(n, vPartida(v.partida_ref, a));
          if (!editado('llegada', v)) Object.assign(n, vLlegada(v.llegada_ref, a));
          if (!editado('partida_est', v)) n.partida_est = origen(v.partida_ref, a)?.establecimiento ?? '';
          if (!editado('llegada_est', v)) n.llegada_est = destino(v.llegada_ref, a)?.establecimiento ?? '';
          if (v.peso_modo === 'PRODUCTOS' || (!v.peso_confirmado && a.peso.calculable)) Object.assign(n, a.peso.calculable ? { peso_modo: 'PRODUCTOS', peso: a.peso.totales[v.unidad_peso as 'KGM'] ?? '' } : { peso_modo: 'MANUAL' });
          return n;
        }
        const principal = a.origenes.find(o => o.principal) ?? a.origenes[0], propio = a.destinos[0];
        return { ...v, empresa_id: a.empresa ? String(a.empresa.id) : c.empresas.length === 1 ? String(c.empresas[0].id) : '',
          partida_ref: principal ? String(principal.almacen_id) : MANUAL, ...vPartida(String(principal?.almacen_id ?? ''), a), partida_est: principal?.establecimiento ?? '',
          llegada_ref: propio ? String(propio.proyecto_id) : MANUAL, ...vLlegada(String(propio?.proyecto_id ?? ''), a), llegada_est: propio?.establecimiento ?? '',
          peso_modo: a.peso.calculable ? 'PRODUCTOS' : 'MANUAL', peso: a.peso.calculable ? a.peso.totales.KGM ?? '' : '' };
      });
      if (!inicial) setAviso('Datos de los maestros actualizados. Se conservaron los que editaste.');
    } catch (e) { setError(mensajeApi(e)); }
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps -- una carga inicial por apertura
  useEffect(() => { void cargar(true); }, []);
  const pendientes = [f.partida_ubigeo, f.llegada_ubigeo].filter(c => /^[0-9]{6}$/.test(c) && !(c in lugares));
  useEffect(() => {
    for (const c of pendientes) void ubigeoInei(c).then(l => setLugares(x => ({ ...x, [c]: l }))).catch(() => setLugares(x => ({ ...x, [c]: null })));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- solo códigos nuevos
  }, [pendientes.join()]);
  useEffect(() => { if (error) errorRef.current?.focus(); }, [error]);
  useEffect(() => { if (pendiente) pendienteRef.current?.focus(); }, [pendiente]);
  useEffect(() => { if (vista === 'resumen') resumenRef.current?.focus(); }, [vista]);

  const motivo = ctx?.catalogo.motivos.find(m => m.codigo === f.motivo);
  const matriz = auto && f.motivo ? auto.matrices[`${f.motivo}|${f.modalidad || '02'}|${f.m1l ? 1 : 0}`] : null;
  const clase = (c: CampoMatriz): ClaseCampo | null => matriz?.[c] ?? null;
  const set = (cambio: Partial<Form>) => { setF(v => ({ ...v, ...cambio })); setDirty(true); setAviso(''); claveEmision.current = clave(); };
  /** Cambiar un dato del que dependen otros: actualiza solo los dependientes y pregunta antes de perder lo que el usuario editó. */
  function dependiente(grupos: Grupo[], cambio: Partial<Form>, valores: Partial<Form>, que: string) {
    const tocados = grupos.filter(g => editado(g) && CAMPOS[g].some(k => k in valores && String(valores[k] ?? '') !== String(f[k])));
    if (!tocados.length) { set({ ...cambio, ...valores }); return; }
    setPendiente({ texto: `Al cambiar ${que} se reemplazaría ${tocados.map(g => NOMBRE_GRUPO[g]).join(' y ')} que editaste.`,
      reemplazar: () => { set({ ...cambio, ...valores }); setPendiente(null); }, conservar: () => { set(cambio); setPendiente(null); } });
  }
  const elegirMotivo = (codigo: string) => {
    const m = ctx?.catalogo.motivos.find(x => x.codigo === codigo), cambio: Partial<Form> = { motivo: codigo };
    if (m?.destinatario === 'DISTINTO' && fuente('destinatario') === 'EMPRESA') Object.assign(cambio, { dest_numero: '', dest_nombre: '' });
    if (m?.destinatario !== 'DISTINTO' && !f.dest_numero && !f.dest_nombre) Object.assign(cambio, vDestinatario());
    if (m?.establecimientos) {
      if (!f.partida_est) cambio.partida_est = origen(f.partida_ref)?.establecimiento ?? '';
      if (!f.llegada_est) cambio.llegada_est = destino(f.llegada_ref)?.establecimiento ?? '';
    }
    set(cambio);
  };
  const elegirVehiculo = (ref: string) => {
    const v = vehiculo(ref), cambio: Partial<Form> = { vehiculo_ref: ref, placa: v?.placa ?? (ref === MANUAL ? f.placa : '') };
    const habitual = v?.conductor_habitual_id ? String(v.conductor_habitual_id) : '';
    if (habitual && !f.conductor_ref && !editado('conductor')) Object.assign(cambio, { conductor_ref: habitual, ...vConductor(habitual) });
    if (ref !== MANUAL && editado('vehiculo')) dependiente(['vehiculo'], { vehiculo_ref: ref }, { placa: v?.placa ?? '' }, 'el vehículo'); else set(cambio);
  };
  const pista = (c: string) => !c ? 'Seis dígitos del directorio INEI.' : !/^[0-9]{6}$/.test(c) ? 'Seis dígitos, con ceros iniciales.' : !(c in lugares) ? 'Buscando en el directorio INEI…'
    : lugares[c] ? `${lugares[c]!.distrito}, ${lugares[c]!.provincia}, ${lugares[c]!.departamento}` : 'No existe en el directorio INEI vigente.';

  async function guardarConductor() {
    setBusy(true); setError('');
    try {
      const c = await registrarConductorMaestro({ tipo_documento: f.cond_tipo, numero_documento: f.cond_numero.trim(), nombres: f.cond_nombres.trim(), apellidos: f.cond_apellidos.trim(), licencia: f.licencia.trim().toUpperCase() });
      setAuto(a => a && { ...a, transporte: { ...a.transporte, conductores: [...a.transporte.conductores, c] } }); set({ conductor_ref: String(c.id) }); setAviso(`Conductor ${c.nombre} guardado en el maestro de transporte.`);
    } catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }
  async function guardarVehiculo() {
    setBusy(true); setError('');
    try {
      const v = await registrarVehiculoMaestro({ placa: f.placa.trim().toUpperCase(), descripcion: null, conductor_habitual_id: id(f.conductor_ref) });
      setAuto(a => a && { ...a, transporte: { ...a.transporte, vehiculos: [...a.transporte.vehiculos, v] } }); set({ vehiculo_ref: String(v.id) }); setAviso(`Vehículo ${v.placa} guardado en el maestro de transporte.`);
    } catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }

  function carga() {
    const pide = (c: CampoMatriz) => clase(c) === 'OBLIGATORIO';
    const punto = (ubigeo: string, direccion: string, est: string, obligatorio: boolean) => ({ ubigeo, direccion: direccion.trim(), establecimiento: obligatorio && est ? est : null });
    const traslado: Record<string, unknown> = { motivo: f.motivo, motivo_descripcion: pide('motivo_descripcion') ? f.motivo_descripcion.trim() : null, modalidad: f.modalidad,
      destinatario: { tipo_documento: f.dest_tipo, documento: f.dest_numero.trim(), nombre: f.dest_nombre.trim() },
      partida: punto(f.partida_ubigeo, f.partida_direccion, f.partida_est, pide('partida_establecimiento')),
      llegada: clase('llegada') === 'NO_APLICA' ? null : punto(f.llegada_ubigeo, f.llegada_direccion, f.llegada_est, pide('llegada_establecimiento')),
      peso_bruto: f.peso, unidad_peso: f.unidad_peso, vehiculo_m1_l: f.m1l };
    if (pide('comprador') || (clase('comprador') === 'OPCIONAL' && f.comp_numero.trim() !== '')) traslado.comprador = { tipo_documento: f.comp_tipo, documento: f.comp_numero.trim(), nombre: f.comp_nombre.trim() };
    const conTransportista = pide('transportista') || (clase('transportista') === 'OPCIONAL' && f.transp_ruc.trim() !== '');
    if (conTransportista) traslado.transportista = { ruc: f.transp_ruc.trim(), razon_social: f.transp_nombre.trim() };
    if (pide('vehiculo')) {
      traslado.vehiculo = { placa: f.placa.trim().toUpperCase() };
      traslado.conductor = { tipo_documento: f.cond_tipo, documento: f.cond_numero.trim(), nombre: `${f.cond_nombres.trim()} ${f.cond_apellidos.trim()}`.trim(), licencia: f.licencia.trim().toUpperCase() };
    }
    const maestros = { partida_almacen_id: id(f.partida_ref), llegada_proyecto_id: clase('llegada') === 'NO_APLICA' ? null : id(f.llegada_ref),
      vehiculo_id: pide('vehiculo') ? id(f.vehiculo_ref) : null, conductor_id: pide('conductor') ? id(f.conductor_ref) : null,
      transportista_id: conTransportista ? id(f.transportista_ref) : null, peso: f.peso_modo, peso_confirmado: f.peso_modo === 'MANUAL' && f.peso_confirmado };
    return { clave_idempotencia: claveEmision.current, empresa_id: Number(f.empresa_id), proyecto_id: datos.proyecto_id, fecha_traslado: datos.fecha,
      observacion: f.observacion.trim() || null, detalles: lineas, traslado, maestros };
  }
  async function emitir() {
    setBusy(true); setError('');
    try { onEmitida(await emitirGreSimulada(carga())); } catch (e) { setError(mensajeApi(e)); setVista('datos'); } finally { setBusy(false); }
  }
  async function revisar(form: HTMLFormElement) {
    if (!matriz || !f.modalidad) { setError('Elige el motivo y la modalidad de transporte.'); return; }
    if (f.peso_modo === 'MANUAL' && !f.peso_confirmado) { setError('Confirma el peso bruto declarado: no proviene del maestro de productos.'); return; }
    if (destinoNoPropio && motivo?.establecimientos) { setError(`El motivo ${f.motivo} solo corresponde entre establecimientos de la misma empresa y «${d?.nombre}» es ${CLASIFICACION_TEXTO[d!.clasificacion!].toLowerCase()}. Elige un motivo compatible.`); return; }
    if (!form.reportValidity()) return;
    // UAT-008: el servidor arma la guía con las mismas comprobaciones que la emisión, sin guardar nada. Lo que se ve es lo que se emitirá.
    setBusy(true); setError('');
    try { setPrevia(await vistaPreviaGreSimulada(carga())); setVista('resumen'); } catch (e) { setError(mensajeApi(e)); } finally { setBusy(false); }
  }

  const empresa = ctx?.empresas.find(e => String(e.id) === f.empresa_id);
  const o = origen(f.partida_ref), d = destino(f.llegada_ref), conf = auto?.configurar;
  const t = auto?.transporte, peso = auto?.peso;
  const fuenteEmpresa: FuenteDato = auto?.empresa && String(auto.empresa.id) === f.empresa_id ? (auto.empresa.fuente === 'PROYECTO' ? 'PROYECTO' : 'EMPRESA') : 'MANUAL';
  const habitual = vehiculo(f.vehiculo_ref)?.conductor_habitual_id;
  const opcionesOrigen = auto?.origenes.map(x => <option key={x.almacen_id} value={x.almacen_id}>{x.codigo} · {x.nombre}{x.principal ? ' (sale el stock)' : ''}{x.faltantes.length ? ' — falta dirección' : ''}</option>);
  const opcionesDestino = auto?.destinos.map(x => <option key={x.proyecto_id} value={x.proyecto_id}>{x.nombre}{x.heredada_de ? ` (dirección de ${x.heredada_de})` : ''}{x.faltantes.length ? ' — falta dirección' : ''}</option>);
  const noConsigna = 'No se consigna (solo lo exige el motivo 04)';
  const destinoNoPropio = !!d?.clasificacion && d.clasificacion !== 'ESTABLECIMIENTO_PROPIO';

  type Fila = [string, string, FuenteDato | null, ClaseCampo | null];
  const resumen: Fila[] = !matriz ? [] : [
    ['Empresa emisora', empresa ? `${empresa.razon_social ?? empresa.nombre} · RUC ${empresa.ruc}` : '—', fuenteEmpresa, 'OBLIGATORIO'],
    ['Motivo', `${f.motivo} · ${motivo?.descripcion ?? ''}${clase('motivo_descripcion') === 'OBLIGATORIO' ? ` — ${f.motivo_descripcion.trim()}` : ''}`, null, 'OBLIGATORIO'],
    ['Fecha de inicio del traslado', datos.fecha, 'ENTREGA', 'OBLIGATORIO'],
    ['Partida', `${f.partida_ubigeo} · ${f.partida_direccion.trim()}`, fuente('partida'), 'OBLIGATORIO'],
    ['Establecimiento de partida', clase('partida_establecimiento') === 'OBLIGATORIO' ? f.partida_est : noConsigna, clase('partida_establecimiento') === 'OBLIGATORIO' ? fuente('partida_est') : null, clase('partida_establecimiento')],
    ['Llegada', clase('llegada') === 'NO_APLICA' ? 'No aplica en este motivo' : `${f.llegada_ubigeo} · ${f.llegada_direccion.trim()}`, clase('llegada') === 'NO_APLICA' ? null : fuente('llegada'), clase('llegada')],
    ['Establecimiento de llegada', clase('llegada_establecimiento') === 'OBLIGATORIO' ? f.llegada_est : clase('llegada_establecimiento') === 'NO_APLICA' ? 'No aplica' : noConsigna,
      clase('llegada_establecimiento') === 'OBLIGATORIO' ? fuente('llegada_est') : null, clase('llegada_establecimiento')],
    ['Destinatario', `${f.dest_nombre.trim()} · ${DOCUMENTOS.find(x => x[0] === f.dest_tipo)?.[1]} ${f.dest_numero}`, fuente('destinatario'), 'OBLIGATORIO'],
    ...(clase('comprador') === 'OBLIGATORIO' || (clase('comprador') === 'OPCIONAL' && f.comp_numero) ? [['Comprador', `${f.comp_nombre.trim()} · ${f.comp_numero}`, 'MANUAL', clase('comprador')] as Fila] : []),
    ['Modalidad', `${f.modalidad} · ${ctx?.modalidades.find(m => m.codigo === f.modalidad)?.nombre ?? ''}${f.m1l ? ' · vehículo M1 o L' : ''}`, null, 'OBLIGATORIO'],
    ...(clase('transportista') === 'OBLIGATORIO' || (clase('transportista') === 'OPCIONAL' && f.transp_ruc) ? [['Transportista', `${f.transp_nombre.trim()} · RUC ${f.transp_ruc}`, fuente('transportista'), clase('transportista')] as Fila] : []),
    ...(clase('vehiculo') === 'OBLIGATORIO' ? [['Vehículo', f.placa.toUpperCase(), fuente('vehiculo'), 'OBLIGATORIO'] as Fila,
      ['Conductor', `${f.cond_nombres.trim()} ${f.cond_apellidos.trim()} · doc. ${f.cond_numero} · licencia ${f.licencia.toUpperCase()}`, fuente('conductor'), 'OBLIGATORIO'] as Fila]
      : [['Vehículo y conductor', f.modalidad === '01' ? 'Los informa el transportista' : 'No se consignan (vehículo M1 o L)', null, 'NO_APLICA'] as Fila]),
    ['Peso bruto total', `${f.peso} ${f.unidad_peso}${f.peso_modo === 'MANUAL' ? ' · declarado y confirmado' : ''}`, fuente('peso'), 'OBLIGATORIO'],
  ];

  return <ErpTaskDialog wide title="Emitir GRE simulada" description="Ensayo local: no se envía a SUNAT, no tiene validez tributaria y no autoriza un traslado real." busy={busy} dirty={dirty} onClose={onClose}
    discardDescription="Los datos del traslado se descartarán. No se generó ninguna GRE simulada.">
    <form className="sim-form" onSubmit={e => { e.preventDefault(); if (vista === 'datos') void revisar(e.currentTarget); else void emitir(); }}>
      <div className="msg mi sim-banda" role="note"><p><b>Simulación de ensayo.</b> {AVISO_ENSAYO} Numeración ficticia: {ctx?.numeracion ?? 'ENSAYO-SIM-NNNNNN'}.</p></div>
      {error && <div ref={errorRef} tabIndex={-1} className="msg me" role="alert"><p><b>No se generó la GRE simulada.</b> {error}</p></div>}
      {aviso && <div className="msg mo" role="status"><p>{aviso}</p></div>}
      <ol className="sim-etapas" aria-label="Etapas de la emisión"><li className={vista === 'datos' ? 'actual' : 'hecho'}>Datos del traslado</li><li className={vista === 'resumen' ? 'actual' : ''}>Revisar resumen</li><li>Emitir GRE simulada</li></ol>
      {!auto ? <p role="status">{error ? 'No se pudieron cargar los datos de los maestros.' : 'Cargando los datos que Kardex ya conoce…'}</p> : vista === 'resumen' ? <section aria-labelledby="sim-resumen" className="sim-seccion">
        <h3 id="sim-resumen" ref={resumenRef} tabIndex={-1}>Revisa antes de emitir</h3>
        <p className="sim-nota">Así saldrá la guía simulada, con la misma estructura de su PDF. Si algo no es correcto, usa «Volver a editar».</p>
        {previa && <GreSimuladaDocumento g={previa} />}
        <details className="sim-origenes"><summary>Origen de cada dato y campos que exige el motivo</summary>
          <dl className="sim-resumen">{resumen.map(([k, v, fu, cl]) => <div key={k}><dt>{k}{cl && cl !== 'OBLIGATORIO' && <small> · {CLASE_TEXTO[cl]}</small>}</dt><dd>{v || '—'}{fu && <> <Origen fuente={fu} auto={auto} /></>}</dd></div>)}</dl></details>
        <p className="sim-nota">El stock saldrá del almacén {auto.almacen_stock?.codigo ?? 'principal'} solo al confirmar la salida, después de la respuesta y la aprobación del ensayo. Al emitir, Kardex vuelve a comprobar cada dato contra los maestros.</p>
      </section> : <>
        <section aria-labelledby="sim-entrega" className="sim-seccion"><h3 id="sim-entrega">De la entrega</h3>
          <dl className="grd2 kv"><div><dt>Proyecto</dt><dd>{datos.proyecto_nombre}</dd></div><div><dt>Inicio del traslado</dt><dd>{datos.fecha} <Origen fuente="ENTREGA" auto={auto} /></dd></div>
            <div><dt>Sale el stock de</dt><dd>{auto.almacen_stock ? `${auto.almacen_stock.codigo} · ${auto.almacen_stock.nombre}` : '—'}</dd></div></dl>
          <small>Para cambiar proyecto, fecha o materiales, cierra esta ventana y edita la entrega.</small>
          <button type="button" className="btn sim-recargar" disabled={busy} onClick={() => void cargar(false)}>Actualizar datos de los maestros</button>
        </section>
        {pendiente && <div ref={pendienteRef} tabIndex={-1} className="msg mi sim-pendiente" role="alertdialog" aria-label="Confirmar reemplazo de datos editados"><p>{pendiente.texto}</p>
          <div className="sim-acciones"><button type="button" className="btn btp" onClick={pendiente.reemplazar}>Reemplazar con los datos del maestro</button><button type="button" className="btn" onClick={pendiente.conservar}>Conservar lo que escribí</button></div></div>}
        <fieldset disabled={busy || !!pendiente} className="sim-campos">
          <legend className="sim-oculto">Datos del traslado</legend>
          <Seccion titulo="1. Motivo y modalidad">
            <Campo label="Empresa emisora" required origen={fuenteEmpresa !== 'MANUAL' ? <Origen fuente={fuenteEmpresa} auto={auto} /> : undefined}>
              <select className="erp-select" value={f.empresa_id} onChange={e => set({ empresa_id: e.target.value })}><option value="">Elige la empresa</option>{ctx?.empresas.map(e => <option key={e.id} value={e.id}>{e.razon_social ?? e.nombre} · RUC {e.ruc}</option>)}</select></Campo>
            <ErpField label="Motivo de traslado" required hint={motivo ? (motivo.nota_salida ?? `Catálogo 20 de SUNAT · ${ctx?.catalogo.version}. 08, 09 y 19 no están disponibles.`) : 'El formulario muestra solo los datos que exige el motivo elegido.'}>
              <select className="erp-select" value={f.motivo} onChange={e => elegirMotivo(e.target.value)}><option value="">Elige el motivo</option>{(ctx?.catalogo.motivos ?? []).map(m => <option key={m.codigo} value={m.codigo} disabled={!m.registro || !m.salida}>{m.codigo} · {m.descripcion}{!m.registro ? ' (no disponible)' : !m.salida ? ' (no sustenta salida)' : ''}</option>)}</select></ErpField>
            {clase('motivo_descripcion') === 'OBLIGATORIO' && <ErpField label="Descripción del motivo" required hint="Sustento del traslado (al menos 10 caracteres). No reemplaza al motivo 04 entre establecimientos propios.">
              <input required minLength={10} maxLength={100} value={f.motivo_descripcion} onChange={e => set({ motivo_descripcion: e.target.value })} /></ErpField>}
            <ErpField label="Modalidad de transporte" required><select className="erp-select" value={f.modalidad} onChange={e => set({ modalidad: e.target.value })}><option value="">Elige la modalidad</option>{(ctx?.modalidades ?? []).map(m => <option key={m.codigo} value={m.codigo}>{m.codigo} · {m.nombre}</option>)}</select></ErpField>
            <label className="sim-check"><input type="checkbox" checked={f.m1l} onChange={e => set({ m1l: e.target.checked })} /> El traslado se hace en un vehículo de categoría M1 o L (la guía no lleva vehículo ni conductor)</label>
          </Seccion>
          <Seccion titulo="2. Partida y llegada">
            <Campo label="Punto de partida" required hint={o ? undefined : 'Elige un almacén o escribe otra dirección.'} origen={o ? <Origen fuente={fuente('partida')} auto={auto} /> : undefined}>
              <select className="erp-select" value={f.partida_ref} onChange={e => { const r = e.target.value; dependiente(['partida', 'partida_est'], { partida_ref: r }, r === MANUAL ? {} : { ...vPartida(r), partida_est: origen(r)?.establecimiento ?? '' }, 'el punto de partida'); }}>
                {opcionesOrigen}<option value={MANUAL}>Otra dirección de despacho (escribir)</option></select></Campo>
            {o && !o.principal && <p className="sim-falta" role="note">El stock sale de {auto.almacen_stock?.codigo}; {o.codigo} queda como punto físico de despacho elegido expresamente.</p>}
            {o?.faltantes.length ? <Falta que={`${o.faltantes.join(', ')} de ${o.codigo}`} ruta="/maestros/almacenes" puede={!!conf?.almacenes} /> : null}
            <ErpField label="Ubigeo de partida" required hint={pista(f.partida_ubigeo)}><input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={f.partida_ubigeo} onChange={e => set({ partida_ubigeo: e.target.value.trim() })} /></ErpField>
            <ErpField label="Dirección de partida" required><input required minLength={3} maxLength={500} value={f.partida_direccion} onChange={e => set({ partida_direccion: e.target.value })} /></ErpField>
            {clase('partida_establecimiento') === 'OBLIGATORIO' && <>
              <Campo label="Código de establecimiento de partida" required hint="Código anexo registrado en SUNAT (4 dígitos). El motivo 04 lo exige." origen={f.partida_est ? <Origen fuente={fuente('partida_est')} auto={auto} /> : undefined}>
                <input required inputMode="numeric" pattern="[0-9]{4}" maxLength={4} value={f.partida_est} onChange={e => set({ partida_est: e.target.value.trim() })} /></Campo>
              {o && !o.establecimiento && <Falta que={`código de establecimiento SUNAT de ${o.codigo}`} ruta="/maestros/almacenes" puede={!!conf?.almacenes} />}
            </>}
            {clase('llegada') === 'NO_APLICA' ? <p className="sim-nota">El motivo {f.motivo} no lleva punto de llegada.</p> : <>
              <Campo label="Punto de recepción" required hint={d ? undefined : 'Elige un punto del proyecto o escribe la dirección.'} origen={d ? <Origen fuente={fuente('llegada')} auto={auto} /> : undefined}>
                <select className="erp-select" value={f.llegada_ref} onChange={e => { const r = e.target.value; dependiente(['llegada', 'llegada_est'], { llegada_ref: r }, r === MANUAL ? {} : { ...vLlegada(r), llegada_est: destino(r)?.establecimiento ?? '' }, 'el punto de recepción'); }}>
                  {opcionesDestino}<option value={MANUAL}>Otra dirección de llegada (escribir)</option></select></Campo>
              {d?.faltantes.length ? <Falta que={`${d.faltantes.join(', ')} de «${d.nombre}»`} ruta="/maestros/proyectos" puede={!!conf?.proyectos} /> : null}
              {d && <p className="sim-nota sim-ancho" data-clasificacion={d.clasificacion ?? 'SIN_CLASIFICAR'}>Condición del lugar: <b>{d.clasificacion ? CLASIFICACION_TEXTO[d.clasificacion] : 'sin clasificar en Maestros → Proyectos'}</b>
                {d.punto_recepcion ? ` · Recepción: ${d.punto_recepcion}` : ''}{destinoNoPropio ? ' · No es un establecimiento propio: no lleva código de establecimiento de llegada.' : ''}</p>}
              {destinoNoPropio && motivo?.establecimientos && <p className="msg me sim-ancho" role="alert">El motivo {f.motivo} solo corresponde a traslados entre establecimientos de la misma empresa. «{d!.nombre}» es {CLASIFICACION_TEXTO[d!.clasificacion!].toLowerCase()}: elige un motivo compatible con su sustento.</p>}
              <ErpField label="Ubigeo de llegada" required hint={pista(f.llegada_ubigeo)}><input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={f.llegada_ubigeo} onChange={e => set({ llegada_ubigeo: e.target.value.trim() })} /></ErpField>
              <ErpField label="Dirección de llegada" required><input required minLength={3} maxLength={500} value={f.llegada_direccion} onChange={e => set({ llegada_direccion: e.target.value })} /></ErpField>
              {clase('llegada_establecimiento') === 'OBLIGATORIO' && !destinoNoPropio && <>
                <Campo label="Código de establecimiento de llegada" required hint="Solo si la obra está registrada como establecimiento anexo en SUNAT." origen={f.llegada_est ? <Origen fuente={fuente('llegada_est')} auto={auto} /> : undefined}>
                  <input required inputMode="numeric" pattern="[0-9]{4}" maxLength={4} value={f.llegada_est} onChange={e => set({ llegada_est: e.target.value.trim() })} /></Campo>
                {d && !d.establecimiento && <Falta que={`código de establecimiento de «${d.nombre}» (no se asume que una obra lo sea)`} ruta="/maestros/proyectos" puede={!!conf?.proyectos} />}
              </>}
            </>}
          </Seccion>
          {matriz && <Seccion titulo="3. Destinatario">
            <ErpField label="Tipo de documento del destinatario" required><select className="erp-select" value={f.dest_tipo} onChange={e => set({ dest_tipo: e.target.value })}>{DOCUMENTOS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></ErpField>
            <Campo label="Documento del destinatario" required hint={motivo?.destinatario === 'IGUAL' ? 'Este motivo exige que sea la misma empresa emisora.' : motivo?.destinatario === 'DISTINTO' ? 'Este motivo exige un destinatario distinto de la empresa emisora; Kardex no lo conoce.' : undefined}
              origen={f.dest_numero ? <Origen fuente={fuente('destinatario')} auto={auto} /> : undefined}>
              <input required maxLength={15} value={f.dest_numero} onChange={e => set({ dest_numero: e.target.value.trim() })} /></Campo>
            <ErpField label="Nombre o razón social del destinatario" required><input required maxLength={250} value={f.dest_nombre} onChange={e => set({ dest_nombre: e.target.value })} /></ErpField>
            {auto.empresa && motivo?.destinatario !== 'DISTINTO' && fuente('destinatario') !== 'EMPRESA' && <button type="button" className="btn" onClick={() => set(vDestinatario())}>Usar la empresa emisora como destinatario</button>}
            {clase('comprador') !== 'NO_APLICA' && <>
              <ErpField label="Tipo de documento del comprador" required={clase('comprador') === 'OBLIGATORIO'}><select className="erp-select" value={f.comp_tipo} onChange={e => set({ comp_tipo: e.target.value })}>{DOCUMENTOS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></ErpField>
              <ErpField label="Documento del comprador" required={clase('comprador') === 'OBLIGATORIO'} hint={clase('comprador') === 'OBLIGATORIO' ? 'El motivo 03 lo exige; distinto del destinatario.' : 'Opcional en este motivo.'}>
                <input required={clase('comprador') === 'OBLIGATORIO'} maxLength={15} value={f.comp_numero} onChange={e => set({ comp_numero: e.target.value.trim() })} /></ErpField>
              <ErpField label="Nombre o razón social del comprador" required={clase('comprador') === 'OBLIGATORIO' || !!f.comp_numero}><input required={clase('comprador') === 'OBLIGATORIO' || !!f.comp_numero} maxLength={250} value={f.comp_nombre} onChange={e => set({ comp_nombre: e.target.value })} /></ErpField>
            </>}
          </Seccion>}
          {matriz && f.modalidad && <Seccion titulo="4. Transporte">
            {t && !t.acceso && <p className="sim-nota">No tienes acceso al maestro de transporte: escribe los datos.</p>}
            {clase('transportista') !== 'NO_APLICA' && <>
              <Campo label="Transportista" required={clase('transportista') === 'OBLIGATORIO'} hint={clase('transportista') === 'OPCIONAL' ? 'Opcional con vehículo M1 o L.' : 'Proveedores con categoría Transporte y logística.'}
                origen={transportista(f.transportista_ref) ? <Origen fuente={fuente('transportista')} auto={auto} /> : undefined}>
                <select className="erp-select" value={f.transportista_ref} onChange={e => { const r = e.target.value; dependiente(['transportista'], { transportista_ref: r }, r === MANUAL || !r ? {} : vTransportista(r), 'el transportista'); }}>
                  <option value="">Elige el transportista</option>{t?.transportistas.map(x => <option key={x.id} value={x.id}>{x.razon_social} · RUC {x.ruc ?? '—'}{x.faltantes.length ? ' — falta RUC válido' : ''}</option>)}<option value={MANUAL}>Otro transportista (escribir)</option></select></Campo>
              {!!t && t.acceso && !t.transportistas.length && <p className="sim-nota">Aún no hay proveedores con la categoría Transporte y logística. <a href="/maestros/proveedores" target="_blank" rel="noopener">Registrar en Maestros → Proveedores (otra pestaña)</a></p>}
              {(f.transportista_ref || clase('transportista') === 'OBLIGATORIO') && <>
                <ErpField label="RUC del transportista" required={clase('transportista') === 'OBLIGATORIO'}><input required={clase('transportista') === 'OBLIGATORIO'} inputMode="numeric" pattern="[0-9]{11}" maxLength={11} value={f.transp_ruc} onChange={e => set({ transp_ruc: e.target.value.trim() })} /></ErpField>
                <ErpField label="Razón social del transportista" required={clase('transportista') === 'OBLIGATORIO' || !!f.transp_ruc}><input required={clase('transportista') === 'OBLIGATORIO' || !!f.transp_ruc} maxLength={250} value={f.transp_nombre} onChange={e => set({ transp_nombre: e.target.value })} /></ErpField>
              </>}
            </>}
            {clase('vehiculo') === 'OBLIGATORIO' ? <>
              <Campo label="Vehículo" required hint="Del maestro de transporte. Kardex no asigna uno por su cuenta." origen={vehiculo(f.vehiculo_ref) ? <Origen fuente={fuente('vehiculo')} auto={auto} /> : undefined}>
                <select className="erp-select" value={f.vehiculo_ref} onChange={e => elegirVehiculo(e.target.value)}><option value="">Elige el vehículo</option>
                  {t?.vehiculos.map(x => <option key={x.id} value={x.id}>{x.placa}{x.descripcion ? ` · ${x.descripcion}` : ''}{x.faltantes.length ? ' — placa no válida para GRE' : ''}</option>)}<option value={MANUAL}>Otro vehículo (escribir)</option></select></Campo>
              {f.vehiculo_ref && <ErpField label="Placa del vehículo" required><input required minLength={6} maxLength={8} value={f.placa} onChange={e => set({ placa: e.target.value.toUpperCase() })} /></ErpField>}
              {f.vehiculo_ref === MANUAL && t?.acceso && <button type="button" className="btn" disabled={busy || !/^[A-Z0-9]{6,8}$/.test(f.placa)} onClick={() => void guardarVehiculo()}>Guardar vehículo en el maestro</button>}
              <Campo label="Conductor" required hint="Del maestro de transporte. Kardex no asigna uno por su cuenta." origen={conductor(f.conductor_ref) ? <Origen fuente={fuente('conductor')} auto={auto} /> : undefined}>
                <select className="erp-select" value={f.conductor_ref} onChange={e => { const r = e.target.value; dependiente(['conductor'], { conductor_ref: r }, r === MANUAL || !r ? {} : vConductor(r), 'el conductor'); }}><option value="">Elige el conductor</option>
                  {t?.conductores.map(x => <option key={x.id} value={x.id}>{x.nombre} · doc. {x.documento}{x.faltantes.length ? ' — licencia no válida para GRE' : ''}</option>)}<option value={MANUAL}>Otro conductor (escribir)</option></select></Campo>
              {habitual && String(habitual) !== f.conductor_ref && <button type="button" className="btn" onClick={() => { const r = String(habitual); dependiente(['conductor'], { conductor_ref: r }, vConductor(r), 'el conductor'); }}>Usar el conductor habitual del vehículo</button>}
              {conductor(f.conductor_ref)?.faltantes.length ? <Falta que={`${conductor(f.conductor_ref)!.faltantes.join(', ')} de ${conductor(f.conductor_ref)!.nombre}`} ruta="/maestros/transporte" puede={!!conf?.transporte} /> : null}
              {f.conductor_ref && <>
                <ErpField label="Tipo de documento del conductor" required><select className="erp-select" value={f.cond_tipo} onChange={e => set({ cond_tipo: e.target.value })}>{DOCUMENTOS.filter(([c]) => c !== '6').map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></ErpField>
                <ErpField label="Documento del conductor" required><input required maxLength={15} value={f.cond_numero} onChange={e => set({ cond_numero: e.target.value.trim() })} /></ErpField>
                <ErpField label="Nombres del conductor" required><input required maxLength={150} value={f.cond_nombres} onChange={e => set({ cond_nombres: e.target.value })} /></ErpField>
                <ErpField label="Apellidos del conductor" required><input required maxLength={150} value={f.cond_apellidos} onChange={e => set({ cond_apellidos: e.target.value })} /></ErpField>
                <ErpField label="Licencia de conducir" required hint="9 a 10 letras y números, como en la licencia."><input required minLength={9} maxLength={10} value={f.licencia} onChange={e => set({ licencia: e.target.value.toUpperCase() })} /></ErpField>
              </>}
              {f.conductor_ref === MANUAL && t?.acceso && <button type="button" className="btn" disabled={busy || !f.cond_numero || !f.cond_nombres.trim() || !f.cond_apellidos.trim() || !/^[A-Z0-9]{9,10}$/.test(f.licencia)} onClick={() => void guardarConductor()}>Guardar conductor en el maestro</button>}
            </> : f.modalidad === '02' ? <p className="sim-nota">Con vehículo M1 o L la guía no lleva vehículo ni conductor.</p> : <p className="sim-nota">En transporte público el vehículo y el conductor los informa el transportista.</p>}
          </Seccion>}
          {matriz && <Seccion titulo="5. Peso bruto">
            {peso?.calculable && f.peso_modo === 'PRODUCTOS' ? <p className="sim-nota sim-ancho">Calculado desde el peso bruto unitario de los productos: {peso.lineas.map(l => `${l.codigo} ${l.cantidad} × ${l.peso_unitario} ${l.unidad_peso}`).join(' · ')}.</p>
              : peso && !peso.calculable ? <Falta que={`peso bruto por unidad de ${peso.faltantes.map(x => `${x.codigo}${x.unidad ? ` (${x.unidad})` : ''}`).join(', ')}`} ruta="/maestros/productos" puede={!!conf?.productos} /> : null}
            <Campo label="Peso bruto total" required origen={<Origen fuente={fuente('peso')} auto={auto} />}>
              <input required readOnly={f.peso_modo === 'PRODUCTOS'} inputMode="decimal" pattern="[0-9]+([.][0-9]{1,3})?" value={f.peso} onChange={e => set({ peso: e.target.value.trim(), peso_confirmado: false })} /></Campo>
            <ErpField label="Unidad de peso" required><select className="erp-select" value={f.unidad_peso} onChange={e => { const u = e.target.value; set(f.peso_modo === 'PRODUCTOS' ? { unidad_peso: u, peso: peso?.totales[u as 'KGM'] ?? '' } : { unidad_peso: u }); }}>
              {(ctx?.unidades_peso ?? []).map(u => <option key={u.codigo} value={u.codigo} disabled={f.peso_modo === 'PRODUCTOS' && !peso?.totales[u.codigo as 'KGM']}>{u.nombre}</option>)}</select></ErpField>
            {f.peso_modo === 'PRODUCTOS' ? <button type="button" className="btn" onClick={() => set({ peso_modo: 'MANUAL', peso_confirmado: false })}>Declarar otro peso</button> : <>
              <label className="sim-check sim-ancho"><input type="checkbox" checked={f.peso_confirmado} onChange={e => set({ peso_confirmado: e.target.checked })} /> Confirmo el peso bruto declarado{peso?.calculable ? ' en lugar del calculado' : ''}.</label>
              {peso?.calculable && <button type="button" className="btn" onClick={() => set({ peso_modo: 'PRODUCTOS', peso: peso.totales[f.unidad_peso as 'KGM'] ?? '', peso_confirmado: false })}>Usar el peso calculado ({peso.totales[f.unidad_peso as 'KGM'] ?? '—'} {f.unidad_peso})</button>}
            </>}
          </Seccion>}
          <Seccion titulo="6. Observaciones"><div className="sim-ancho"><ErpField label="Observaciones"><textarea maxLength={500} value={f.observacion} onChange={e => set({ observacion: e.target.value })} /></ErpField></div></Seccion>
        </fieldset>
      </>}
      <ErpFormActions>{vista === 'datos'
        ? <><button type="submit" className="erp-button erp-button-primary" disabled={busy || !auto || !!pendiente}>Revisar resumen</button><button type="button" className="erp-button" disabled={busy} onClick={onClose}>Cancelar</button></>
        : <><button type="submit" className="erp-button erp-button-primary" disabled={busy}>{busy ? 'Generando…' : 'Confirmar y emitir GRE simulada'}</button><button type="button" className="erp-button" disabled={busy} onClick={() => setVista('datos')}>Volver a editar</button></>}</ErpFormActions>
    </form>
  </ErpTaskDialog>;
}
