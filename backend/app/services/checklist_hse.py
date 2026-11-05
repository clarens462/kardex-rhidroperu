from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from datetime import date

from fastapi import HTTPException

from sqlalchemy import (
    func,
    select,
)

from sqlalchemy.orm import Session

from app.models.inspeccion_hse import (
    ChecklistHSE,
    ChecklistHSEItem,
    InspeccionHSE,
)

from app.models.producto import Producto

from app.schemas.checklist_hse import (
    ChecklistHSEActualizar,
    ChecklistHSECrear,
    ChecklistHSEItemActualizar,
    ChecklistHSEItemCrear,
    ChecklistHSEItemRespuesta,
    ChecklistHSERespuesta,
)

from app.services.auditoria import (
    registrar_auditoria,
)


TIPOS_ACTIVO_VALIDOS = {
    "EXTINTOR",
    "BOTIQUIN",
    "KIT_ANTIDERRAME",
}


TIPOS_CONTROL_VALIDOS = {
    "CUMPLIMIENTO",
    "CANTIDAD",
    "ESTADO",
    "VENCIMIENTO",
    "TEXTO",
}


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


def _validar_fechas(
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


def _checklist_usado(
    db: Session,
    checklist_id: int,
) -> bool:

    encontrado = db.scalar(
        select(InspeccionHSE.__table__.c.id)
        .where(
            InspeccionHSE.__table__.c.checklist_id
            == checklist_id
        )
        .limit(1)
    )

    return encontrado is not None


def _obtener_checklist(
    db: Session,
    checklist_id: int,
    bloquear: bool = False,
) -> ChecklistHSE:

    stmt = select(
        ChecklistHSE
    ).where(
        ChecklistHSE.id
        == checklist_id
    )

    if bloquear:
        stmt = stmt.with_for_update()

    checklist = db.scalar(stmt)

    if checklist is None:
        raise HTTPException(
            status_code=404,
            detail="Checklist HSE no encontrado.",
        )

    return checklist


# =========================================================
# SUPERPOSICION DE VERSIONES
# =========================================================


def _validar_no_superposicion(
    db: Session,
    codigo: str,
    vigencia_desde: date | None,
    vigencia_hasta: date | None,
    checklist_excluir_id: int | None = None,
):

    stmt = select(
        ChecklistHSE
    ).where(
        func.upper(
            ChecklistHSE.codigo
        )
        == codigo.upper(),

        ChecklistHSE.activo.is_(True),
    )

    if checklist_excluir_id is not None:
        stmt = stmt.where(
            ChecklistHSE.id
            != checklist_excluir_id
        )

    existentes = db.scalars(
        stmt
    ).all()

    for existente in existentes:

        if _rangos_superpuestos(
            vigencia_desde,
            vigencia_hasta,
            existente.vigencia_desde,
            existente.vigencia_hasta,
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "La vigencia del checklist "
                    "se superpone con otra version "
                    f"activa: version "
                    f"{existente.version}."
                ),
            )


# =========================================================
# VALIDAR ITEM
# =========================================================


def _validar_item(
    db: Session,
    tipo_control: str,
    producto_id: int | None,
    cantidad_requerida,
    permite_reposicion: bool,
):

    tipo_control = (
        tipo_control
        .strip()
        .upper()
    )

    if (
        tipo_control
        not in TIPOS_CONTROL_VALIDOS
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Tipo de control de checklist "
                "no valido."
            ),
        )

    producto = None

    if producto_id is not None:
        producto = db.get(
            Producto,
            producto_id,
        )

        if producto is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Producto asociado al item "
                    "no encontrado."
                ),
            )

        if not producto.activo:
            raise HTTPException(
                status_code=400,
                detail=(
                    "El producto asociado "
                    "esta inactivo."
                ),
            )

    if (
        tipo_control == "CANTIDAD"
        and cantidad_requerida is None
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Un item de tipo CANTIDAD "
                "debe tener cantidad requerida."
            ),
        )

    if permite_reposicion:

        if producto is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Un item que permite reposicion "
                    "debe tener producto asociado."
                ),
            )

        if (
            cantidad_requerida is None
            or cantidad_requerida <= 0
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Un item que permite reposicion "
                    "debe tener una cantidad "
                    "requerida mayor que cero."
                ),
            )

    return (
        tipo_control,
        producto,
    )


