import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { mensajeApi } from '../api/client';
import { obtenerCapacidadesProyectos } from '../api/proyectos';
import type { CapacidadesProyectos } from '../api/proyectos';

export function useCapacidadesProyectos() {
  const { usuario } = useAuth();
  const [result, setResult] = useState<{ clave: string; capacidades?: CapacidadesProyectos; error: string } | null>(null);
  const [version, setVersion] = useState(0);
  const recargar = useCallback(() => setVersion(v => v + 1), []);
  const usuarioId = usuario?.id;
  const clave = `${usuario?.tenant_id}:${usuarioId}:${usuario?.rol}:${version}`;
  useEffect(() => {
    let vigente = true;
    if (!usuarioId) return;
    void obtenerCapacidadesProyectos().then(capacidades => {
      if (vigente) setResult({ clave, capacidades, error: '' });
    }).catch(e => { if (vigente) setResult({ clave, error: mensajeApi(e, 'No se pudo comprobar el acceso a proyectos.') }); });
    return () => { vigente = false; };
  }, [usuarioId, clave]);
  const actual = result?.clave === clave ? result : null;
  return { capacidades: actual?.capacidades, error: actual?.error ?? '', cargando: !actual, recargar };
}
