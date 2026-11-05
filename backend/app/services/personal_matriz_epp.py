from app.services.proyecto_scope import contexto_operativo_verificado,contexto_sesion_verificado
from datetime import date
from sqlalchemy import text

from fastapi import HTTPException

from sqlalchemy import (
    func,
    select,
)

from sqlalchemy.orm import Session

from app.models.cargo import Cargo
from app.models.matriz_epp import (
    MatrizEPP,
    MatrizEPPDetalle,
)
from app.models.tipo_epp import TipoEPP
from app.models.trabajador import Trabajador

from app.schemas.personal_matriz_epp import (
    CargoActualizar,
    CargoCrear,
    CargoRespuesta,
    MatrizEPPActualizar,
    MatrizEPPCrear,
    MatrizEPPDetalleActualizar,
    MatrizEPPDetalleCrear,
    MatrizEPPDetalleRespuesta,
    MatrizEPPRespuesta,
    TrabajadorActualizar,
    TrabajadorCrear,
    TrabajadorRespuesta,
)

from app.services.auditoria import (
    registrar_auditoria,
)
from app.services.vida_util_epp import (
    validar_vida_util,
)


# =========================================================
# UTILIDADES
# =========================================================


def _texto(
    valor: str | None,
) -> str | None:
    if valor is None:
        return None

    valor = valor.strip()

    return valor or None


def _validar_vida_util(
    valor: int | None,
    unidad: str | None,
) -> tuple[int | None, str | None]:
    try:
        return validar_vida_util(
            valor,
            unidad,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


# =========================================================
# CARGOS
# =========================================================


def _obtener_cargo(
    db: Session,
    cargo_id: int,
    bloquear: bool = False,
) -> Cargo:

    stmt = select(Cargo).where(
        Cargo.id == cargo_id
    )

    if bloquear:
        stmt = stmt.with_for_update()

    cargo = db.scalar(stmt)

    if cargo is None:
        raise HTTPException(
            status_code=404,
            detail="Cargo no encontrado.",
        )

    return cargo


def _respuesta_cargo(
    db: Session,
    cargo: Cargo,
) -> CargoRespuesta:

    trabajadores = db.scalar(
        select(
            func.count(Trabajador.id)
        )
        .where(
            Trabajador.cargo_id
            == cargo.id,
            Trabajador.activo.is_(True),
        )
    ) or 0

    matrices = db.scalar(
        select(
            func.count(MatrizEPP.id)
        )
        .where(
            MatrizEPP.cargo_id
            == cargo.id,
            MatrizEPP.activo.is_(True),
        )
    ) or 0

    return CargoRespuesta(
        id=cargo.id,
        nombre=cargo.nombre,
        descripcion=cargo.descripcion,
        activo=cargo.activo,
        total_trabajadores_activos=(
            trabajadores
        ),
        total_matrices_activas=matrices,
    )


def crear_cargo(
    db: Session,
    datos: CargoCrear,
    usuario_id: int,
) -> CargoRespuesta:

    actor = contexto_operativo_verificado(db,usuario_id,permiso_codigo='cargos.crear')
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'), {'key':f'PERSONAL:{actor.tenant_id}'})
    nombre = datos.nombre.strip()

    duplicado = db.scalar(
        select(Cargo.id)
        .where(
            func.lower(Cargo.nombre)
            == nombre.lower()
        )
    )

    if duplicado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un cargo "
                "con ese nombre."
            ),
        )

    cargo = Cargo(
        nombre=nombre,
        descripcion=_texto(
            datos.descripcion
        ),
        activo=True,
    )

    db.add(cargo)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_CARGO",
        entidad="CARGO",
        entidad_id=cargo.id,
        detalle=(
            f"Creado cargo {cargo.nombre}"
        ),
    )

    db.flush()

    return _respuesta_cargo(
        db,
        cargo,
    )


