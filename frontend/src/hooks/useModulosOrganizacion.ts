import axios from 'axios';
import { useEffect, useState } from 'react';
import { api } from '../api/client';
import { capacidadesAreas } from '../api/areas';
import { puedeGestionarAreas } from '../api/areasRequerimiento';
import { useAuth } from '../auth/AuthContext';

export type ModulosOrganizacion = Record<'gre' | 'adjuntos' | 'inventario_fisico' | 'hse' | 'portal_proveedores', boolean>;

export function useModulosOrganizacion() {
  const { usuario } = useAuth();
  const [modulos, setModulos] = useState<ModulosOrganizacion>();
  useEffect(() => {
    let active = true;
    if (usuario) void api.get<ModulosOrganizacion>('/api/almacenes/modulos').then(r => { if (active) setModulos(r.data); }).catch(() => {});
    return () => { active = false; };
  }, [usuario]);
  return modulos;
}

// Lectura efectiva de stock, resuelta por el servidor por almacén. undefined: aún sin respuesta o un fallo que no es de permiso.
export function useLecturaStock() {
  const { usuario } = useAuth();
  const [puede, setPuede] = useState<boolean>();
  useEffect(() => {
    let active = true;
    if (usuario) void api.get('/api/stock/almacenes').then(() => { if (active) setPuede(true); }).catch(e => { if (active && axios.isAxiosError(e) && e.response?.status === 403) setPuede(false); });
    return () => { active = false; };
  }, [usuario]);
  return puede;
}

export function useGestionAreas() {
  const { usuario } = useAuth();
  const [puede, setPuede] = useState(false);
  useEffect(() => {
    let active = true;
    // UAT-010: «Áreas de la empresa» se muestra con areas.ver (o areas.gestionar); también a quien ya configuraba requerimientos.
    if (usuario) void Promise.all([capacidadesAreas().then(c => c.ver).catch(() => false), puedeGestionarAreas().catch(() => false)])
      .then(([ver, configurar]) => { if (active) setPuede(ver || configurar); });
    return () => { active = false; };
  }, [usuario]);
  return puede;
}
