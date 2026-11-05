import { useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { capacidadesConfiguracion } from '../api/configuracionIntegrada';
import type { CapacidadesConfiguracion } from '../api/configuracionIntegrada';
export function useCapacidadesConfiguracion() {
  const { usuario } = useAuth();
  const [value, setValue] = useState<{ usuario: typeof usuario; caps: CapacidadesConfiguracion }>();
  useEffect(() => { let active = true; if (usuario) void capacidadesConfiguracion().then(caps => { if (active) setValue({ usuario, caps }); }).catch(() => {}); return () => { active = false; }; }, [usuario]);
  return value?.usuario === usuario ? value.caps : undefined;
}
