"""Alta y baja de módulos por organización. Solo para el operador de la plataforma: ninguna ruta HTTP llama a este servicio."""
from sqlalchemy import text

MODULOS_CONTRATABLES = frozenset({'warehouse', 'gre', 'adjuntos', 'inventario_fisico', 'hse', 'portal_proveedores'})
DEPENDENCIAS = {'gre': 'warehouse', 'inventario_fisico': 'warehouse', 'hse': 'warehouse', 'portal_proveedores': 'warehouse', 'adjuntos': 'warehouse'}


def cambiar_modulo(conn, *, tenant_id, codigo, habilitado, operador, motivo):
    """Sin commit. La organización la indica el operador por su id; nada de esto llega desde un cliente."""
    if codigo not in MODULOS_CONTRATABLES:
        raise ValueError('MODULO_NO_CONTRATABLE')
    if not (operador or '').strip() or len((motivo or '').strip()) < 10:
        raise ValueError('OPERADOR_Y_MOTIVO_REQUERIDOS')
    if not conn.execute(text('SELECT EXISTS(SELECT 1 FROM tenants WHERE id=:t AND activo)'), dict(t=tenant_id)).scalar_one():
        raise ValueError('ORGANIZACION_NO_ACTIVA')
    modulo = conn.execute(text('SELECT id FROM modulos WHERE codigo=:c AND activo'), dict(c=codigo)).scalar_one_or_none()
    if modulo is None:
        raise ValueError('MODULO_NO_ACTIVO')
    requerido = DEPENDENCIAS.get(codigo)
    if habilitado and requerido and not conn.execute(text("""SELECT EXISTS(SELECT 1 FROM tenant_modulos tm JOIN modulos m ON m.id=tm.modulo_id
            WHERE tm.tenant_id=:t AND tm.habilitado AND m.codigo=:r)"""), dict(t=tenant_id, r=requerido)).scalar_one():
        raise ValueError(f'{codigo.upper()}_REQUIERE_MODULO_{requerido.upper()}')
    conn.execute(text("""INSERT INTO tenant_modulos(tenant_id,modulo_id,habilitado) VALUES(:t,:m,:h)
        ON CONFLICT (tenant_id,modulo_id) DO UPDATE SET habilitado=EXCLUDED.habilitado"""), dict(t=tenant_id, m=modulo, h=habilitado))
    conn.execute(text("""INSERT INTO auditoria(tenant_id,usuario_id,accion,entidad,entidad_id,detalle)
        VALUES(:t,NULL,'CAMBIAR_MODULO_ORGANIZACION','TENANT',:t,:d)"""), dict(t=tenant_id, d=f'modulo={codigo}; habilitado={habilitado}; operador={operador.strip()}; motivo={motivo.strip()}'))
