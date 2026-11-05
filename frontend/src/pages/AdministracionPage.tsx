import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { mensajeApi } from '../api/client';
import { obtenerAsignacionesProyectos, establecerAsignacionProyecto } from '../api/proyectos';
import type { InventarioAsignaciones } from '../api/proyectos';
import { ErpField, ErpFormSection } from '../components/erp/ErpForm';
import { ErpDataTable } from '../components/erp/ErpDataTable';
import type { ErpColumn } from '../components/erp/ErpDataTable';
import { ErpConfirmationDialog, ErpPageHeader, ErpState, ErpStatusBadge } from '../components/erp/ErpFeedback';
import { UsuariosAdministracion } from '../components/UsuariosAdministracion';

type AssignmentRow = { key: string; usuarioId: number; proyectoId: number; usuario: string; proyecto: string; rol: string; activo: boolean };
type Pending = { usuarioId: number; proyectoId: number; usuario: string; proyecto: string; activo: boolean };

export function AdministracionPage() {
  const { usuario } = useAuth();
  const [params, setParams] = useSearchParams();
  const tab = ['proyectos', 'asignaciones', 'usuarios'].includes(params.get('tab') ?? '') ? params.get('tab')! : 'proyectos';
  const [inventory, setInventory] = useState<InventarioAsignaciones | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selectedUser, setSelectedUser] = useState('');
  const [selectedProject, setSelectedProject] = useState('');
  const [pending, setPending] = useState<Pending | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const request = useRef(0);
  const sending = useRef(false);
  const load = useCallback(async () => {
    const seq = ++request.current;
    setLoading(true); setError(null);
    try { const data = await obtenerAsignacionesProyectos(); if (request.current === seq) setInventory(data); }
    catch (failure) { if (request.current === seq) setError(mensajeApi(failure, 'No se pudieron cargar los proyectos y sus asignaciones.')); }
    finally { if (request.current === seq) setLoading(false); }
  }, []);
  useEffect(() => { void load(); return () => { request.current++; }; }, [load]);
  const rows = useMemo<AssignmentRow[]>(() => inventory?.asignaciones.map(a => ({ key: `${a.usuario_id}:${a.proyecto_id}`, usuarioId: a.usuario_id, proyectoId: a.proyecto_id,
    usuario: inventory.usuarios.find(u => u.id === a.usuario_id)?.nombre ?? 'Usuario no disponible',
    proyecto: inventory.proyectos.find(p => p.id === a.proyecto_id)?.nombre ?? 'Proyecto no disponible',
    rol: inventory.usuarios.find(u => u.id === a.usuario_id)?.rol ?? '—', activo: a.activo })) ?? [], [inventory]);
  const selectedActive = inventory?.asignaciones.some(a => a.usuario_id === Number(selectedUser) && a.proyecto_id === Number(selectedProject) && a.activo);
  const assign = () => {
    const targetUser = inventory?.usuarios.find(u => u.id === Number(selectedUser));
    const targetProject = inventory?.proyectos.find(p => p.id === Number(selectedProject));
    if (!targetUser || !targetProject || selectedActive) return;
    setSaveError(null); setPending({ usuarioId: targetUser.id, proyectoId: targetProject.id, usuario: targetUser.nombre, proyecto: targetProject.nombre, activo: true });
  };
  const save = async () => {
    if (!pending || sending.current) return;
    sending.current = true; setSaving(true); setSaveError(null);
    try {
      await establecerAsignacionProyecto(pending.proyectoId, pending.usuarioId, pending.activo);
      setNotice(pending.activo ? 'Asignación activada correctamente.' : 'Asignación revocada correctamente.');
      setPending(null); await load();
    } catch (failure) { setSaveError(mensajeApi(failure)); }
    finally { sending.current = false; setSaving(false); }
  };
  const assignmentColumns: ErpColumn<AssignmentRow>[] = [
    { key: 'usuario', label: 'Usuario', value: r => r.usuario, render: r => <><strong>{r.usuario}</strong><small className="admin-cell-meta">{r.rol}</small></> },
    { key: 'proyecto', label: 'Proyecto', value: r => r.proyecto, render: r => r.proyecto },
    { key: 'activo', label: 'Participación', value: r => r.activo ? 1 : 0, render: r => <ErpStatusBadge tone={r.activo ? 'success' : 'neutral'}>{r.activo ? 'Activa' : 'Revocada'}</ErpStatusBadge> },
    { key: 'actions', label: 'Acciones', render: r => <button type="button" className="erp-button" disabled={saving || loading}
      aria-label={`${r.activo ? 'Revocar' : 'Reactivar'} asignación de ${r.usuario} a ${r.proyecto}`}
      onClick={() => { setSaveError(null); setPending({ ...r, activo: !r.activo }); }}>{r.activo ? 'Revocar' : 'Reactivar'}</button> },
  ];
  if (usuario?.rol !== 'ADMIN') return <ErpState kind="error" title="Acceso administrativo requerido" />;
  return <div className="erp-page">
    <ErpPageHeader title="Administración" module="Gestión" description="Proyectos, usuarios y participación dentro de tu empresa."
      actions={<button type="button" className="erp-button" disabled={loading || saving} onClick={() => void load()}>{loading ? 'Actualizando…' : 'Actualizar'}</button>} />
    <nav className="admin-tabs" aria-label="Secciones de administración">{[['proyectos','Proyectos'], ['asignaciones','Asignaciones'], ['usuarios','Usuarios']].map(([key,label]) =>
      <button type="button" key={key} className={`erp-button ${tab === key ? 'erp-button-primary' : ''}`} aria-current={tab === key ? 'page' : undefined}
        onClick={() => { const next = new URLSearchParams(params); next.set('tab', key); setParams(next); }}>{label}</button>)}</nav>
    {notice && <div role="status" className="admin-notice">{notice}</div>}
    {error && <ErpState kind="error" title="No se pudo actualizar la información" description={error} onRetry={() => void load()} />}
    {loading && !inventory ? <ErpState kind="loading" title="Cargando administración…" /> : inventory && <>
      {tab === 'proyectos' && <section className="erp-card">
        <ErpDataTable rows={inventory.proyectos} rowKey={p => p.id} caption={`${inventory.proyectos.length} proyectos en tu empresa`}
          searchLabel="Buscar proyectos" searchText={p => p.nombre} columns={[
            { key: 'nombre', label: 'Proyecto', value: p => p.nombre, render: p => <strong>{p.nombre}</strong> },
            { key: 'estado', label: 'Estado', value: p => p.estado, render: p => <ErpStatusBadge tone={p.estado === 'ACTIVO' ? 'success' : 'neutral'}>{p.estado}</ErpStatusBadge> },
            { key: 'participacion', label: 'Participación', value: p => p.sin_asignaciones ? 0 : 1, render: p => p.sin_asignaciones ? 'Sin asignaciones activas' : 'Con asignaciones activas' },
          ]} />
      </section>}
      {tab === 'asignaciones' && <>
        <ErpFormSection title="Asignar un proyecto" description="La participación permite acceder al proyecto dentro de los permisos que el usuario ya tiene.">
          <div className="admin-assignment-form">
            <ErpField label="Usuario"><select aria-label="Usuario para asignar" value={selectedUser} disabled={saving || loading} onChange={e => setSelectedUser(e.target.value)}>
              <option value="">Selecciona un usuario</option>{inventory.usuarios.filter(u => u.activo && u.rol !== 'PROVEEDOR').map(u => <option key={u.id} value={u.id}>{u.nombre} · {u.rol}</option>)}
            </select></ErpField>
            <ErpField label="Proyecto"><select aria-label="Proyecto para asignar" value={selectedProject} disabled={saving || loading} onChange={e => setSelectedProject(e.target.value)}>
              <option value="">Selecciona un proyecto</option>{inventory.proyectos.filter(p => p.estado === 'ACTIVO').map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}
            </select></ErpField>
            <button type="button" className="erp-button erp-button-primary" disabled={!selectedUser || !selectedProject || selectedActive || saving || loading} onClick={assign}>{selectedActive ? 'Ya tiene participación' : 'Asignar proyecto'}</button>
          </div>
        </ErpFormSection>
        <section className="erp-card"><ErpDataTable rows={rows} columns={assignmentColumns} rowKey={r => r.key} caption="Asignaciones de proyectos"
          searchLabel="Buscar usuario o proyecto" searchText={r => `${r.usuario} ${r.proyecto} ${r.rol}`} /></section>
      </>}
      {tab === 'usuarios' && <UsuariosAdministracion onBusy={busy => { if (!busy) void load(); }} />}
      {tab === 'usuarios' && <section className="erp-card">
        <ErpDataTable rows={inventory.usuarios} rowKey={u => u.id} caption="Participación de usuarios en proyectos" searchLabel="Buscar usuarios" searchText={u => `${u.nombre} ${u.username} ${u.rol}`} columns={[
          { key: 'nombre', label: 'Nombre', value: u => u.nombre, render: u => <strong>{u.nombre}</strong> },
          { key: 'username', label: 'Usuario', value: u => u.username, render: u => u.username },
          { key: 'rol', label: 'Rol', value: u => u.rol, render: u => u.rol },
          { key: 'activo', label: 'Estado', value: u => u.activo ? 1 : 0, render: u => <ErpStatusBadge tone={u.activo ? 'success' : 'neutral'}>{u.activo ? 'Activo' : 'Inactivo'}</ErpStatusBadge> },
          { key: 'participacion', label: 'Proyectos', render: u => u.sin_asignaciones ? 'Sin asignaciones activas' : 'Con participación activa' },
        ]} />
      </section>}
    </>}
    <ErpConfirmationDialog open={!!pending} title={pending?.activo ? 'Confirmar asignación' : 'Revocar participación'} busy={saving} destructive={!pending?.activo}
      confirmLabel={pending?.activo ? 'Confirmar asignación' : 'Revocar participación'} onCancel={() => { if (!saving) setPending(null); }} onConfirm={() => void save()}>
      {pending && <p>{pending.activo ? 'Asignar' : 'Revocar acceso al proyecto'} <strong>{pending.proyecto}</strong> {pending.activo ? 'a' : 'para'} <strong>{pending.usuario}</strong>.</p>}
      <p>Esta acción actualiza la participación y queda registrada en la auditoría.</p>
      {saveError && <ErpState kind="error" title="No se pudo guardar" description={saveError} />}
    </ErpConfirmationDialog>
  </div>;
}
