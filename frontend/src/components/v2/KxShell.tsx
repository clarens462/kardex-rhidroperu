import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { ReactNode, RefObject } from 'react';
import { Link, useLocation, useNavigationType } from 'react-router-dom';
import { ChevronDown, ChevronUp, House, List, Package, Settings, ShieldCheck, ShoppingCart, Table2, Truck } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import '../../styles/kardex-v2.css';

export interface KxModulo { label: string; path: string }
interface Entrada { label: string; to: string }
interface Grupo { t: string; icon: LucideIcon; i: Entrada[] }
interface Directo { t: string; to: string; icon: LucideIcon }

const SECCIONES_COMPRAS: [string, string][] = [['Nueva compra', 'registro'], ['Historial', 'historial'], ['Requerimientos', 'requerimientos'], ['Cotizaciones', 'cotizaciones'], ['Órdenes', 'ordenes']];
const ALMACEN = ['/almacen/devoluciones', '/almacen/ajustes', '/almacen/inventario-fisico', '/almacen/guias', '/almacen/gre-externas', '/almacen/movimientos', '/almacen/reportes'];
const MAESTROS = ['/maestros/productos', '/maestros/proyectos', '/maestros/proveedores', '/maestros/almacenes', '/maestros/areas', '/maestros/trabajadores', '/maestros/cargos', '/maestros/transporte', '/maestros/empresas'];
const HSE = ['/hse/epp', '/hse/inventario-fisico', '/hse/trabajadores', '/hse/matrices', '/hse/activos', '/hse/inspecciones', '/hse/reposiciones', '/maar'];
const ADMIN = ['/configuracion-inicial', '/administracion/perfil', '/administracion/entregas', '/administracion/empresas/sunat-gre', '/administracion/roles', '/documentos', '/auditoria', '/administracion'];
const DIRECTOS: [string, string, LucideIcon][] = [['Inicio', '/dashboard', House], ['Stock', '/almacen/stock', Package], ['Entregas', '/almacen/entregas', Truck]];

function estructura(modulos: KxModulo[]) {
  const por = new Map(modulos.map(m => [m.path, m]));
  const usados = new Set<string>(['/dashboard', '/almacen/stock', '/almacen/entregas', '/almacen/compras', ...ALMACEN, ...MAESTROS, ...HSE, ...ADMIN]);
  const lista = (paths: string[]) => paths.filter(p => por.has(p)).map(p => ({ label: por.get(p)!.label, to: p }));
  const directos: Directo[] = DIRECTOS.filter(([, to]) => por.has(to)).map(([t, to, icon]) => ({ t, to, icon }));
  // Un módulo autorizado nunca queda sin acceso aunque aún no tenga lugar en esta lista.
  const otros = modulos.filter(m => !usados.has(m.path)).map(m => ({ label: m.label, to: m.path }));
  const grupos: Grupo[] = [
    { t: 'Compras', icon: ShoppingCart, i: por.has('/almacen/compras') ? SECCIONES_COMPRAS.map(([label, s]) => ({ label, to: `/almacen/compras?seccion=${s}` })) : [] },
    { t: 'Almacén', icon: List, i: lista(ALMACEN) }, { t: 'Maestros', icon: Table2, i: lista(MAESTROS) },
    { t: 'HSE y seguridad', icon: ShieldCheck, i: lista(HSE) }, { t: 'Administración', icon: Settings, i: [...lista(ADMIN), ...otros] },
  ].filter(g => g.i.length > 0);
  return { directos, grupos };
}

const coincide = (texto: string, q: string) => texto.toLocaleLowerCase('es').includes(q.trim().toLocaleLowerCase('es'));
function leerRail() { try { return localStorage.getItem('kx-rail') === '1'; } catch { return false; } }

