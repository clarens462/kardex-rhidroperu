import { useAuth } from '../auth/AuthContext';
import { useCapacidadesConfiguracion } from './useCapacidadesConfiguracion';

export function useOnboardingDisponible(){
  const {usuario}=useAuth();
  const caps=useCapacidadesConfiguracion();
  return !!usuario && ['ADMIN','ALMACEN'].includes(usuario.rol) && caps?.['onboarding.ver'] === true;
}