# =========================================================
# RESPUESTAS
# =========================================================


def _respuesta_item(
    db: Session,
    item: ChecklistHSEItem,
) -> ChecklistHSEItemRespuesta:

    producto = None

    if item.producto_id is not None:
        producto = db.get(
            Producto,
            item.producto_id,
        )

    return ChecklistHSEItemRespuesta(
        id=item.id,
        codigo=item.codigo,
        descripcion=item.descripcion,
        tipo_control=item.tipo_control,

        producto_id=item.producto_id,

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

        cantidad_requerida=(
            item.cantidad_requerida
        ),

        unidad=item.unidad,
        orden=item.orden,

        obligatorio=item.obligatorio,

        permite_reposicion=(
            item.permite_reposicion
        ),

        activo=item.activo,

        observacion=item.observacion,
    )


def _respuesta_checklist(
    db: Session,
    checklist: ChecklistHSE,
) -> ChecklistHSERespuesta:

    items = db.scalars(
        select(ChecklistHSEItem)
        .where(
            ChecklistHSEItem.checklist_id
            == checklist.id
        )
        .order_by(
            ChecklistHSEItem.orden,
            ChecklistHSEItem.id,
        )
    ).all()

    usados = _checklist_usado(
        db,
        checklist.id,
    )

    return ChecklistHSERespuesta(
        id=checklist.id,
        codigo=checklist.codigo,
        nombre=checklist.nombre,
        tipo_activo=(
            checklist.tipo_activo
        ),
        version=checklist.version,
        vigencia_desde=(
            checklist.vigencia_desde
        ),
        vigencia_hasta=(
            checklist.vigencia_hasta
        ),
        observacion=(
            checklist.observacion
        ),
        activo=checklist.activo,

        utilizado_en_inspecciones=(
            usados
        ),

        total_items=len(items),

        total_items_activos=sum(
            1
            for item in items
            if item.activo
        ),

        items=[
            _respuesta_item(
                db,
                item,
            )
            for item in items
        ],
    )


# =========================================================
# CREAR CHECKLIST / VERSION
# =========================================================


