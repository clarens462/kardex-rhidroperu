from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from datetime import (
    date,
    timedelta,
)
from decimal import Decimal

from fastapi import HTTPException

from sqlalchemy import (
    or_,
    select,
)

from sqlalchemy.orm import Session

from app.models.activo_hse import (
    ActivoHSE,
    ActivoHSEAsignacion,
)

from app.models.inspeccion_hse import (
    ChecklistHSE,
    ChecklistHSEItem,
    InspeccionHSE,
    InspeccionHSEDetalle,
)

from app.models.producto import Producto
from app.models.trabajador import Trabajador

from app.schemas.inspeccion_hse import (
    HistorialInspeccionesActivoHSE,
    InspeccionHSECrear,
    InspeccionHSEDetalleRespuesta,
    InspeccionHSERespuesta,
    InspeccionHSEResumen,
    ReposicionHSEPendiente,
)

from app.services.auditoria import (
    registrar_auditoria,
)


RESULTADO_CONFORME = "CONFORME"
RESULTADO_OBSERVADO = "OBSERVADO"
RESULTADO_NO_CONFORME = "NO_CONFORME"
RESULTADO_NO_EVALUADO = "NO_EVALUADO"

DIAS_ALERTA_VENCIMIENTO = 30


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


def _obtener_activo(
    db: Session,
    activo_id: int,
) -> ActivoHSE:

    from app.services.activo_hse import _alcance_activos
    activo = db.scalar(
        select(ActivoHSE)
        .where(
            ActivoHSE.id == activo_id,
            _alcance_activos(db),
        )
    )

    if activo is None:
        raise HTTPException(
            status_code=404,
            detail="Activo HSE no encontrado.",
        )

    return activo


# =========================================================
# CHECKLIST VIGENTE
# =========================================================


def _obtener_checklist_vigente(
    db: Session,
    tipo_activo: str,
    fecha_inspeccion: date,
) -> ChecklistHSE:

    checklists = db.scalars(
        select(ChecklistHSE)
        .where(
            ChecklistHSE.tipo_activo
            == tipo_activo,

            ChecklistHSE.activo.is_(True),

            or_(
                ChecklistHSE.vigencia_desde.is_(
                    None
                ),
                ChecklistHSE.vigencia_desde
                <= fecha_inspeccion,
            ),

            or_(
                ChecklistHSE.vigencia_hasta.is_(
                    None
                ),
                ChecklistHSE.vigencia_hasta
                >= fecha_inspeccion,
            ),
        )
        .order_by(
            ChecklistHSE.version.desc(),
            ChecklistHSE.id.desc(),
        )
    ).all()

    if not checklists:
        raise HTTPException(
            status_code=409,
            detail=(
                "No existe un checklist HSE "
                "vigente para el tipo de activo "
                "y fecha indicada."
            ),
        )

    if len(checklists) > 1:
        raise HTTPException(
            status_code=409,
            detail=(
                "Existe mas de un checklist HSE "
                "vigente para el tipo de activo. "
                "Corrija las vigencias."
            ),
        )

    return checklists[0]


# =========================================================
# ASIGNACION DEL ACTIVO EN LA FECHA
# =========================================================


def _obtener_asignacion_fecha(
    db: Session,
    activo_id: int,
    fecha_inspeccion: date,
) -> ActivoHSEAsignacion | None:

    # El servicio de traslado permite que:
    #
    # asignacion A fecha_hasta = 05/09
    # asignacion B fecha_desde = 05/09
    #
    # Por ello, en el dia exacto del traslado
    # elegimos la asignacion con fecha_desde
    # mas reciente.

    assignment_id = db.scalar(
        select(ActivoHSEAsignacion.__table__.c.id)
        .where(
            ActivoHSEAsignacion.__table__.c.activo_hse_id
            == activo_id,

            ActivoHSEAsignacion.__table__.c.fecha_desde
            <= fecha_inspeccion,

            or_(
                ActivoHSEAsignacion.__table__.c.fecha_hasta.is_(
                    None
                ),
                ActivoHSEAsignacion.__table__.c.fecha_hasta
                >= fecha_inspeccion,
            ),
        )
        .order_by(
            ActivoHSEAsignacion.__table__.c.fecha_desde.desc(),
            ActivoHSEAsignacion.__table__.c.id.desc(),
        )
        .limit(1)
    )

    if assignment_id is None:
        return None
    assignment = db.get(ActivoHSEAsignacion, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="Asignacion HSE no encontrada.")
    return assignment


