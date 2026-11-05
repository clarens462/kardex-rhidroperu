export const categoriasProveedor = [
  ['EPP','Equipos de protección personal (EPP)','EPP'],
  ['HERRAMIENTAS','Herramientas','Herramientas'],
  ['REPUESTOS','Repuestos mecánicos','Repuestos'],
  ['ELECTRICOS','Materiales eléctricos','Eléctricos'],
  ['CONSTRUCCION','Materiales de construcción','Construcción'],
  ['MANTENIMIENTO','Servicios de mantenimiento','Mantenimiento'],
  ['TRANSPORTE','Transporte y logística','Transporte'],
  ['OTROS','Otros','Otros'],
] as const;
export type CategoriaProveedor = typeof categoriasProveedor[number][0];
export function ofertaProveedorTexto(row: {categorias_oferta?: CategoriaProveedor[]; detalle_oferta?: string | null}) {
  return [...categoriasProveedor.filter(([code]) => row.categorias_oferta?.includes(code)).map(([code,label]) => `${code} ${label}`), row.detalle_oferta ?? ''].join(' ');
}