def crear_checklist_hse(
    db: Session,
    datos: ChecklistHSECrear,
    usuario_id: int,
) -> ChecklistHSERespuesta:

    contexto_operativo_verificado(db, usuario_id, permiso_codigo='checklists.crear')
    codigo = (
        datos.codigo
        .strip()
        .upper()
    )

    tipo_activo = (
        datos.tipo_activo
        .strip()
        .upper()
    )

    if (
        tipo_activo
        not in TIPOS_ACTIVO_VALIDOS
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Tipo de activo del checklist "
                "no valido."
            ),
        )

    _validar_fechas(
        datos.vigencia_desde,
        datos.vigencia_hasta,
    )

    # -----------------------------------------------------
    # Un mismo código siempre representa
    # el mismo tipo de activo.
    # -----------------------------------------------------

    tipo_existente = db.scalar(
        select(
            ChecklistHSE.tipo_activo
        )
        .where(
            func.upper(
                ChecklistHSE.codigo
            )
            == codigo
        )
        .limit(1)
    )

    if (
        tipo_existente is not None
        and tipo_existente
        != tipo_activo
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Ese codigo de checklist ya "
                "pertenece a otro tipo de activo."
            ),
        )

    # -----------------------------------------------------
    # VERSION AUTOMATICA
    # -----------------------------------------------------

    version_max = db.scalar(
        select(
            func.max(
                ChecklistHSE.version
            )
        )
        .where(
            func.upper(
                ChecklistHSE.codigo
            )
            == codigo
        )
    )

    if datos.version is None:
        version = (
            int(version_max or 0)
            + 1
        )

    else:
        version = datos.version

        duplicada = db.scalar(
            select(ChecklistHSE.id)
            .where(
                func.upper(
                    ChecklistHSE.codigo
                )
                == codigo,

                ChecklistHSE.version
                == version,
            )
        )

        if duplicada is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe esa version "
                    "del checklist."
                ),
            )

    if datos.activo:
        _validar_no_superposicion(
            db=db,
            codigo=codigo,
            vigencia_desde=(
                datos.vigencia_desde
            ),
            vigencia_hasta=(
                datos.vigencia_hasta
            ),
        )

    # -----------------------------------------------------
    # ITEMS DUPLICADOS
    # -----------------------------------------------------

    codigos = [
        item.codigo.strip().upper()
        for item in datos.items
    ]

    ordenes = [
        item.orden
        for item in datos.items
    ]

    if len(codigos) != len(
        set(codigos)
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "No puede repetirse el codigo "
                "de un item dentro del checklist."
            ),
        )

    if len(ordenes) != len(
        set(ordenes)
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "No puede repetirse el orden "
                "de un item dentro del checklist."
            ),
        )

    # Validar todos antes de insertar.
    for entrada in datos.items:
        _validar_item(
            db=db,
            tipo_control=(
                entrada.tipo_control
            ),
            producto_id=(
                entrada.producto_id
            ),
            cantidad_requerida=(
                entrada.cantidad_requerida
            ),
            permite_reposicion=(
                entrada.permite_reposicion
            ),
        )

    checklist = ChecklistHSE(
        codigo=codigo,
        nombre=datos.nombre.strip(),
        tipo_activo=tipo_activo,
        version=version,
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

    db.add(checklist)
    db.flush()

    for entrada in datos.items:

        tipo_control = (
            entrada.tipo_control
            .strip()
            .upper()
        )

        item = ChecklistHSEItem(
            checklist_id=checklist.id,

            codigo=(
                entrada.codigo
                .strip()
                .upper()
            ),

            descripcion=(
                entrada.descripcion.strip()
            ),

            tipo_control=tipo_control,

            producto_id=(
                entrada.producto_id
            ),

            cantidad_requerida=(
                entrada.cantidad_requerida
            ),

            unidad=_texto(
                entrada.unidad
            ),

            orden=entrada.orden,

            obligatorio=(
                entrada.obligatorio
            ),

            permite_reposicion=(
                entrada.permite_reposicion
            ),

            activo=True,

            observacion=_texto(
                entrada.observacion
            ),
        )

        db.add(item)

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_CHECKLIST_HSE",
        entidad="CHECKLIST_HSE",
        entidad_id=checklist.id,
        detalle=(
            f"Creado checklist "
            f"{checklist.codigo} "
            f"v{checklist.version}"
        ),
    )

    db.flush()

    return _respuesta_checklist(
        db,
        checklist,
    )


# =========================================================
# LISTAR / OBTENER
# =========================================================


def listar_checklists_hse(
    db: Session,
    tipo_activo: str | None = None,
    codigo: str | None = None,
    solo_activos: bool = True,
) -> list[ChecklistHSERespuesta]:

    contexto_sesion_verificado(db, permiso_codigo='checklists.ver')
    stmt = select(
        ChecklistHSE
    )

    if tipo_activo is not None:

        tipo = (
            tipo_activo
            .strip()
            .upper()
        )

        if tipo not in TIPOS_ACTIVO_VALIDOS:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Tipo de activo "
                    "no valido."
                ),
            )

        stmt = stmt.where(
            ChecklistHSE.tipo_activo
            == tipo
        )

    if codigo is not None:
        stmt = stmt.where(
            func.upper(
                ChecklistHSE.codigo
            )
            == codigo.strip().upper()
        )

    if solo_activos:
        stmt = stmt.where(
            ChecklistHSE.activo.is_(
                True
            )
        )

    stmt = stmt.order_by(
        ChecklistHSE.codigo,
        ChecklistHSE.version.desc(),
        ChecklistHSE.id.desc(),
    )

    checklists = db.scalars(
        stmt
    ).all()

    return [
        _respuesta_checklist(
            db,
            checklist,
        )
        for checklist in checklists
    ]


def obtener_checklist_hse(
    db: Session,
    checklist_id: int,
) -> ChecklistHSERespuesta:

    contexto_sesion_verificado(db, permiso_codigo='checklists.ver')
    checklist = _obtener_checklist(
        db,
        checklist_id,
    )

    return _respuesta_checklist(
        db,
        checklist,
    )


# =========================================================
# ACTUALIZAR CHECKLIST
# =========================================================