# =========================================================
# EVALUAR ITEM
# =========================================================


def _evaluar_item(
    item: ChecklistHSEItem,
    entrada,
    fecha_inspeccion: date,
):
    """
    Devuelve:
    (
        cumple,
        cantidad_actual,
        estado_item,
        fecha_vencimiento,
        observacion,
        resultado_item,
        requiere_reposicion,
        cantidad_reponer,
    )
    """

    # -----------------------------------------------------
    # ITEM OPCIONAL NO RESPONDIDO
    # -----------------------------------------------------

    if entrada is None:
        return (
            None,
            None,
            None,
            None,
            None,
            RESULTADO_NO_EVALUADO,
            False,
            Decimal("0"),
        )

    tipo = item.tipo_control

    cumple = None
    cantidad_actual = None
    estado_item = None
    fecha_vencimiento = None

    observacion = _texto(
        entrada.observacion
    )

    resultado = RESULTADO_CONFORME

    # =====================================================
    # CUMPLIMIENTO
    # =====================================================

    if tipo == "CUMPLIMIENTO":

        if entrada.cumple is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El item {item.codigo} "
                    "requiere indicar si cumple."
                ),
            )

        cumple = entrada.cumple

        if not cumple:
            resultado = (
                RESULTADO_NO_CONFORME
            )

    # =====================================================
    # CANTIDAD
    # =====================================================

    elif tipo == "CANTIDAD":

        if entrada.cantidad_actual is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El item {item.codigo} "
                    "requiere cantidad actual."
                ),
            )

        if item.cantidad_requerida is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"El item {item.codigo} "
                    "no tiene cantidad requerida "
                    "configurada."
                ),
            )

        cantidad_actual = (
            entrada.cantidad_actual
        )

        cumple = (
            cantidad_actual
            >= item.cantidad_requerida
        )

        if not cumple:
            resultado = (
                RESULTADO_NO_CONFORME
            )

    # =====================================================
    # ESTADO
    # =====================================================

    elif tipo == "ESTADO":

        if not entrada.estado_item:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El item {item.codigo} "
                    "requiere estado "
                    "BUENO, REGULAR o MALO."
                ),
            )

        estado_item = (
            entrada.estado_item
            .strip()
            .upper()
        )

        if estado_item not in {
            "BUENO",
            "REGULAR",
            "MALO",
        }:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Estado invalido para "
                    f"el item {item.codigo}."
                ),
            )

        if estado_item == "BUENO":
            cumple = True
            resultado = (
                RESULTADO_CONFORME
            )

        elif estado_item == "REGULAR":
            cumple = True
            resultado = (
                RESULTADO_OBSERVADO
            )

        else:
            cumple = False
            resultado = (
                RESULTADO_NO_CONFORME
            )

    # =====================================================
    # VENCIMIENTO
    # =====================================================

    elif tipo == "VENCIMIENTO":

        if entrada.fecha_vencimiento is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El item {item.codigo} "
                    "requiere fecha de "
                    "vencimiento."
                ),
            )

        fecha_vencimiento = (
            entrada.fecha_vencimiento
        )

        dias = (
            fecha_vencimiento
            - fecha_inspeccion
        ).days

        if dias < 0:
            cumple = False
            resultado = (
                RESULTADO_NO_CONFORME
            )

        elif dias <= DIAS_ALERTA_VENCIMIENTO:
            cumple = True
            resultado = (
                RESULTADO_OBSERVADO
            )

        else:
            cumple = True
            resultado = (
                RESULTADO_CONFORME
            )

    # =====================================================
    # TEXTO
    # =====================================================

    elif tipo == "TEXTO":

        if observacion is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"El item {item.codigo} "
                    "requiere una respuesta "
                    "u observacion."
                ),
            )

        cumple = True
        resultado = (
            RESULTADO_CONFORME
        )

    else:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Tipo de control no soportado "
                f"en item {item.codigo}."
            ),
        )

    # =====================================================
    # REPOSICION AUTOMATICA
    # =====================================================

    requiere_reposicion = False
    cantidad_reponer = Decimal("0")

    if (
        resultado
        == RESULTADO_NO_CONFORME
        and item.permite_reposicion
    ):

        if item.producto_id is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"El item {item.codigo} "
                    "permite reposicion pero no "
                    "tiene producto asociado."
                ),
            )

        requerida = Decimal(
            item.cantidad_requerida
            or 0
        )

        # Cantidad:
        # reponemos solo la diferencia.
        if tipo == "CANTIDAD":
            cantidad_reponer = max(
                requerida
                - Decimal(
                    cantidad_actual or 0
                ),
                Decimal("0"),
            )

        # En vencimiento/estado/cumplimiento:
        # se reemplaza la cantidad definida
        # en la plantilla.
        else:
            cantidad_reponer = requerida

        if cantidad_reponer > 0:
            requiere_reposicion = True

    return (
        cumple,
        cantidad_actual,
        estado_item,
        fecha_vencimiento,
        observacion,
        resultado,
        requiere_reposicion,
        cantidad_reponer,
    )