def listar_cargos(
    db: Session,
    solo_activos: bool = True,
) -> list[CargoRespuesta]:

    contexto_sesion_verificado(db,permiso_codigo='cargos.ver')
    stmt = select(Cargo)

    if solo_activos:
        stmt = stmt.where(
            Cargo.activo.is_(True)
        )

    stmt = stmt.order_by(
        Cargo.nombre,
        Cargo.id,
    )

    cargos = db.scalars(stmt).all()

    return [
        _respuesta_cargo(
            db,
            cargo,
        )
        for cargo in cargos
    ]


def actualizar_cargo(
    db: Session,
    cargo_id: int,
    datos: CargoActualizar,
    usuario_id: int,
) -> CargoRespuesta:

    actor = contexto_operativo_verificado(db,usuario_id,permiso_codigo='cargos.editar')
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'), {'key':f'PERSONAL:{actor.tenant_id}'})
    cargo = _obtener_cargo(
        db,
        cargo_id,
        bloquear=True,
    )

    cambios = datos.model_dump(
        exclude_unset=True
    )

    if "nombre" in cambios:
        nombre = cambios[
            "nombre"
        ].strip()

        duplicado = db.scalar(
            select(Cargo.id)
            .where(
                func.lower(Cargo.nombre)
                == nombre.lower(),
                Cargo.id != cargo.id,
            )
        )

        if duplicado is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe otro cargo "
                    "con ese nombre."
                ),
            )

        cargo.nombre = nombre

    if "descripcion" in cambios:
        cargo.descripcion = _texto(
            cambios["descripcion"]
        )

    if "activo" in cambios:

        if (
            cambios["activo"] is False
            and cargo.activo
        ):
            trabajador_activo = db.scalar(
                select(Trabajador.id)
                .where(
                    Trabajador.cargo_id
                    == cargo.id,
                    Trabajador.activo.is_(True),
                )
                .limit(1)
            )

            if trabajador_activo is not None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "No puede desactivar el cargo "
                        "mientras tenga trabajadores "
                        "activos asignados."
                    ),
                )

            matriz_activa = db.scalar(
                select(MatrizEPP.id)
                .where(
                    MatrizEPP.cargo_id
                    == cargo.id,
                    MatrizEPP.activo.is_(True),
                )
                .limit(1)
            )

            if matriz_activa is not None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "No puede desactivar el cargo "
                        "mientras tenga matrices EPP "
                        "activas."
                    ),
                )

        cargo.activo = cambios["activo"]

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ACTUALIZAR_CARGO",
        entidad="CARGO",
        entidad_id=cargo.id,
        detalle=(
            f"Actualizado cargo {cargo.nombre}"
        ),
    )

    db.flush()

    return _respuesta_cargo(
        db,
        cargo,
    )


# =========================================================
# TRABAJADORES
# =========================================================


def _validar_documento_unico(
    db: Session,
    documento: str | None,
    trabajador_excluir_id: int | None = None,
) -> str | None:

    documento = _texto(documento)

    if documento is None:
        return None

    stmt = select(
        Trabajador.id
    ).where(
        Trabajador.documento
        == documento
    )

    if trabajador_excluir_id is not None:
        stmt = stmt.where(
            Trabajador.id
            != trabajador_excluir_id
        )

    existente = db.scalar(stmt)

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un trabajador "
                "con ese documento."
            ),
        )

    return documento


def _respuesta_trabajador(
    trabajador: Trabajador,
    cargo: Cargo | None,
) -> TrabajadorRespuesta:

    return TrabajadorRespuesta(
        id=trabajador.id,
        documento=trabajador.documento,
        nombre_completo=(
            trabajador.nombre_completo
        ),
        cargo_id=trabajador.cargo_id,
        cargo=(
            cargo.nombre
            if cargo is not None
            else None
        ),
        area=trabajador.area,
        telefono=trabajador.telefono,
        fecha_ingreso=(
            trabajador.fecha_ingreso
        ),
        observacion=(
            trabajador.observacion
        ),
        activo=trabajador.activo,
    )


