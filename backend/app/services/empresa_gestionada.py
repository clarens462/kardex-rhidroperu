from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models.empresa_gestionada import EmpresaGestionada
from app.services.auditoria import registrar_auditoria
from app.services.proyecto_scope import contexto_operativo_verificado


def empresa_para_proyecto(db, tenant_id, empresa_id):
    # Lock serializes assignment with deactivation; FK separately enforces tenant.
    empresa = db.scalar(select(EmpresaGestionada).where(
        EmpresaGestionada.id == empresa_id, EmpresaGestionada.tenant_id == tenant_id,
    ).with_for_update())
    if empresa is None or not empresa.activo:
        raise HTTPException(422, 'Selecciona una empresa responsable activa de tu tenant.')
    return empresa


def guardar_empresa(db, *, usuario_id, datos, empresa_id=None, estado=False):
    permiso = 'empresas.estado.editar' if estado else 'empresas.editar' if empresa_id is not None else 'empresas.crear'
    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo=permiso)
    if empresa_id is None:
        empresa = EmpresaGestionada(tenant_id=actor.tenant_id, **datos.model_dump())
        db.add(empresa)
    else:
        empresa = db.scalar(select(EmpresaGestionada).where(
            EmpresaGestionada.id == empresa_id, EmpresaGestionada.tenant_id == actor.tenant_id,
        ).with_for_update())
        if empresa is None:
            raise HTTPException(404, 'Empresa gestionada no encontrada.')
        for key, value in datos.model_dump().items():
            setattr(empresa, key, value)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, 'Nombre, código o empresa principal ya registrados en este tenant.') from exc
    registrar_auditoria(db=db, usuario_id=usuario_id, accion='GUARDAR_EMPRESA_GESTIONADA',
        entidad='EMPRESA_GESTIONADA', entidad_id=empresa.id, detalle=f'Empresa {empresa.nombre}; tipo={empresa.tipo}; activo={empresa.activo}')
    db.flush()
    return empresa