# =========================================================
# CREAR INSPECCION
# =========================================================


def registrar_inspeccion_hse(
    db: Session,
    datos: InspeccionHSECrear,
    usuario_id: int,
    usuario_rol: str,
) -> InspeccionHSERespuesta:

    actor = contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='inspecciones.crear')
    rol = usuario_rol.strip().upper()

    if rol not in {
        "ADMIN",
        "HSE",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo HSE o Administracion "
                "pueden registrar inspecciones."
            ),
        )

    # =====================================================
    # 1. ACTIVO
    # =====================================================

    activo = _obtener_activo(
        db,
        datos.activo_hse_id,
    )

    if (
        activo.fecha_alta is not None
        and datos.fecha < activo.fecha_alta
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "La inspeccion no puede ser "
                "anterior al alta del activo."
            ),
        )

    if (
        activo.fecha_baja is not None
        and datos.fecha > activo.fecha_baja
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "La inspeccion no puede ser "
                "posterior a la baja del activo."
            ),
        )

    # =====================================================
    # 2. CHECKLIST VIGENTE
    # =====================================================

    checklist = _obtener_checklist_vigente(
        db=db,
        tipo_activo=activo.tipo,
        fecha_inspeccion=datos.fecha,
    )

    # =====================================================
    # 3. ITEMS ACTIVOS
    # =====================================================

    items = db.scalars(
        select(ChecklistHSEItem)
        .where(
            ChecklistHSEItem.checklist_id
            == checklist.id,

            ChecklistHSEItem.activo.is_(
                True
            ),
        )
        .order_by(
            ChecklistHSEItem.orden,
            ChecklistHSEItem.id,
        )
    ).all()

    if not items:
        raise HTTPException(
            status_code=409,
            detail=(
                "El checklist vigente no tiene "
                "items activos."
            ),
        )

    # =====================================================
    # 4. DETALLES RECIBIDOS
    # =====================================================

    ids_entrada = [
        detalle.checklist_item_id
        for detalle in datos.detalles
    ]

    if len(ids_entrada) != len(
        set(ids_entrada)
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "No puede repetirse un item "
                "en la misma inspeccion."
            ),
        )

    items_por_id = {
        item.id: item
        for item in items
    }

    entrada_por_id = {
        detalle.checklist_item_id: detalle
        for detalle in datos.detalles
    }

    # Item que no pertenece al checklist activo.
    invalidos = (
        set(ids_entrada)
        - set(items_por_id.keys())
    )

    if invalidos:
        raise HTTPException(
            status_code=400,
            detail=(
                "La inspeccion contiene items "
                "que no pertenecen al checklist "
                "vigente."
            ),
        )

    # Todos los obligatorios deben estar respondidos.
    faltantes = [
        item.codigo
        for item in items
        if (
            item.obligatorio
            and item.id
            not in entrada_por_id
        )
    ]

    if faltantes:
        raise HTTPException(
            status_code=400,
            detail=(
                "Faltan items obligatorios: "
                + ", ".join(faltantes)
            ),
        )

    # =====================================================
    # 5. INSPECTOR
    # =====================================================

    inspector = None

    if (
        datos.inspector_trabajador_id
        is not None
    ):
        inspector = db.get(
            Trabajador,
            datos.inspector_trabajador_id,
        )

        if inspector is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Inspector trabajador "
                    "no encontrado."
                ),
            )

        if not inspector.activo:
            raise HTTPException(
                status_code=400,
                detail=(
                    "El inspector trabajador "
                    "esta inactivo."
                ),
            )

    # =====================================================
    # 6. ASIGNACION EN ESA FECHA
    # =====================================================

    asignacion = _obtener_asignacion_fecha(
        db=db,
        activo_id=activo.id,
        fecha_inspeccion=datos.fecha,
    )

    # =====================================================
    # 7. EVALUAR TODO ANTES DE INSERTAR
    # =====================================================

    evaluaciones = []

    total_conformes = 0
    total_observados = 0
    total_no_conformes = 0
    total_no_evaluados = 0

    for item in items:

        entrada = entrada_por_id.get(
            item.id
        )

        evaluacion = _evaluar_item(
            item=item,
            entrada=entrada,
            fecha_inspeccion=datos.fecha,
        )

        resultado_item = evaluacion[5]

        if (
            resultado_item
            == RESULTADO_CONFORME
        ):
            total_conformes += 1

        elif (
            resultado_item
            == RESULTADO_OBSERVADO
        ):
            total_observados += 1

        elif (
            resultado_item
            == RESULTADO_NO_CONFORME
        ):
            total_no_conformes += 1

        else:
            total_no_evaluados += 1

        evaluaciones.append(
            (
                item,
                evaluacion,
            )
        )

    # =====================================================
    # 8. RESULTADO GENERAL AUTOMATICO
    # =====================================================

    if total_no_conformes > 0:
        estado_resultado = (
            RESULTADO_NO_CONFORME
        )

    elif total_observados > 0:
        estado_resultado = (
            RESULTADO_OBSERVADO
        )

    else:
        estado_resultado = (
            RESULTADO_CONFORME
        )

    # =====================================================
    # 9. CABECERA
    # =====================================================

    inspeccion = InspeccionHSE(
        activo_hse_id=activo.id,
        checklist_id=checklist.id,
        asignacion_id=(
            asignacion.id
            if asignacion is not None
            else None
        ),
        fecha=datos.fecha,
        usuario_id=usuario_id,
        inspector_trabajador_id=(
            inspector.id
            if inspector is not None
            else None
        ),
        estado_resultado=(
            estado_resultado
        ),
        observacion_general=_texto(
            datos.observacion_general
        ),
    )

    db.add(inspeccion)
    db.flush()

    # =====================================================
    # 10. DETALLES + SNAPSHOTS
    # =====================================================

    detalles_respuesta = []
    reposiciones = []

    for item, evaluacion in evaluaciones:

        (
            cumple,
            cantidad_actual,
            estado_item,
            fecha_vencimiento,
            observacion,
            resultado_item,
            requiere_reposicion,
            cantidad_reponer,
        ) = evaluacion

        detalle = InspeccionHSEDetalle(
            inspeccion_id=inspeccion.id,
            checklist_item_id=item.id,

            descripcion_snapshot=(
                item.descripcion
            ),

            tipo_control_snapshot=(
                item.tipo_control
            ),

            cantidad_requerida_aplicada=(
                item.cantidad_requerida
            ),

            cumple=cumple,

            cantidad_actual=(
                cantidad_actual
            ),

            estado_item=estado_item,

            fecha_vencimiento=(
                fecha_vencimiento
            ),

            requiere_reposicion=(
                requiere_reposicion
            ),

            cantidad_reponer=(
                cantidad_reponer
            ),

            observacion=observacion,
        )

        db.add(detalle)
        db.flush()

        producto = None

        if item.producto_id is not None:
            producto = db.get(
                Producto,
                item.producto_id,
            )

        detalles_respuesta.append(
            InspeccionHSEDetalleRespuesta(
                id=detalle.id,

                checklist_item_id=item.id,

                codigo=item.codigo,

                descripcion=(
                    detalle
                    .descripcion_snapshot
                ),

                tipo_control=(
                    detalle
                    .tipo_control_snapshot
                ),

                producto_id=(
                    item.producto_id
                ),

                producto_codigo=(
                    producto.codigo
                    if producto is not None
                    else None
                ),

                producto_descripcion=(
                    producto.descripcion
                    if producto is not None
                    else None
                ),

                obligatorio=(
                    item.obligatorio
                ),

                cantidad_requerida=(
                    detalle
                    .cantidad_requerida_aplicada
                ),

                unidad=item.unidad,

                cumple=detalle.cumple,

                cantidad_actual=(
                    detalle.cantidad_actual
                ),

                estado_item=(
                    detalle.estado_item
                ),

                fecha_vencimiento=(
                    detalle.fecha_vencimiento
                ),

                resultado_item=(
                    resultado_item
                ),

                requiere_reposicion=(
                    detalle.requiere_reposicion
                ),

                cantidad_reponer=(
                    detalle.cantidad_reponer
                ),

                observacion=(
                    detalle.observacion
                ),
            )
        )

        if requiere_reposicion:

            # Por diseño del checklist,
            # una reposicion siempre debe
            # tener producto.
            if producto is None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Se calculo una reposicion "
                        "sin producto asociado."
                    ),
                )

            reposiciones.append(
                ReposicionHSEPendiente(
                    inspeccion_detalle_id=(
                        detalle.id
                    ),

                    checklist_item_id=(
                        item.id
                    ),

                    producto_id=(
                        producto.id
                    ),

                    producto_codigo=(
                        producto.codigo
                    ),

                    producto_descripcion=(
                        producto.descripcion
                    ),

                    cantidad_reponer=(
                        cantidad_reponer
                    ),

                    unidad=item.unidad,
                )
            )

    # =====================================================
    # 11. AUDITORIA
    # =====================================================

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="REGISTRAR_INSPECCION_HSE",
        entidad="INSPECCION_HSE",
        entidad_id=inspeccion.id,
        detalle=(
            f"Inspeccion de "
            f"{activo.codigo}: "
            f"{estado_resultado}"
        ),
    )

    db.flush()

    # =====================================================
    # 12. RESPUESTA
    # =====================================================

    return InspeccionHSERespuesta(
        id=inspeccion.id,

        activo_hse_id=activo.id,
        activo_codigo=activo.codigo,
        activo_tipo=activo.tipo,
        activo_nombre=activo.nombre,

        checklist_id=checklist.id,
        checklist_codigo=(
            checklist.codigo
        ),
        checklist_version=(
            checklist.version
        ),
        checklist_nombre=(
            checklist.nombre
        ),

        asignacion_id=(
            asignacion.id
            if asignacion is not None
            else None
        ),

        proyecto_id=(
            asignacion.proyecto_id
            if asignacion is not None
            else None
        ),

        responsable_trabajador_id=(
            asignacion
            .responsable_trabajador_id
            if asignacion is not None
            else None
        ),

        ubicacion=(
            asignacion.ubicacion
            if asignacion is not None
            else None
        ),

        fecha=inspeccion.fecha,

        inspector_trabajador_id=(
            inspector.id
            if inspector is not None
            else None
        ),

        inspector=(
            inspector.nombre_completo
            if inspector is not None
            else None
        ),

        estado_resultado=(
            estado_resultado
        ),

        observacion_general=(
            inspeccion
            .observacion_general
        ),

        total_items=len(
            detalles_respuesta
        ),

        total_conformes=(
            total_conformes
        ),

        total_observados=(
            total_observados
        ),

        total_no_conformes=(
            total_no_conformes
        ),

        total_no_evaluados=(
            total_no_evaluados
        ),

        total_reposiciones=len(
            reposiciones
        ),

        detalles=detalles_respuesta,

        reposiciones=reposiciones,
    )