def crear_trabajador(
    db: Session,
    datos: TrabajadorCrear,
    usuario_id: int,
) -> TrabajadorRespuesta:

    actor = contexto_operativo_verificado(db,usuario_id,permiso_codigo='trabajadores.crear')
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'), {'key':f'PERSONAL:{actor.tenant_id}'})
    cargo = None

    if datos.cargo_id is not None:
        cargo = _obtener_cargo(
            db,
            datos.cargo_id,
            bloquear=True,
        )

        if not cargo.activo:
            raise HTTPException(
                status_code=400,
                detail=(
                    "El cargo seleccionado "
                    "esta inactivo."
                ),
            )

    documento = (
        _validar_documento_unico(
            db,
            datos.documento,
        )
    )

    trabajador = Trabajador(
        documento=documento,
        nombre_completo=(
            datos.nombre_completo.strip()
        ),
        cargo_id=(
            cargo.id
            if cargo is not None
            else None
        ),
        area=_texto(datos.area),
        telefono=_texto(
            datos.telefono
        ),
        fecha_ingreso=(
            datos.fecha_ingreso
        ),
        observacion=_texto(
            datos.observacion
        ),
        activo=True,
    )

    db.add(trabajador)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_TRABAJADOR",
        entidad="TRABAJADOR",
        entidad_id=trabajador.id,
        detalle=(
            f"Creado trabajador "
            f"{trabajador.nombre_completo}"
        ),
    )

    db.flush()

    return _respuesta_trabajador(
        trabajador,
        cargo,
    )


def listar_trabajadores(
    db: Session,
    cargo_id: int | None = None,
    solo_activos: bool = True,
) -> list[TrabajadorRespuesta]:

    contexto_sesion_verificado(db,permiso_codigo='trabajadores.ver')
    stmt = (
        select(
            Trabajador,
            Cargo,
        )
        .outerjoin(
            Cargo,
            Cargo.id
            == Trabajador.cargo_id,
        )
    )

    if cargo_id is not None:
        stmt = stmt.where(
            Trabajador.cargo_id
            == cargo_id
        )

    if solo_activos:
        stmt = stmt.where(
            Trabajador.activo.is_(True)
        )

    stmt = stmt.order_by(
        Trabajador.nombre_completo,
        Trabajador.id,
    )

    filas = db.execute(stmt).all()

    return [
        _respuesta_trabajador(
            trabajador,
            cargo,
        )
        for trabajador, cargo
        in filas
    ]


def actualizar_trabajador(
    db: Session,
    trabajador_id: int,
    datos: TrabajadorActualizar,
    usuario_id: int,
) -> TrabajadorRespuesta:

    actor = contexto_operativo_verificado(db,usuario_id,permiso_codigo='trabajadores.editar')
    db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'), {'key':f'PERSONAL:{actor.tenant_id}'})
    trabajador = db.scalar(
        select(Trabajador)
        .where(
            Trabajador.id
            == trabajador_id
        )
        .with_for_update()
    )

    if trabajador is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Trabajador no encontrado."
            ),
        )

    cambios = datos.model_dump(
        exclude_unset=True
    )

    if "documento" in cambios:
        trabajador.documento = (
            _validar_documento_unico(
                db=db,
                documento=(
                    cambios["documento"]
                ),
                trabajador_excluir_id=(
                    trabajador.id
                ),
            )
        )

    if "nombre_completo" in cambios:
        trabajador.nombre_completo = (
            cambios[
                "nombre_completo"
            ].strip()
        )

    if "cargo_id" in cambios:

        cargo_id = cambios[
            "cargo_id"
        ]

        if cargo_id is None:
            trabajador.cargo_id = None

        else:
            cargo = _obtener_cargo(
                db,
                cargo_id,
                bloquear=True,
            )

            if not cargo.activo:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "El cargo seleccionado "
                        "esta inactivo."
                    ),
                )

            trabajador.cargo_id = (
                cargo.id
            )

    if "area" in cambios:
        trabajador.area = _texto(
            cambios["area"]
        )

    if "telefono" in cambios:
        trabajador.telefono = _texto(
            cambios["telefono"]
        )

    if "fecha_ingreso" in cambios:
        trabajador.fecha_ingreso = (
            cambios["fecha_ingreso"]
        )

    if "observacion" in cambios:
        trabajador.observacion = _texto(
            cambios["observacion"]
        )

    if "activo" in cambios:
        trabajador.activo = (
            cambios["activo"]
        )

    db.flush()

    cargo = None

    if trabajador.cargo_id is not None:
        cargo = db.get(
            Cargo,
            trabajador.cargo_id,
        )

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ACTUALIZAR_TRABAJADOR",
        entidad="TRABAJADOR",
        entidad_id=trabajador.id,
        detalle=(
            f"Actualizado trabajador "
            f"{trabajador.nombre_completo}"
        ),
    )

    db.flush()

    return _respuesta_trabajador(
        trabajador,
        cargo,
    )


