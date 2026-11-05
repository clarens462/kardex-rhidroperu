from collections.abc import Callable

from fastapi import (
    Depends,
    HTTPException,
    Request,
)
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.orm import Session

from app.core.security import (
    decodificar_access_token,
)
from app.database.connection import get_db
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario
from app.services.permission import contexto_permiso_catalogo, resolver_rol_efectivo, tiene_permiso


bearer_scheme = HTTPBearer(
    auto_error=False,
)


def obtener_usuario_actual(
    request: Request,
    credentials: HTTPAuthorizationCredentials
    | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    """
    Obtiene el usuario autenticado desde
    el token Bearer JWT.
    """

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail=(
                "Se requiere autenticación."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    if (
        credentials.scheme.lower()
        != "bearer"
    ):
        raise HTTPException(
            status_code=401,
            detail=(
                "Esquema de autenticación inválido."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    token = credentials.credentials

    try:
        payload = (
            decodificar_access_token(
                token
            )
        )

        usuario_id = int(
            payload["sub"]
        )

    except (
        ValueError,
        TypeError,
        KeyError,
    ):
        raise HTTPException(
            status_code=401,
            detail=(
                "Token inválido o expirado."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    usuario = db.get(
        Usuario,
        usuario_id,
    )

    if usuario is None:
        raise HTTPException(
            status_code=401,
            detail=(
                "El usuario del token "
                "ya no existe."
            ),
            headers={
                "WWW-Authenticate": "Bearer"
            },
        )

    if not usuario.activo:
        raise HTTPException(
            status_code=403,
            detail=(
                "El usuario se encuentra inactivo."
            ),
        )

    try:
        rol = resolver_rol_efectivo(db, usuario)
    except ValueError:
        raise HTTPException(status_code=403, detail="Identidad organizacional invalida.")

    # All current historical business data belongs to the verified RHIDROPERU
    # operating tenant. Other modules still contain resources without company
    # ownership. Fail closed for new companies until those modules are isolated;
    # direct grants cannot expose RHidroperu data through an untenantized route.
    # Only the independently verified core/project surfaces are enabled there.
    endpoint = request.scope.get('endpoint')
    module = getattr(endpoint, '__module__', '')
    if module not in {'app.api.auth', 'app.api.usuarios', 'app.api.proyectos', 'app.api.empresas_gestionadas', 'app.api.tenant_profile', 'app.api.roles_definiciones'}:
        from sqlalchemy import text
        tenant_code = db.execute(text('SELECT codigo FROM public.tenants WHERE id=:id'), {'id': usuario.tenant_id}).scalar_one()
        from app.services.proyecto_scope import endpoint_empresarial_habilitado
        if tenant_code != 'RHIDROPERU' and not endpoint_empresarial_habilitado(db,usuario,endpoint):
            raise HTTPException(status_code=403, detail='El modulo requiere aislamiento empresarial antes de habilitarse para esta empresa.')

    from app.services.proyecto_scope import configurar_scope_proyectos
    configurar_scope_proyectos(db, usuario, rol)

    return usuario


def requerir_roles(
    *roles_permitidos: str,
) -> Callable:
    """
    Crea una dependencia para restringir
    endpoints según rol.

    Ejemplo:

    Depends(
        requerir_roles(
            "ADMIN",
            "ALMACEN",
        )
    )
    """

    roles = {
        rol.strip().upper()
        for rol in roles_permitidos
    }

    def verificar_rol(
        usuario: Usuario = Depends(
            obtener_usuario_actual
        ),
        db: Session = Depends(get_db),
    ) -> Usuario:
        try:
            rol = resolver_rol_efectivo(db, usuario)
        except ValueError:
            raise HTTPException(status_code=403, detail="Identidad organizacional invalida.")

        if rol not in roles:
            raise HTTPException(
                status_code=403,
                detail=(
                    "No tiene permisos "
                    "para realizar esta operación."
                ),
            )

        return usuario

    return verificar_rol

def requerir_permiso(
    permiso_codigo: str,
    *,
    roles_permitidos: tuple[str, ...] | None = None,
    validar_query_antes: bool = False,
) -> Callable:
    """
    Crea una dependencia basada en permisos.
    """

    codigo = (
        permiso_codigo
        .strip()
        .lower()
    )

    if not codigo:
        raise ValueError(
            "permiso_codigo no puede estar vacio."
        )

    def verificar_permiso(
        db: Session = Depends(
            get_db
        ),
        usuario: Usuario = Depends(
            obtener_usuario_actual
        ),
    ) -> Usuario:

        from app.services.autorizacion_v2 import decidir
        decision_v2 = decidir(db, usuario, codigo)
        permitido = decision_v2 if decision_v2 is not None else tiene_permiso(
            db=db,
            usuario=usuario,
            permiso_codigo=codigo,
            **contexto_permiso_catalogo(db, usuario, codigo),
        )

        # Existing permission routes are internal ERP operations; the external
        # supplier portal has its separate verified PROVEEDOR dependency.
        # A direct grant cannot turn that external identity into an internal
        # operator. Future supplier capabilities require an explicit role bound.
        if permitido:
            try:
                rol = resolver_rol_efectivo(db, usuario)
            except ValueError:
                permitido = False
            else:
                proveedor_explicito = roles_permitidos is not None and 'PROVEEDOR' in {
                    r.strip().upper() for r in roles_permitidos}
                if rol == 'PROVEEDOR' and not proveedor_explicito:
                    permitido = False

        if not permitido:
            raise HTTPException(
                status_code=403,
                detail=(
                    "No tiene permisos "
                    "para realizar esta operación."
                ),
            )

        return usuario

    if roles_permitidos is None:
        if validar_query_antes:
            raise ValueError("La precedencia de query requiere una frontera de roles.")
        return verificar_permiso

    frontera = requerir_roles(*roles_permitidos)

    def verificar_compuesto(
        request: Request,
        db: Session = Depends(get_db),
        usuario: Usuario = Depends(frontera),
    ) -> Usuario:
        if validar_query_antes:
            # Same registered query fields/parser as FastAPI 0.141.1. Raise once
            # before permission evaluation to retain the historical 422 body.
            from fastapi.dependencies.utils import get_dependant, request_params_to_args
            from fastapi.exceptions import RequestValidationError

            fields = get_dependant(path=request.scope['path'], call=request.scope['endpoint']).query_params
            _, errors = request_params_to_args(fields, request.query_params)
            if errors:
                raise RequestValidationError(errors)
        return verificar_permiso(db=db, usuario=usuario)

    return verificar_compuesto

def requerir_usuario_proveedor(
    usuario: Usuario = Depends(
        requerir_roles("PROVEEDOR")
    ),
    db: Session = Depends(get_db),
) -> Usuario:
    if usuario.proveedor_id is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "El usuario proveedor no tiene "
                "un proveedor asociado."
            ),
        )

    proveedor = db.get(
        Proveedor,
        usuario.proveedor_id,
    )

    if proveedor is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "El proveedor asociado "
                "ya no existe."
            ),
        )

    if proveedor.estado.strip().upper() != "ACTIVO":
        raise HTTPException(
            status_code=403,
            detail=(
                "El proveedor asociado "
                "se encuentra inactivo."
            ),
        )

    return usuario
