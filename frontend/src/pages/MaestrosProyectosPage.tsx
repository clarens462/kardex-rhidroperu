import { ErpPageHeader } from '../components/erp/ErpFeedback';
import { ProyectosGestion } from '../components/ProyectosModal';

export function MaestrosProyectosPage() {
  return <div className="erp-page">
    <ErpPageHeader title="Proyectos y obras" module="Maestros"
      description="Gestiona las obras de tu empresa y su empresa responsable." />
    <ProyectosGestion />
  </div>;
}