# =========================================================
# MATRICES
# =========================================================


def _validar_fechas_matriz(
    desde: date | None,
    hasta: date | None,
):
    if (
        desde is not None
        and hasta is not None
        and hasta < desde
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "La vigencia hasta no puede "
                "ser anterior a la vigencia desde."
            ),
        )


def _rangos_superpuestos(
    desde_a: date | None,
    hasta_a: date | None,
    desde_b: date | None,
    hasta_b: date | None,
) -> bool:

    # None se interpreta como infinito
    # hacia el pasado/futuro.

    if (
        hasta_a is not None
        and desde_b is not None
        and hasta_a < desde_b
    ):
        return False

    if (
        hasta_b is not None
        and desde_a is not None
        and hasta_b < desde_a
    ):
        return False

    return True


def _validar_no_superposicion(
    db: Session,
    cargo_id: int,
    vigencia_desde: date | None,
    vigencia_hasta: date | None,
    matriz_excluir_id: int | None = None,
):
    stmt = select(
        MatrizEPP
    ).where(
        MatrizEPP.cargo_id
        == cargo_id,
        MatrizEPP.activo.is_(True),
    )

    if matriz_excluir_id is not None:
        stmt = stmt.where(
            MatrizEPP.id
            != matriz_excluir_id
        )

    matrices = db.scalars(
        stmt
    ).all()

    for matriz in matrices:

        if _rangos_superpuestos(
            vigencia_desde,
            vigencia_hasta,
            matriz.vigencia_desde,
            matriz.vigencia_hasta,
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "La vigencia de la matriz "
                    "se superpone con otra matriz "
                    "EPP activa del mismo cargo: "
                    f"{matriz.nombre}."
                ),
            )


def _obtener_tipo_epp_activo(
    db: Session,
    tipo_epp_id: int,
) -> TipoEPP:

    tipo = db.scalar(
        select(TipoEPP)
        .where(
            TipoEPP.id
            == tipo_epp_id
        )
        .with_for_update()
    )

    if tipo is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Tipo EPP no encontrado."
            ),
        )

    if not tipo.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                "El tipo EPP esta inactivo."
            ),
        )

    return tipo


