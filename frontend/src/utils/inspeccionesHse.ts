/** Presentation only. Inspection results, replenishment and FIFO belong to the backend. */
export const resultadosInspeccionHse:Record<string,string>={CONFORME:'Conforme',OBSERVADO:'Observado',NO_CONFORME:'No conforme',NO_EVALUADO:'Sin evaluar'};
export const cantidadInspeccionHse=(valor:number|string|null|undefined)=>valor===null||valor===undefined?'—':new Intl.NumberFormat('es-PE',{maximumFractionDigits:4}).format(Number(valor));
export const costoInspeccionHse=(valor:number|string)=>new Intl.NumberFormat('es-PE',{minimumFractionDigits:2,maximumFractionDigits:6}).format(Number(valor));
export const unidadInspeccionHse=(valor:string|null)=>valor?.trim()||'unidad no definida en checklist';
export const fechaLocalHse=()=>new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);
