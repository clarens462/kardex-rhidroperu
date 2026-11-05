/** Display the backend contract. Expiry dates are always calculated by the server. */
export const unidadesVidaUtilEpp: Record<string,string> = {DIAS:'Días',SEMANAS:'Semanas',MESES:'Meses',ANIOS:'Años'};
export function describirVidaUtilEpp(valor:number|null,unidad:string|null) {
  return valor && unidad ? `${valor} ${unidadesVidaUtilEpp[unidad]??unidad}` : 'Sin vida útil definida';
}