def _respuesta_matriz(
    db: Session,
    matriz: MatrizEPP,
) -> MatrizEPPRespuesta:

    cargo = db.get(
        Cargo,
        matriz.cargo_id,
    )

    filas = db.execute(
        select(
            MatrizEPPDetalle,
            TipoEPP,
        )
        .join(
            TipoEPP,
            TipoEPP.id
            == MatrizEPPDetalle.tipo_epp_id,
        )
        .where(
            MatrizEPPDetalle.matriz_epp_id
            == matriz.id
        )
        .order_by(
            TipoEPP.nombre,
            MatrizEPPDetalle.id,
        )
    ).all()

    detalles = []

    for detalle, tipo in filas:
        detalles.append(
            MatrizEPPDetalleRespuesta(
                id=detalle.id,
                tipo_epp_id=tipo.id,
                tipo_epp_codigo=(
                    tipo.codigo
                ),
                tipo_epp=tipo.nombre,
                categoria=tipo.categoria,
                cantidad_requerida=(
                    detalle.cantidad_requerida
                ),
                vida_util_valor=(
                    detalle.vida_util_valor
                ),
                vida_util_unidad=(
                    detalle.vida_util_unidad
                ),
                vida_util_general_valor=(
                    tipo.vida_util_valor
                ),
                vida_util_general_unidad=(
                    tipo.vida_util_unidad
                ),
                obligatorio=(
                    detalle.obligatorio
                ),
                observacion=(
                    detalle.observacion
                ),
            )
        )

    return MatrizEPPRespuesta(
        id=matriz.id,
        cargo_id=matriz.cargo_id,
        cargo=(
            cargo.nombre
            if cargo is not None
            else "CARGO NO DISPONIBLE"
        ),
        nombre=matriz.nombre,
        vigencia_desde=(
            matriz.vigencia_desde
        ),
        vigencia_hasta=(
            matriz.vigencia_hasta
        ),
        observacion=(
            matriz.observacion
        ),
        activo=matriz.activo,
        total_detalles=len(detalles),
        detalles=detalles,
    )


def crear_matriz_epp(
    db: Session,
    datos: MatrizEPPCrear,
    usuario_id: int,
) -> MatrizEPPRespuesta:

    contexto_operativo_verificado(db,usuario_id,permiso_codigo='matrices.crear')
    cargo = _obtener_cargo(
        db,
        datos.cargo_id,
        bloquear=True,
    )

    if not cargo.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                "El cargo esta inactivo."
            ),
        )

    _validar_fechas_matriz(
        datos.vigencia_desde,
        datos.vigencia_hasta,
    )

    if datos.activo:
        _validar_no_superposicion(
            db=db,
            cargo_id=cargo.id,
            vigencia_desde=(
                datos.vigencia_desde
            ),
            vigencia_hasta=(
                datos.vigencia_hasta
            ),
        )

    ids_tipo = [
        d.tipo_epp_id
        for d in datos.detalles
    ]

    if len(ids_tipo) != len(
        set(ids_tipo)
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "No puede repetir un tipo EPP "
                "dentro de la misma matriz."
            ),
        )

    tipos = {}

    for tipo_id in sorted(ids_tipo):
        tipos[tipo_id] = (
            _obtener_tipo_epp_activo(
                db,
                tipo_id,
            )
        )

    vidas_utiles = {}

    for entrada in datos.detalles:
        vidas_utiles[
            entrada.tipo_epp_id
        ] = _validar_vida_util(
            entrada.vida_util_valor,
            entrada.vida_util_unidad,
        )

    matriz = MatrizEPP(
        cargo_id=cargo.id,
        nombre=datos.nombre.strip(),
        vigencia_desde=(
            datos.vigencia_desde
        ),
        vigencia_hasta=(
            datos.vigencia_hasta
        ),
        observacion=_texto(
            datos.observacion
        ),
        activo=datos.activo,
    )

    db.add(matriz)
    db.flush()

    for entrada in datos.detalles:

        (
            vida_util_valor,
            vida_util_unidad,
        ) = vidas_utiles[
            entrada.tipo_epp_id
        ]

        detalle = MatrizEPPDetalle(
            matriz_epp_id=matriz.id,
            tipo_epp_id=(
                entrada.tipo_epp_id
            ),
            cantidad_requerida=(
                entrada.cantidad_requerida
            ),
            vida_util_valor=(
                vida_util_valor
            ),
            vida_util_unidad=(
                vida_util_unidad
            ),
            obligatorio=(
                entrada.obligatorio
            ),
            observacion=_texto(
                entrada.observacion
            ),
        )

        db.add(detalle)

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_MATRIZ_EPP",
        entidad="MATRIZ_EPP",
        entidad_id=matriz.id,
        detalle=(
            f"Creada matriz EPP "
            f"{matriz.nombre} para "
            f"{cargo.nombre}"
        ),
    )

    db.flush()

    return _respuesta_matriz(
        db,
        matriz,
    )


