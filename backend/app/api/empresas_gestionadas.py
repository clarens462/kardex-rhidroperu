from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.dependencies import requerir_permiso
from app.database.connection import get_db
from app.models.empresa_gestionada import EmpresaGestionada
from app.models.usuario import Usuario
from app.schemas.empresa_gestionada import EmpresaDatos, EmpresaEstado, EmpresaRespuesta
from app.services.empresa_gestionada import guardar_empresa
from app.services.permission import tiene_permiso

router = APIRouter(prefix='/api/empresas-gestionadas', tags=['Empresas gestionadas'])
LECTORES = ('ADMIN', 'ALMACEN', 'HSE', 'CONTABILIDAD', 'CONSULTA')


@router.get('', response_model=list[EmpresaRespuesta])
def listar_empresas(solo_activos: bool = Query(False), db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('proyectos.ver', roles_permitidos=LECTORES))):
    stmt = select(EmpresaGestionada).where(EmpresaGestionada.tenant_id == usuario.tenant_id)
    if solo_activos:
        stmt = stmt.where(EmpresaGestionada.activo.is_(True))
    return db.scalars(stmt.order_by(EmpresaGestionada.nombre, EmpresaGestionada.id)).all()


@router.get('/capacidades', response_model=dict[str, bool])
def capacidades_empresas(db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('proyectos.ver', roles_permitidos=LECTORES))):
    return {key: tiene_permiso(db, usuario, code) for key, code in (
        ('crear', 'empresas.crear'), ('editar', 'empresas.editar'), ('cambiar_estado', 'empresas.estado.editar'))}


def guardar(db, usuario, datos, empresa_id=None, estado=False):
    try:
        empresa = guardar_empresa(db, usuario_id=usuario.id, datos=datos, empresa_id=empresa_id, estado=estado)
        db.commit()
        db.refresh(empresa)
        return empresa
    except Exception:
        db.rollback()
        raise


@router.post('', response_model=EmpresaRespuesta, status_code=201)
def crear_empresa(datos: EmpresaDatos, db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('empresas.crear', roles_permitidos=LECTORES))):
    return guardar(db, usuario, datos)


@router.patch('/{empresa_id}', response_model=EmpresaRespuesta)
def editar_empresa(empresa_id: int, datos: EmpresaDatos, db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('empresas.editar', roles_permitidos=LECTORES))):
    return guardar(db, usuario, datos, empresa_id)


@router.patch('/{empresa_id}/estado', response_model=EmpresaRespuesta)
def estado_empresa(empresa_id: int, datos: EmpresaEstado, db: Session = Depends(get_db),
    usuario: Usuario = Depends(requerir_permiso('empresas.estado.editar', roles_permitidos=LECTORES))):
    return guardar(db, usuario, datos, empresa_id, estado=True)


# Additive operation: all historical routes/helpers above remain byte-for-byte intact.
from app.core.dependencies import obtener_usuario_actual
from app.schemas.empresa_ruc import EmpresaRucGuardar
from app.services.empresa_ruc import guardar_empresa_con_ruc


@router.post('/guardar-con-ruc', response_model=EmpresaRespuesta)
def guardar_con_ruc(datos: EmpresaRucGuardar, db: Session = Depends(get_db),
    usuario: Usuario = Depends(obtener_usuario_actual)):
    try:
        empresa = guardar_empresa_con_ruc(db, usuario_id=usuario.id, datos=datos, roles_permitidos=LECTORES)
        respuesta = EmpresaRespuesta.model_validate(empresa)
        db.commit()
        return respuesta
    except Exception:
        db.rollback()
        raise