# =========================================================
# RECONSTRUIR RESPUESTA DESDE BD
# =========================================================


def obtener_inspeccion_hse(
    db: Session,
    inspeccion_id: int,
) -> InspeccionHSERespuesta:

    contexto_sesion_verificado(db, permiso_codigo='inspecciones.ver')
    inspeccion = db.get(
        InspeccionHSE,
        inspeccion_id,
    )

    if inspeccion is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Inspeccion HSE no encontrada."
            ),
        )

    activo = db.get(
        ActivoHSE,
        inspeccion.activo_hse_id,
    )

    checklist = db.get(
        ChecklistHSE,
        inspeccion.checklist_id,
    )

    asignacion = None

    if inspeccion.asignacion_id is not None:
        asignacion = db.get(
            ActivoHSEAsignacion,
            inspeccion.asignacion_id,
        )

    inspector = None

    if (
        inspeccion.inspector_trabajador_id
        is not None
    ):
        inspector = db.get(
            Trabajador,
            inspeccion.inspector_trabajador_id,
        )

    filas = db.execute(
        select(
            InspeccionHSEDetalle,
            ChecklistHSEItem,
            Producto,
        )
        .join(
            ChecklistHSEItem,
            ChecklistHSEItem.id
            == InspeccionHSEDetalle
            .checklist_item_id,
        )
        .outerjoin(
            Producto,
            Producto.id
            == ChecklistHSEItem.producto_id,
        )
        .where(
            InspeccionHSEDetalle.inspeccion_id
            == inspeccion.id
        )
        .order_by(
            ChecklistHSEItem.orden,
            InspeccionHSEDetalle.id,
        )
    ).all()

    detalles = []
    reposiciones = []

    total_conformes = 0
    total_observados = 0
    total_no_conformes = 0
    total_no_evaluados = 0

    for detalle, item, producto in filas:

        # Reconstrucción determinista del resultado.
        resultado = RESULTADO_CONFORME

        if (
            detalle.cumple is None
            and detalle.cantidad_actual is None
            and detalle.estado_item is None
            and detalle.fecha_vencimiento is None
            and detalle.observacion is None
        ):
            resultado = (
                RESULTADO_NO_EVALUADO
            )

        elif (
            detalle.tipo_control_snapshot
            == "CUMPLIMIENTO"
        ):
            resultado = (
                RESULTADO_CONFORME
                if detalle.cumple
                else RESULTADO_NO_CONFORME
            )

        elif (
            detalle.tipo_control_snapshot
            == "CANTIDAD"
        ):
            resultado = (
                RESULTADO_CONFORME
                if detalle.cumple
                else RESULTADO_NO_CONFORME
            )

        elif (
            detalle.tipo_control_snapshot
            == "ESTADO"
        ):
            if detalle.estado_item == "BUENO":
                resultado = RESULTADO_CONFORME

            elif detalle.estado_item == "REGULAR":
                resultado = RESULTADO_OBSERVADO

            else:
                resultado = RESULTADO_NO_CONFORME

        elif (
            detalle.tipo_control_snapshot
            == "VENCIMIENTO"
        ):
            if detalle.fecha_vencimiento is None:
                resultado = RESULTADO_NO_EVALUADO

            else:
                dias = (
                    detalle.fecha_vencimiento
                    - inspeccion.fecha
                ).days

                if dias < 0:
                    resultado = RESULTADO_NO_CONFORME

                elif (
                    dias
                    <= DIAS_ALERTA_VENCIMIENTO
                ):
                    resultado = RESULTADO_OBSERVADO

                else:
                    resultado = RESULTADO_CONFORME

        elif (
            detalle.tipo_control_snapshot
            == "TEXTO"
        ):
            resultado = (
                RESULTADO_CONFORME
                if _texto(
                    detalle.observacion
                )
                else RESULTADO_NO_EVALUADO
            )

        if resultado == RESULTADO_CONFORME:
            total_conformes += 1

        elif resultado == RESULTADO_OBSERVADO:
            total_observados += 1

        elif resultado == RESULTADO_NO_CONFORME:
            total_no_conformes += 1

        else:
            total_no_evaluados += 1

        detalles.append(
            InspeccionHSEDetalleRespuesta(
                id=detalle.id,

                checklist_item_id=(
                    item.id
                ),

                codigo=item.codigo,

                descripcion=(
                    detalle
                    .descripcion_snapshot
                ),

                tipo_control=(
                    detalle
                    .tipo_control_snapshot
                ),

                producto_id=(
                    item.producto_id
                ),

                producto_codigo=(
                    producto.codigo
                    if producto is not None
                    else None
                ),

                producto_descripcion=(
                    producto.descripcion
                    if producto is not None
                    else None
                ),

                obligatorio=(
                    item.obligatorio
                ),

                cantidad_requerida=(
                    detalle
                    .cantidad_requerida_aplicada
                ),

                unidad=item.unidad,

                cumple=detalle.cumple,

                cantidad_actual=(
                    detalle.cantidad_actual
                ),

                estado_item=(
                    detalle.estado_item
                ),

                fecha_vencimiento=(
                    detalle.fecha_vencimiento
                ),

                resultado_item=resultado,

                requiere_reposicion=(
                    detalle.requiere_reposicion
                ),

                cantidad_reponer=(
                    detalle.cantidad_reponer
                ),

                observacion=(
                    detalle.observacion
                ),
            )
        )

        if (
            detalle.requiere_reposicion
            and producto is not None
        ):
            reposiciones.append(
                ReposicionHSEPendiente(
                    inspeccion_detalle_id=(
                        detalle.id
                    ),
                    checklist_item_id=(
                        item.id
                    ),
                    producto_id=(
                        producto.id
                    ),
                    producto_codigo=(
                        producto.codigo
                    ),
                    producto_descripcion=(
                        producto.descripcion
                    ),
                    cantidad_reponer=(
                        detalle.cantidad_reponer
                    ),
                    unidad=item.unidad,
                )
            )

    return InspeccionHSERespuesta(
        id=inspeccion.id,

        activo_hse_id=activo.id,
        activo_codigo=activo.codigo,
        activo_tipo=activo.tipo,
        activo_nombre=activo.nombre,

        checklist_id=checklist.id,
        checklist_codigo=(
            checklist.codigo
        ),
        checklist_version=(
            checklist.version
        ),
        checklist_nombre=(
            checklist.nombre
        ),

        asignacion_id=(
            asignacion.id
            if asignacion is not None
            else None
        ),

        proyecto_id=(
            asignacion.proyecto_id
            if asignacion is not None
            else None
        ),

        responsable_trabajador_id=(
            asignacion
            .responsable_trabajador_id
            if asignacion is not None
            else None
        ),

        ubicacion=(
            asignacion.ubicacion
            if asignacion is not None
            else None
        ),

        fecha=inspeccion.fecha,

        inspector_trabajador_id=(
            inspector.id
            if inspector is not None
            else None
        ),

        inspector=(
            inspector.nombre_completo
            if inspector is not None
            else None
        ),

        estado_resultado=(
            inspeccion.estado_resultado
        ),

        observacion_general=(
            inspeccion.observacion_general
        ),

        total_items=len(detalles),

        total_conformes=total_conformes,
        total_observados=total_observados,
        total_no_conformes=(
            total_no_conformes
        ),
        total_no_evaluados=(
            total_no_evaluados
        ),

        total_reposiciones=len(
            reposiciones
        ),

        detalles=detalles,
        reposiciones=reposiciones,
    )


