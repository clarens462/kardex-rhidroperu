"""RUC outside the frozen company service. Caller owns commit/rollback."""
import json
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from app.models.empresa_gestionada import EmpresaGestionada
from app.schemas.empresa_gestionada import EmpresaDatos
from app.services.auditoria import registrar_auditoria
from app.services.empresa_gestionada import guardar_empresa
from app.services.permission import resolver_rol_efectivo
from app.services.proyecto_scope import contexto_operativo_verificado


def guardar_empresa_con_ruc(db, *, usuario_id, datos, roles_permitidos):
    permiso = 'empresas.editar' if datos.empresa_id is not None else 'empresas.crear'
    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo=permiso)
    if resolver_rol_efectivo(db, actor) not in roles_permitidos:
        raise HTTPException(403, 'No tienes autorización para modificar empresas.')
    anterior = None
    if datos.empresa_id is not None:
        empresa = db.scalar(select(EmpresaGestionada).where(
            EmpresaGestionada.id == datos.empresa_id,
            EmpresaGestionada.tenant_id == actor.tenant_id,
        ).with_for_update().execution_options(populate_existing=True))
        if empresa is None:
            raise HTTPException(404, 'Empresa gestionada no encontrada.')
        if empresa.actualizado_en != datos.esperado_actualizado_en:
            raise HTTPException(409, 'Otra sesión modificó la empresa. Recarga y revisa tus cambios antes de guardar.')
        anterior = empresa.ruc
    # Never pass RUC/version/id to the historical service. Its source and DTO stay intact.
    historicos = EmpresaDatos(nombre=datos.nombre, codigo=datos.codigo, tipo=datos.tipo)
    empresa = guardar_empresa(db, usuario_id=usuario_id, datos=historicos, empresa_id=datos.empresa_id)
    empresa.ruc = datos.ruc
    # Solo cambia lo enviado: los clientes anteriores no borran estos datos.
    for campo in ('razon_social', 'domicilio_fiscal', 'direccion_documentos'):
        if campo in datos.model_fields_set:
            setattr(empresa, campo, (getattr(datos, campo) or '').strip() or None)
    # clock_timestamp advances even after waiting for another transaction's row lock.
    empresa.actualizado_en = func.clock_timestamp()
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, 'El RUC ya está registrado en este tenant o no es válido.') from exc
    if anterior != datos.ruc:
        registrar_auditoria(db=db, usuario_id=actor.id, accion='ACTUALIZAR_RUC_EMPRESA',
            entidad='EMPRESA_GESTIONADA', entidad_id=empresa.id,
            detalle=json.dumps(dict(tenant_id=actor.tenant_id, anterior=anterior, ruc=datos.ruc), ensure_ascii=False))
        db.flush()
    return empresa
