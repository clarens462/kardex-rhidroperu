"""Purchaser identity is explicit, tenant-scoped and frozen on the order."""
from fastapi import HTTPException
from sqlalchemy import select
from app.models.empresa_gestionada import EmpresaGestionada
from app.services.proyecto_scope import contexto_sesion_verificado
FIELDS=('razon_social','ruc','domicilio_fiscal','direccion_documentos')
SNAPSHOTS=('comprador_razon_social_snapshot','comprador_ruc_snapshot','comprador_domicilio_snapshot','comprador_direccion_documentos_snapshot')

def datos_fiscales(empresa):
    values={key:(getattr(empresa,key,None) or '').strip() for key in FIELDS}
    return values if all(values.values()) and len(values['ruc'])==11 and values['ruc'].isdigit() else None

def elegir_compradora(db,empresa_id):
    actor=contexto_sesion_verificado(db)
    empresa=db.scalar(select(EmpresaGestionada).where(EmpresaGestionada.id==empresa_id,EmpresaGestionada.tenant_id==actor.tenant_id,EmpresaGestionada.activo.is_(True)).with_for_update(read=True))
    datos=datos_fiscales(empresa) if empresa else None
    if not datos:raise HTTPException(422,'Selecciona una empresa compradora activa de tu organización con razón social, RUC, domicilio fiscal y dirección documental completos.')
    return dict(empresa_compradora_id=empresa.id,**dict(zip(SNAPSHOTS,(datos[key] for key in FIELDS))))

def snapshot_respuesta(orden):
    values={key:getattr(orden,col) for key,col in zip(FIELDS,SNAPSHOTS)}
    if orden.empresa_compradora_id is None:return None
    if not all(values.values()):raise HTTPException(409,'La instantánea fiscal de esta orden está incompleta. Solicita revisión; no se sustituirá por otra empresa.')
    return dict(id=orden.empresa_compradora_id,**values)

def perfil_pdf(orden):
    snapshot=orden.empresa_compradora
    if snapshot is None:raise HTTPException(409,'Esta orden histórica no tiene una instantánea fiscal. Conserva el documento original; no se puede regenerar automáticamente con datos actuales.')
    return dict(nombre=snapshot.razon_social,ruc=snapshot.ruc,domicilio=snapshot.domicilio_fiscal,direccion_documentos=snapshot.direccion_documentos,autor=snapshot.razon_social)