/** Armazón V2. Filtra sobre los módulos ya autorizados por AppShell: no decide permisos. */
export function KxShell({ modulos, nombreEmpresa, logoEmpresa, descartarLogo, mainRef, salir, children }: {
  modulos: KxModulo[]; nombreEmpresa: string; mainRef: RefObject<HTMLElement | null>; salir: () => void; children: ReactNode;
  logoEmpresa?: string | null; descartarLogo?: () => void;
}) {
  const { pathname, search, key } = useLocation();
  const navegacion = useNavigationType();
  const actual = pathname + search;
  const { directos, grupos } = estructura(modulos);
  const dueno = grupos.find(g => g.i.some(e => e.to === actual))?.t ?? null;
  const [abierto, setAbierto] = useState<string | null>(dueno);
  const [abiertoMas, setAbiertoMas] = useState<string | null>(dueno);
  const [consulta, setConsulta] = useState('');
  const [rail, setRail] = useState(leerRail);
  const [mas, setMas] = useState(false);
  useEffect(() => { setAbierto(dueno); setAbiertoMas(dueno); setMas(false); }, [actual, dueno]);
  // UAT-003: .kx-main (not the window) is the page scroller, so the browser neither resets nor restores it.
  // A new screen (path or Compras section; filters in the query keep their position) starts at the top;
  // Back/Forward returns to the position the user left, once the content is long enough again.
  const pantalla = pathname + '|' + (new URLSearchParams(search).get('seccion') ?? '');
  const posiciones = useRef(new Map<string, number>()), clave = useRef(key), pantallaPrevia = useRef(pantalla);
  // Layout effect: the key must change before the browser emits the clamp scroll of a shorter new screen.
  useLayoutEffect(() => {
    clave.current = key;
    const main = mainRef.current;
    if (!main || pantallaPrevia.current === pantalla) return;
    pantallaPrevia.current = pantalla;
    const objetivo = navegacion === 'POP' ? posiciones.current.get(key) ?? 0 : 0;
    main.scrollTop = objetivo;
    if (!objetivo || Math.abs(main.scrollTop - objetivo) < 2) return;
    // The previous screen reloads its data: restore once the content is tall enough (max 6 s), unless the user scrolls first.
    const observador = new MutationObserver(() => { main.scrollTop = objetivo; if (Math.abs(main.scrollTop - objetivo) < 2) parar(); });
    const usuario = ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const;
    const limite = window.setTimeout(() => parar(), 6000);
    function parar() { observador.disconnect(); window.clearTimeout(limite); usuario.forEach(t => main?.removeEventListener(t, parar)); }
    observador.observe(main, { childList: true, subtree: true });
    usuario.forEach(t => main.addEventListener(t, parar, { passive: true }));
    return parar;
  }, [pantalla, key, navegacion, mainRef]);
  useEffect(() => {
    if (!mas) return;
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') setMas(false); };
    document.addEventListener('keydown', tecla);
    return () => document.removeEventListener('keydown', tecla);
  }, [mas]);
  const alternarRail = () => setRail(valor => { try { localStorage.setItem('kx-rail', valor ? '0' : '1'); } catch { /* preferencia opcional */ } return !valor; });
  const q = consulta.trim();
  const directosV = q ? directos.filter(d => coincide(d.t, q)) : directos;
  const gruposV = q ? grupos.map(g => ({ ...g, i: g.i.filter(e => coincide(e.label, q)) })).filter(g => g.i.length) : grupos;
  const buscar = <input type="search" aria-label="Buscar módulo" placeholder="Buscar módulo" value={consulta} onChange={e => setConsulta(e.target.value)} />;
  const compras = grupos.some(g => g.t === 'Compras');

  return <div className={rail ? 'kx kx-shell rail' : 'kx kx-shell'}>
    <a className="skip-link" href="#main-content" onClick={e => { e.preventDefault(); mainRef.current?.focus(); }}>Saltar al contenido</a>
    <aside className="na" aria-label="Navegación de módulos">
      <div className="logo">{rail ? 'K' : 'Kardex'}</div>
      {rail ? <div className="rg">
        {directos.map(d => <Link key={d.to} to={d.to} aria-label={d.t} title={d.t} aria-current={d.to === pathname ? 'page' : undefined} className={d.to === pathname ? 'activo' : ''}><d.icon size={20} aria-hidden="true" /></Link>)}
        {grupos.map(g => <button key={g.t} type="button" aria-label={g.t} title={g.t} className={g.t === dueno ? 'activo' : ''} onClick={() => { setAbierto(g.t); alternarRail(); }}><g.icon size={20} aria-hidden="true" /></button>)}
      </div> : <>
        <div className="emp">{logoEmpresa && <img src={logoEmpresa} alt="" width={28} height={28} onError={descartarLogo} />}{nombreEmpresa}</div>
        <div className="nvq">{buscar}</div>
        <nav className="nvl" aria-label="Módulos">
          {directosV.map(d => <Link key={d.to} to={d.to} className={d.to === pathname ? 'nvi activo' : 'nvi'} aria-current={d.to === pathname ? 'page' : undefined}>{d.t}</Link>)}
          {gruposV.map(g => { const ab = !!q || abierto === g.t; return <div key={g.t}>
            <button type="button" className={g.t === dueno ? 'nvg actual' : 'nvg'} aria-expanded={ab} onClick={() => setAbierto(ab ? null : g.t)}><span>{g.t}</span>{ab ? <ChevronUp size={16} aria-hidden="true" /> : <ChevronDown size={16} aria-hidden="true" />}</button>
            {ab && g.i.map(e => <Link key={e.to} to={e.to} className={e.to === actual ? 'nvc activo' : 'nvc'} aria-current={e.to === actual ? 'page' : undefined}>{e.label}</Link>)}
          </div>; })}
        </nav>
      </>}
      <button className="nvb" type="button" aria-expanded={!rail} onClick={alternarRail}>{rail ? 'Abrir' : 'Contraer menú'}</button>
    </aside>
    <div className="ma">
      {mas && <div className="mt"><h1>Más módulos</h1></div>}
      {mas && <div className="mas">
        <div className="mas-q">{buscar}</div>
        <nav aria-label="Todos los módulos">
          {directosV.length > 0 && q && directosV.map(d => <div className="mgr" key={d.to}><Link className="mga" to={d.to}><span>{d.t}</span></Link></div>)}
          {gruposV.map(g => { const ab = !!q || abiertoMas === g.t; return <div className="mgr" key={g.t}>
            <button type="button" className="mga" aria-expanded={ab} onClick={() => setAbiertoMas(ab ? null : g.t)}><span>{g.t}</span><small>{g.i.length === 1 ? '1 módulo' : `${g.i.length} módulos`}</small>{ab ? <ChevronUp size={16} aria-hidden="true" /> : <ChevronDown size={16} aria-hidden="true" />}</button>
            {ab && g.i.map(e => <Link key={e.to} to={e.to} className={e.to === actual ? 'mmo activo' : 'mmo'} aria-current={e.to === actual ? 'page' : undefined}>{e.label}</Link>)}
          </div>; })}
          <div className="mgr"><button type="button" className="mga" onClick={salir}><span>Salir</span></button></div>
        </nav>
      </div>}
      <main className="kx-main" id="main-content" ref={mainRef} tabIndex={-1} hidden={mas} onScroll={e => { posiciones.current.set(clave.current, e.currentTarget.scrollTop); }} style={mas ? { display: 'none' } : undefined}>{children}</main>
      <nav className="mb" aria-label="Principal">
        {directos.map(d => { const on = !mas && d.to === pathname; return <Link key={d.to} to={d.to} className={on ? 'activo' : ''} aria-current={on ? 'page' : undefined} onClick={() => setMas(false)}>{d.t}</Link>; })}
        {compras && <Link to="/almacen/compras" onClick={() => setMas(false)}>Compras</Link>}
        <button type="button" className={mas ? 'activo' : ''} aria-expanded={mas} onClick={() => setMas(valor => !valor)}>Más</button>
      </nav>
    </div>
  </div>;
}

/** Barra superior de escritorio: ruta, usuario y salida. */
export function KxTopBar({ ruta, actual, usuario, salir }: { ruta: string; actual: string; usuario: string; salir: () => void }) {
  return <div className="ta"><nav aria-label="Ubicación">{ruta} / <strong aria-current="page">{actual}</strong></nav><span className="us">{usuario}</span><Link className="btn bte" to="/cambiar-clave">Cambiar contraseña</Link><button type="button" className="btn bte" onClick={salir}>Salir</button></div>;
}
