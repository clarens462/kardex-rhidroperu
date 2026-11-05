import { useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { capacidadesInventario } from '../api/inventariosFisicos';
import type { CapacidadesInventario } from '../api/inventariosFisicos';

/** Effective physical-inventory / stock-adjustment capabilities of the signed-in user (UI only; the server keeps every guard). */
export function useCapacidadesInventario(): CapacidadesInventario | undefined {
  const { usuario } = useAuth();
  const [access, setAccess] = useState<{ usuario: typeof usuario; caps: CapacidadesInventario }>();
  useEffect(() => {
    let active = true;
    if (usuario) void capacidadesInventario().then(caps => { if (active) setAccess({ usuario, caps }); }).catch(() => {});
    return () => { active = false; };
  }, [usuario]);
  return access?.usuario === usuario ? access.caps : undefined;
}

/** Undefined (loading or unavailable) keeps the previous behaviour; the backend still answers 403. */
export const puedeInventario = (caps: CapacidadesInventario | undefined, codigo: string) => caps === undefined || caps[codigo] === true;
