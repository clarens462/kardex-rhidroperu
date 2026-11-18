from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Response,
)
from pydantic import BaseModel, ConfigDict, Field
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
from app.services import cuentas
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
        # Un ADMIN nuevo exige un administrador completo y recibe el paquete completo (cuentas.al_crear_usuario).
        cuentas.al_crear_usuario(db, usuario_actual, usuario)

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

    # Activar o desactivar a un administrador exige un administrador completo; nunca se desactiva al último.
    if usuario.rol == 'ADMIN':
        cuentas.exigir_admin_completo(db, usuario_actual, 'activar o desactivar a otro administrador')
        if datos.activo is False:
            cuentas.exigir_no_ultimo_admin(db, usuario)

    try:
        usuario.activo = datos.activo
        if datos.activo is False:
            cuentas.cerrar_sesiones(usuario)
        db.flush()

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

# =========================================================
# ROL, CONTRASEÑA Y CAPACIDADES DE UN USUARIO DE LA ORGANIZACIÓN
# (reglas en app/services/cuentas.py; siempre dentro del tenant de la sesión)
# =========================================================


class UsuarioRolActualizar(BaseModel):
    model_config = ConfigDict(extra='forbid')
    rol: str = Field(min_length=3, max_length=30)
    proveedor_id: int | None = Field(default=None, gt=0)


class CapacidadesUsuarioActualizar(BaseModel):
    model_config = ConfigDict(extra='forbid')
    codigos: list[str] = Field(max_length=20)


class ClaveTemporalRespuesta(BaseModel):
    usuario_id: int
    username: str
    clave_temporal: str
    aviso: str


def _confirmar(db):
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


@router.patch("/{usuario_id}/rol", response_model=UsuarioRespuesta)
def cambiar_rol_usuario(
    datos: UsuarioRolActualizar,
    usuario_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(requerir_permiso('usuarios.crear')),
):
    usuario = cuentas.cambiar_rol(db, usuario_actual, usuario_id, datos.rol, datos.proveedor_id)
    _confirmar(db)
    db.refresh(usuario)
    return usuario


@router.post("/{usuario_id}/restablecer-clave", response_model=ClaveTemporalRespuesta)
def restablecer_clave_usuario(
    response: Response,
    usuario_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(requerir_permiso('usuarios.estado.editar')),
):
    usuario, temporal = cuentas.restablecer_clave(db, usuario_actual, usuario_id)
    _confirmar(db)
    response.headers['Cache-Control'] = 'no-store'
    return ClaveTemporalRespuesta(usuario_id=usuario.id, username=usuario.username, clave_temporal=temporal,
                                  aviso='Se muestra una sola vez. El usuario deberá cambiarla al ingresar; sus sesiones abiertas se cerraron.')


@router.get("/{usuario_id}/capacidades")
def capacidades_usuario(
    usuario_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(requerir_permiso('usuarios.ver')),
):
    return cuentas.capacidades(db, usuario_actual, usuario_id)


@router.put("/{usuario_id}/capacidades")
def configurar_capacidades_usuario(
    datos: CapacidadesUsuarioActualizar,
    usuario_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    usuario_actual: Usuario = Depends(requerir_permiso('usuarios.crear')),
):
    resultado = cuentas.configurar_capacidades(db, usuario_actual, usuario_id, datos.codigos)
    _confirmar(db)
    return resultado
