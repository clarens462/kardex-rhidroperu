import { useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { capacidadesGre } from '../api/gre';
import type { CapacidadesGre } from '../api/gre';

export function useCapacidadesGre(): CapacidadesGre | undefined {
  const { usuario } = useAuth();
  const [access, setAccess] = useState<{ usuario: typeof usuario; caps: CapacidadesGre }>();
  useEffect(() => {
    let active = true;
    if (usuario) void capacidadesGre().then(caps => { if (active) setAccess({ usuario, caps }); }).catch(() => {});
    return () => { active = false; };
  }, [usuario]);
  return access?.usuario === usuario ? access.caps : undefined;
}