def listar_matrices_epp(
    db: Session,
    cargo_id: int | None = None,
    solo_activas: bool = False,
) -> list[MatrizEPPRespuesta]:

    contexto_sesion_verificado(db,permiso_codigo='matrices.ver')
    stmt = select(MatrizEPP)

    if cargo_id is not None:
        stmt = stmt.where(
            MatrizEPP.cargo_id
            == cargo_id
        )

    if solo_activas:
        stmt = stmt.where(
            MatrizEPP.activo.is_(True)
        )

    stmt = stmt.order_by(
        MatrizEPP.cargo_id,
        MatrizEPP.vigencia_desde.desc(),
        MatrizEPP.id.desc(),
    )

    matrices = db.scalars(
        stmt
    ).all()

    return [
        _respuesta_matriz(
            db,
            matriz,
        )
        for matriz in matrices
    ]


def actualizar_matriz_epp(
    db: Session,
    matriz_id: int,
    datos: MatrizEPPActualizar,
    usuario_id: int,
) -> MatrizEPPRespuesta:

    contexto_operativo_verificado(db,usuario_id,permiso_codigo='matrices.editar')
    matriz = db.scalar(
        select(MatrizEPP)
        .where(
            MatrizEPP.id
            == matriz_id
        )
        .with_for_update()
    )

    if matriz is None:
        raise HTTPException(
            status_code=404,
            detail="Matriz EPP no encontrada.",
        )

    cambios = datos.model_dump(
        exclude_unset=True
    )

    nuevo_desde = (
        cambios.get(
            "vigencia_desde",
            matriz.vigencia_desde,
        )
    )

    nuevo_hasta = (
        cambios.get(
            "vigencia_hasta",
            matriz.vigencia_hasta,
        )
    )

    nuevo_activo = (
        cambios.get(
            "activo",
            matriz.activo,
        )
    )

    _validar_fechas_matriz(
        nuevo_desde,
        nuevo_hasta,
    )

    if nuevo_activo:
        _validar_no_superposicion(
            db=db,
            cargo_id=matriz.cargo_id,
            vigencia_desde=nuevo_desde,
            vigencia_hasta=nuevo_hasta,
            matriz_excluir_id=matriz.id,
        )

    if "nombre" in cambios:
        matriz.nombre = (
            cambios["nombre"].strip()
        )

    if "vigencia_desde" in cambios:
        matriz.vigencia_desde = (
            cambios["vigencia_desde"]
        )

    if "vigencia_hasta" in cambios:
        matriz.vigencia_hasta = (
            cambios["vigencia_hasta"]
        )

    if "observacion" in cambios:
        matriz.observacion = _texto(
            cambios["observacion"]
        )

    if "activo" in cambios:
        matriz.activo = (
            cambios["activo"]
        )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ACTUALIZAR_MATRIZ_EPP",
        entidad="MATRIZ_EPP",
        entidad_id=matriz.id,
        detalle=(
            f"Actualizada matriz EPP "
            f"{matriz.nombre}"
        ),
    )

    db.flush()

    return _respuesta_matriz(
        db,
        matriz,
    )


# =========================================================
# DETALLES MATRIZ
# =========================================================