def actualizar_checklist_hse(
    db: Session,
    checklist_id: int,
    datos: ChecklistHSEActualizar,
    usuario_id: int,
) -> ChecklistHSERespuesta:

    contexto_operativo_verificado(db, usuario_id, permiso_codigo='checklists.editar')
    checklist = _obtener_checklist(
        db=db,
        checklist_id=checklist_id,
        bloquear=True,
    )

    cambios = datos.model_dump(
        exclude_unset=True
    )

    usado = _checklist_usado(
        db,
        checklist.id,
    )

    # Una versión utilizada ya es histórica.
    if usado:

        permitidos = {
            "activo",
            "observacion",
        }

        no_permitidos = (
            set(cambios.keys())
            - permitidos
        )

        if no_permitidos:
            raise HTTPException(
                status_code=409,
                detail=(
                    "El checklist ya fue utilizado "
                    "en inspecciones. Cree una nueva "
                    "version para modificar su "
                    "estructura o vigencia."
                ),
            )

    nuevo_desde = cambios.get(
        "vigencia_desde",
        checklist.vigencia_desde,
    )

    nuevo_hasta = cambios.get(
        "vigencia_hasta",
        checklist.vigencia_hasta,
    )

    nuevo_activo = cambios.get(
        "activo",
        checklist.activo,
    )

    _validar_fechas(
        nuevo_desde,
        nuevo_hasta,
    )

    if nuevo_activo:
        _validar_no_superposicion(
            db=db,
            codigo=checklist.codigo,
            vigencia_desde=nuevo_desde,
            vigencia_hasta=nuevo_hasta,
            checklist_excluir_id=(
                checklist.id
            ),
        )

    if "nombre" in cambios:
        checklist.nombre = (
            cambios["nombre"].strip()
        )

    if "vigencia_desde" in cambios:
        checklist.vigencia_desde = (
            cambios["vigencia_desde"]
        )

    if "vigencia_hasta" in cambios:
        checklist.vigencia_hasta = (
            cambios["vigencia_hasta"]
        )

    if "observacion" in cambios:
        checklist.observacion = _texto(
            cambios["observacion"]
        )

    if "activo" in cambios:
        checklist.activo = (
            cambios["activo"]
        )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ACTUALIZAR_CHECKLIST_HSE",
        entidad="CHECKLIST_HSE",
        entidad_id=checklist.id,
        detalle=(
            f"Actualizado checklist "
            f"{checklist.codigo} "
            f"v{checklist.version}"
        ),
    )

    db.flush()

    return _respuesta_checklist(
        db,
        checklist,
    )


# =========================================================
# AGREGAR ITEM
# =========================================================


def agregar_item_checklist_hse(
    db: Session,
    checklist_id: int,
    datos: ChecklistHSEItemCrear,
    usuario_id: int,
) -> ChecklistHSERespuesta:

    contexto_operativo_verificado(db, usuario_id, permiso_codigo='checklists.items.crear')
    checklist = _obtener_checklist(
        db=db,
        checklist_id=checklist_id,
        bloquear=True,
    )

    if _checklist_usado(
        db,
        checklist.id,
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El checklist ya fue utilizado. "
                "Cree una nueva version para "
                "modificar sus items."
            ),
        )

    codigo = (
        datos.codigo
        .strip()
        .upper()
    )

    duplicado_codigo = db.scalar(
        select(ChecklistHSEItem.id)
        .where(
            ChecklistHSEItem.checklist_id
            == checklist.id,

            func.upper(
                ChecklistHSEItem.codigo
            )
            == codigo,
        )
    )

    if duplicado_codigo is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un item con "
                "ese codigo."
            ),
        )

    duplicado_orden = db.scalar(
        select(ChecklistHSEItem.id)
        .where(
            ChecklistHSEItem.checklist_id
            == checklist.id,

            ChecklistHSEItem.orden
            == datos.orden,
        )
    )

    if duplicado_orden is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Ya existe un item "
                "con ese orden."
            ),
        )

    tipo_control, _ = _validar_item(
        db=db,
        tipo_control=(
            datos.tipo_control
        ),
        producto_id=(
            datos.producto_id
        ),
        cantidad_requerida=(
            datos.cantidad_requerida
        ),
        permite_reposicion=(
            datos.permite_reposicion
        ),
    )

    item = ChecklistHSEItem(
        checklist_id=checklist.id,
        codigo=codigo,
        descripcion=(
            datos.descripcion.strip()
        ),
        tipo_control=tipo_control,
        producto_id=(
            datos.producto_id
        ),
        cantidad_requerida=(
            datos.cantidad_requerida
        ),
        unidad=_texto(
            datos.unidad
        ),
        orden=datos.orden,
        obligatorio=(
            datos.obligatorio
        ),
        permite_reposicion=(
            datos.permite_reposicion
        ),
        activo=True,
        observacion=_texto(
            datos.observacion
        ),
    )

    db.add(item)
    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="AGREGAR_ITEM_CHECKLIST_HSE",
        entidad="CHECKLIST_HSE_ITEM",
        entidad_id=item.id,
        detalle=(
            f"Agregado item {item.codigo} "
            f"a {checklist.codigo} "
            f"v{checklist.version}"
        ),
    )

    db.flush()

    return _respuesta_checklist(
        db,
        checklist,
    )


