import { useEffect, useState } from 'react';
import { capacidadesAlmacenes } from '../api/almacenes';
import { useAuth } from '../auth/AuthContext';

export function useCapacidadesAlmacenes() {
  const { usuario } = useAuth();
  const [access, setAccess] = useState<{ usuario: typeof usuario; ver: boolean }>();
  useEffect(() => {
    let active = true;
    if (usuario) void capacidadesAlmacenes().then(c => { if (active) setAccess({ usuario, ver: c.ver }); }).catch(() => {});
    return () => { active = false; };
  }, [usuario]);
  return access?.usuario === usuario && access?.ver === true;
}
