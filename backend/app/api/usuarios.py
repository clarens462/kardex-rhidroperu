from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from pydantic import BaseModel
from app.models.authorization import AreaOrganizacional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import requerir_roles
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.usuario import (
    UsuarioCrear,
    UsuarioEstadoActualizar,
    UsuarioRespuesta,
)
from app.services.auditoria import registrar_auditoria
from app.services.usuario import crear_usuario
from app.core.dependencies import requerir_permiso


router = APIRouter(
    prefix="/api/usuarios",
    tags=["Usuarios"],
)


def _tenant_actual(
    usuario_actual: Usuario,
) -> int:
    if usuario_actual.tenant_id is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El usuario autenticado no tiene "
                "tenant asignado."
            ),
        )

    return int(
        usuario_actual.tenant_id
    )


class AreaUsuarioRespuesta(BaseModel):
    id: int
    codigo: str
    nombre: str


@router.get('/areas-organizacionales', response_model=list[AreaUsuarioRespuesta])
def listar_areas_usuario(
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(requerir_permiso('usuarios.crear')),
):
    # Same authority as account creation; request parameters never choose the tenant.
    tenant_id = _tenant_actual(usuario_actual)
    return db.execute(select(AreaOrganizacional.id, AreaOrganizacional.codigo, AreaOrganizacional.nombre)
        .where(AreaOrganizacional.tenant_id == tenant_id, AreaOrganizacional.activo.is_(True))
        .order_by(AreaOrganizacional.nombre, AreaOrganizacional.id)).mappings().all()


# =========================================================
# LISTAR USUARIOS
# SOLO ADMIN
# MISMO TENANT
# =========================================================


@router.get(
    "",
    response_model=list[UsuarioRespuesta],
)
def listar_usuarios(
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso('usuarios.ver')
    ),
):
    tenant_id = _tenant_actual(
        usuario_actual
    )

    usuarios = db.scalars(
        select(Usuario)
        .where(
            Usuario.tenant_id
            == tenant_id
        )
        .order_by(
            Usuario.nombre,
            Usuario.id,
        )
    ).all()

    return usuarios


# =========================================================
# CREAR USUARIO
# SOLO ADMIN
# MISMO TENANT DEL ADMIN
# =========================================================


@router.post(
    "",
    response_model=UsuarioRespuesta,
    status_code=201,
)
def registrar_usuario(
    datos: UsuarioCrear,
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso('usuarios.crear')
    ),
):
    tenant_id = _tenant_actual(
        usuario_actual
    )

    try:
        usuario = crear_usuario(
            db=db,
            datos=datos,
            tenant_id=tenant_id,
        )

        registrar_auditoria(
            db=db,
            usuario_id=usuario_actual.id,
            accion="CREAR_USUARIO",
            entidad="USUARIO",
            entidad_id=usuario.id,
            detalle=(
                f"Creado usuario {usuario.username} "
                f"con rol {usuario.rol}, "
                f"tenant_id {usuario.tenant_id}, "
                f"area_id "
                f"{usuario.area_organizacional_id}, "
                f"rol_id {usuario.rol_id}"
            ),
        )

        db.commit()

        db.refresh(usuario)

        return usuario

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# =========================================================
# ACTIVAR / DESACTIVAR USUARIO
# SOLO ADMIN
# MISMO TENANT
# =========================================================


@router.patch(
    "/{usuario_id}/estado",
    response_model=UsuarioRespuesta,
)
def cambiar_estado_usuario(
    usuario_id: int,
    datos: UsuarioEstadoActualizar,
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(
        requerir_permiso('usuarios.estado.editar')
    ),
):
    tenant_id = _tenant_actual(
        usuario_actual
    )

    usuario = db.scalar(
        select(Usuario)
        .where(
            Usuario.id
            == usuario_id,
            Usuario.tenant_id
            == tenant_id,
        )
    )

    if usuario is None:
        raise HTTPException(
            status_code=404,
            detail="Usuario no encontrado.",
        )

    # -----------------------------------------------------
    # EVITAR QUE UN ADMIN SE DESACTIVE A SI MISMO
    # -----------------------------------------------------

    if (
        usuario.id == usuario_actual.id
        and datos.activo is False
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "No puede desactivar "
                "su propio usuario."
            ),
        )

    estado_anterior = usuario.activo

    # -----------------------------------------------------
    # SI YA TIENE EL ESTADO SOLICITADO
    # -----------------------------------------------------

    if estado_anterior == datos.activo:
        return usuario

    try:
        usuario.activo = datos.activo

        registrar_auditoria(
            db=db,
            usuario_id=usuario_actual.id,
            accion=(
                "ACTIVAR_USUARIO"
                if datos.activo
                else "DESACTIVAR_USUARIO"
            ),
            entidad="USUARIO",
            entidad_id=usuario.id,
            detalle=(
                f"Usuario {usuario.username}: "
                f"activo {estado_anterior} "
                f"-> {datos.activo}"
            ),
        )

        db.commit()

        db.refresh(usuario)

        return usuario

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise