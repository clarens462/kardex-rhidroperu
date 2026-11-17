import './DemoBanner.css';

/** Solo en compilaciones DEMO (VITE_KARDEX_DEMO=1): rótulo fijo que no captura clics ni desplaza el diseño. */
export const esDemo = import.meta.env.VITE_KARDEX_DEMO === '1';

export function DemoBanner() {
  if (!esDemo) return null;
  return <p className="kx-demo-banner" role="note">DEMO · datos ficticios · las GRE no se envían a SUNAT y no tienen validez tributaria</p>;
}