def agregar_detalle_matriz_epp(
    db: Session,
    matriz_id: int,
    datos: MatrizEPPDetalleCrear,
    usuario_id: int,
) -> MatrizEPPRespuesta:

    contexto_operativo_verificado(db,usuario_id,permiso_codigo='matrices.detalles.crear')
    matriz = db.scalar(
        select(MatrizEPP)
        .where(
            MatrizEPP.id
            == matriz_id
        )
        .with_for_update()
    )

    if matriz is None:
        raise HTTPException(
            status_code=404,
            detail="Matriz EPP no encontrada.",
        )

    tipo = _obtener_tipo_epp_activo(
        db,
        datos.tipo_epp_id,
    )

    existente = db.scalar(
        select(
            MatrizEPPDetalle.id
        )
        .where(
            MatrizEPPDetalle.matriz_epp_id
            == matriz.id,
            MatrizEPPDetalle.tipo_epp_id
            == tipo.id,
        )
    )

    if existente is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ese tipo EPP ya forma "
                "parte de la matriz."
            ),
        )

    (
        vida_util_valor,
        vida_util_unidad,
    ) = _validar_vida_util(
        datos.vida_util_valor,
        datos.vida_util_unidad,
    )

    detalle = MatrizEPPDetalle(
        matriz_epp_id=matriz.id,
        tipo_epp_id=tipo.id,
        cantidad_requerida=(
            datos.cantidad_requerida
        ),
        vida_util_valor=(
            vida_util_valor
        ),
        vida_util_unidad=(
            vida_util_unidad
        ),
        obligatorio=(
            datos.obligatorio
        ),
        observacion=_texto(
            datos.observacion
        ),
    )

    db.add(detalle)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="AGREGAR_DETALLE_MATRIZ_EPP",
        entidad="MATRIZ_EPP_DETALLE",
        entidad_id=detalle.id,
        detalle=(
            f"Agregado {tipo.nombre} "
            f"a matriz {matriz.nombre}"
        ),
    )

    db.flush()

    return _respuesta_matriz(
        db,
        matriz,
    )


def actualizar_detalle_matriz_epp(
    db: Session,
    detalle_id: int,
    datos: MatrizEPPDetalleActualizar,
    usuario_id: int,
) -> MatrizEPPRespuesta:

    contexto_operativo_verificado(db,usuario_id,permiso_codigo='matrices.detalles.editar')
    detalle = db.scalar(
        select(MatrizEPPDetalle)
        .where(
            MatrizEPPDetalle.id
            == detalle_id
        )
        .with_for_update()
    )

    if detalle is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Detalle de matriz EPP "
                "no encontrado."
            ),
        )

    cambios = datos.model_dump(
        exclude_unset=True
    )

    if "cantidad_requerida" in cambios:
        detalle.cantidad_requerida = (
            cambios[
                "cantidad_requerida"
            ]
        )

    if (
        "vida_util_valor" in cambios
        or "vida_util_unidad" in cambios
    ):
        nuevo_valor = cambios.get(
            "vida_util_valor",
            detalle.vida_util_valor,
        )

        nueva_unidad = cambios.get(
            "vida_util_unidad",
            detalle.vida_util_unidad,
        )

        (
            nuevo_valor,
            nueva_unidad,
        ) = _validar_vida_util(
            nuevo_valor,
            nueva_unidad,
        )

        detalle.vida_util_valor = (
            nuevo_valor
        )

        detalle.vida_util_unidad = (
            nueva_unidad
        )

    if "obligatorio" in cambios:
        detalle.obligatorio = (
            cambios["obligatorio"]
        )

    if "observacion" in cambios:
        detalle.observacion = _texto(
            cambios["observacion"]
        )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion=(
            "ACTUALIZAR_DETALLE_MATRIZ_EPP"
        ),
        entidad="MATRIZ_EPP_DETALLE",
        entidad_id=detalle.id,
        detalle=(
            f"Actualizado detalle "
            f"de matriz EPP {detalle.id}"
        ),
    )

    db.flush()

    matriz = db.get(
        MatrizEPP,
        detalle.matriz_epp_id,
    )

    return _respuesta_matriz(
        db,
        matriz,
    )
