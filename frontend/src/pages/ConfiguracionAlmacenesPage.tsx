import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { capacidadesAlmacenes, listarAlmacenes } from '../api/almacenes';
import type { Almacen, CapacidadesAlmacenes } from '../api/almacenes';
import { catalogosIniciales } from '../api/onboardingProductos';
import type { CatalogosIniciales } from '../api/onboardingProductos';
import { capacidadesConfiguracion } from '../api/configuracionIntegrada';
import type { CapacidadesConfiguracion } from '../api/configuracionIntegrada';
import { mensajeApi } from '../api/client';
import { invalidarLecturasSesion } from '../api/lecturasSesion';
import { ErpPageHeader, ErpState } from '../components/erp/ErpFeedback';
import { AlmacenesIniciales } from '../components/onboarding/SeleccionAlmacenProductos';
import { Etapa2Productos } from '../components/onboarding/Etapa2Productos';
import { cambiarContextoAlmacen } from '../components/onboarding/modalContext';
import './ConfiguracionProductosPage.css';
import './ConfiguracionEmpresaPage.css';

export function ConfiguracionAlmacenesPage() {
  const [data, setData] = useState<{ rows?: Almacen[]; warehouses?: CapacidadesAlmacenes; products?: CatalogosIniciales; caps?: CapacidadesConfiguracion; errors: string[] }>();
  const [version, setVersion] = useState(0);
  const [params, setParams] = useSearchParams();
  const { usuario } = useAuth();
  const selected = Number(params.get('almacen')) || undefined;
  function setSelected(id: number) { setParams(cambiarContextoAlmacen(`kardex-modal:${usuario?.tenant_id}:${usuario?.id}:${usuario?.rol}`, params, id), { replace: true }); }
  useEffect(() => {
    let active = true;
    void Promise.allSettled([listarAlmacenes(), capacidadesAlmacenes(), catalogosIniciales(), capacidadesConfiguracion()]).then(([rows, warehouses, products, caps]) => {
      if (!active) return;
      setData({ rows: rows.status === 'fulfilled' ? rows.value : undefined, warehouses: warehouses.status === 'fulfilled' ? warehouses.value : undefined,
        products: products.status === 'fulfilled' ? products.value : undefined, caps: caps.status === 'fulfilled' ? caps.value : undefined,
        errors: [rows, warehouses, products, caps].flatMap(r => r.status === 'rejected' ? [mensajeApi(r.reason)] : []) });
    });
    return () => { active = false; };
  }, [version]);
  const warehouse = data?.products?.almacenes.find(w => w.id === selected);
  return <div className="erp-page onboarding-productos setup-company">
    <ErpPageHeader title="Configurar mi empresa" module="Configuración inicial" description="Prepara tu empresa en tres etapas. Puedes volver a este panel y completar cada una según tus permisos." actions={<button className="erp-button" disabled={!data} onClick={() => { invalidarLecturasSesion(); setData(undefined); setVersion(v => v + 1); }}>Actualizar</button>} />
    {!data ? <ErpState kind="loading" title="Consultando la configuración de tu empresa…" /> : <>
      {!!data.errors.length && <ErpState kind="error" title="Algunos recursos no están disponibles" description={[...new Set(data.errors)].join(' ')} />}
      <dl className="setup-summary" aria-label="Estado de la configuración">
        <div><dt>1. Almacenes de tu empresa</dt><dd>{data.rows ? `${data.rows.length} en total · ${data.rows.filter(w => w.activo).length} activos` : 'Consulta no autorizada o no disponible'}</dd></div>
        <div><dt>2. Productos e inventario</dt><dd>{warehouse ? warehouse.codigo : 'Selecciona un almacén'}</dd></div>
        <div><dt>3. Trabajadores y cargos</dt><dd>{data.caps?.['trabajadores.ver'] || data.caps?.['cargos.ver'] ? 'Maestro compartido con HSE' : 'Requiere autorización'}</dd></div>
      </dl>
      <section className="setup-section" aria-labelledby="setup-almacenes">
        <header><div><span className="setup-step">ETAPA 1</span><h2 id="setup-almacenes">Almacenes</h2><p>Consulta los existentes y selecciona dónde continuar con productos.</p></div><div className="wizard-result-actions">
          {data.warehouses?.crear && <Link className="erp-button erp-button-primary" to="/maestros/almacenes?nuevo=1">Nuevo almacén</Link>}
          {data.warehouses?.ver && <Link className="erp-button" to="/maestros/almacenes">Ver almacenes</Link>}
        </div></header>
        {data.products ? <AlmacenesIniciales almacenes={data.products.almacenes} selected={selected} onSelect={setSelected} /> : <ErpState kind="empty" title="La selección requiere acceso a productos" description="Puedes administrar almacenes con las acciones disponibles. Solicita acceso a configuración de productos para continuar con esa etapa." />}
      </section>
      <Etapa2Productos key={`${usuario?.tenant_id}:${usuario?.id}:${usuario?.rol}`} warehouse={warehouse} canCreate={!!data.products?.crear_productos} canCatalog={!!data.caps?.['compras.catalogos.productos.ver']} onCommitted={() => { void catalogosIniciales().then(products => setData(current => current ? { ...current, products } : current)).catch(error => setData(current => current ? { ...current, products: undefined, errors: [...current.errors, mensajeApi(error)] } : current)); }} onChangeWarehouse={() => { const section = document.getElementById('setup-almacenes')?.closest('section'); section?.scrollIntoView({ block: 'start' }); section?.querySelector('input')?.focus({ preventScroll: true }); }} />
      <section className="setup-section" aria-labelledby="setup-personal"><header><div><span className="setup-step">ETAPA 3 · INDEPENDIENTE DEL INVENTARIO</span><h2 id="setup-personal">Trabajadores y cargos</h2></div></header>
        <p>Administra el mismo maestro que utiliza HSE. Registra trabajadores manualmente o importa su Excel independiente; los cargos deben existir previamente. Registrar personal no crea cuentas ni concede permisos.</p>
        <div className="wizard-result-actions">{data.caps?.['trabajadores.ver'] && <Link className="erp-button" to="/maestros/trabajadores">Ver trabajadores</Link>}{data.caps?.['trabajadores.crear'] && <Link className="erp-button" to="/maestros/trabajadores?accion=nuevo">Registro manual</Link>}{data.caps?.['trabajadores.crear'] && <Link className="erp-button" to="/maestros/trabajadores#importar-trabajadores">Importar Excel de trabajadores</Link>}{data.caps?.['cargos.ver'] && <Link className="erp-button" to="/maestros/cargos">Administrar cargos</Link>}</div>
        {!data.caps?.['trabajadores.ver'] && !data.caps?.['cargos.ver'] && <ErpState kind="empty" title="Sin acceso al maestro de personal" description="Solicita al administrador los permisos de Trabajadores o Cargos. Puedes continuar con las otras etapas autorizadas." />}
      </section>
    </>}
  </div>;
}