# =========================================================
# ACTUALIZAR ITEM
# =========================================================


def actualizar_item_checklist_hse(
    db: Session,
    item_id: int,
    datos: ChecklistHSEItemActualizar,
    usuario_id: int,
) -> ChecklistHSERespuesta:

    contexto_operativo_verificado(db, usuario_id, permiso_codigo='items.editar')
    item = db.scalar(
        select(ChecklistHSEItem)
        .where(
            ChecklistHSEItem.id
            == item_id
        )
        .with_for_update()
    )

    if item is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Item de checklist "
                "no encontrado."
            ),
        )

    checklist = _obtener_checklist(
        db=db,
        checklist_id=item.checklist_id,
        bloquear=True,
    )

    if _checklist_usado(
        db,
        checklist.id,
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "El checklist ya fue utilizado. "
                "Cree una nueva version para "
                "modificar sus items."
            ),
        )

    cambios = datos.model_dump(
        exclude_unset=True
    )

    nuevo_tipo = cambios.get(
        "tipo_control",
        item.tipo_control,
    )

    nuevo_producto_id = cambios.get(
        "producto_id",
        item.producto_id,
    )

    nueva_cantidad = cambios.get(
        "cantidad_requerida",
        item.cantidad_requerida,
    )

    nueva_reposicion = cambios.get(
        "permite_reposicion",
        item.permite_reposicion,
    )

    tipo_control, _ = _validar_item(
        db=db,
        tipo_control=nuevo_tipo,
        producto_id=nuevo_producto_id,
        cantidad_requerida=(
            nueva_cantidad
        ),
        permite_reposicion=(
            nueva_reposicion
        ),
    )

    if "orden" in cambios:

        duplicado = db.scalar(
            select(ChecklistHSEItem.id)
            .where(
                ChecklistHSEItem.checklist_id
                == checklist.id,

                ChecklistHSEItem.orden
                == cambios["orden"],

                ChecklistHSEItem.id
                != item.id,
            )
        )

        if duplicado is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Ya existe otro item "
                    "con ese orden."
                ),
            )

        item.orden = cambios["orden"]

    if "descripcion" in cambios:
        item.descripcion = (
            cambios[
                "descripcion"
            ].strip()
        )

    item.tipo_control = tipo_control

    if "producto_id" in cambios:
        item.producto_id = (
            cambios["producto_id"]
        )

    if "cantidad_requerida" in cambios:
        item.cantidad_requerida = (
            cambios[
                "cantidad_requerida"
            ]
        )

    if "unidad" in cambios:
        item.unidad = _texto(
            cambios["unidad"]
        )

    if "obligatorio" in cambios:
        item.obligatorio = (
            cambios["obligatorio"]
        )

    if "permite_reposicion" in cambios:
        item.permite_reposicion = (
            cambios[
                "permite_reposicion"
            ]
        )

    if "activo" in cambios:
        item.activo = (
            cambios["activo"]
        )

    if "observacion" in cambios:
        item.observacion = _texto(
            cambios["observacion"]
        )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ACTUALIZAR_ITEM_CHECKLIST_HSE",
        entidad="CHECKLIST_HSE_ITEM",
        entidad_id=item.id,
        detalle=(
            f"Actualizado item "
            f"{item.codigo} de "
            f"{checklist.codigo} "
            f"v{checklist.version}"
        ),
    )

    db.flush()

    return _respuesta_checklist(
        db,
        checklist,
    )