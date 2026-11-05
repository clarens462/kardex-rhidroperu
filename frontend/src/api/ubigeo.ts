import { api } from './client';
import { compartirLectura } from './lecturasSesion';

export interface UbigeoDistrito { ubigeo: string; nombre: string }
export interface UbigeoProvincia { codigo: string; nombre: string; distritos: UbigeoDistrito[] }
export interface UbigeoDepartamento { codigo: string; nombre: string; provincias: UbigeoProvincia[] }
export interface CatalogoUbigeo { version: string; estado: string; departamentos: UbigeoDepartamento[] }
export interface Ubicacion { ubigeo: string; departamento: string; provincia: string; distrito: string }

const url = '/api/almacenes/catalogo/ubigeo';
export function catalogoUbigeo(): Promise<CatalogoUbigeo> { return compartirLectura(url, async () => (await api.get(url)).data); }
export const textoUbicacion = (u?: Ubicacion | null) => u ? `${u.distrito}, ${u.provincia}, ${u.departamento}` : '';