# =========================================================
# HISTORIAL DE INSPECCIONES POR ACTIVO
# =========================================================


def listar_inspecciones_activo_hse(
    db: Session,
    activo_id: int,
) -> HistorialInspeccionesActivoHSE:

    contexto_sesion_verificado(db, permiso_codigo='activos.inspecciones.ver')
    activo = _obtener_activo(
        db,
        activo_id,
    )

    inspecciones = db.scalars(
        select(InspeccionHSE)
        .where(
            InspeccionHSE.activo_hse_id
            == activo.id
        )
        .order_by(
            InspeccionHSE.fecha.desc(),
            InspeccionHSE.id.desc(),
        )
    ).all()

    respuestas = []

    for inspeccion in inspecciones:

        checklist = db.get(
            ChecklistHSE,
            inspeccion.checklist_id,
        )

        inspector = None

        if (
            inspeccion.inspector_trabajador_id
            is not None
        ):
            inspector = db.get(
                Trabajador,
                inspeccion
                .inspector_trabajador_id,
            )

        total_reposiciones = len(
            db.scalars(
                select(
                    InspeccionHSEDetalle
                )
                .where(
                    InspeccionHSEDetalle.inspeccion_id
                    == inspeccion.id,

                    InspeccionHSEDetalle
                    .requiere_reposicion
                    .is_(True),
                )
            ).all()
        )

        respuestas.append(
            InspeccionHSEResumen(
                id=inspeccion.id,
                fecha=inspeccion.fecha,

                checklist_id=(
                    checklist.id
                ),

                checklist_codigo=(
                    checklist.codigo
                ),

                checklist_version=(
                    checklist.version
                ),

                estado_resultado=(
                    inspeccion
                    .estado_resultado
                ),

                inspector_trabajador_id=(
                    inspector.id
                    if inspector is not None
                    else None
                ),

                inspector=(
                    inspector.nombre_completo
                    if inspector is not None
                    else None
                ),

                total_reposiciones=(
                    total_reposiciones
                ),
            )
        )

    return HistorialInspeccionesActivoHSE(
        activo_hse_id=activo.id,
        activo_codigo=activo.codigo,
        total_inspecciones=len(
            respuestas
        ),
        inspecciones=respuestas,
    )