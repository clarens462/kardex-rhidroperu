import { useEffect, useState } from 'react';
import { api } from '../api/client';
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

export function useGestionAreas() {
  const { usuario } = useAuth();
  const [puede, setPuede] = useState(false);
  useEffect(() => {
    let active = true;
    if (usuario) void puedeGestionarAreas().then(ok => { if (active) setPuede(ok); }).catch(() => {});
    return () => { active = false; };
  }, [usuario]);
  return puede;
}
