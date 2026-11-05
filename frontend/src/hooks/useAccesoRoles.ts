import { useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { listarRoles } from '../api/roles';

export function useAccesoRoles() {
  const { usuario } = useAuth();
  const [tenant, setTenant] = useState<number | null>(null);
  useEffect(() => {
    let active = true;
    if (usuario) listarRoles().then(() => { if (active) setTenant(usuario.tenant_id); }).catch(() => { if (active) setTenant(null); });
    return () => { active = false; };
  }, [usuario]);
  return !!usuario && tenant === usuario.tenant_id;
}
