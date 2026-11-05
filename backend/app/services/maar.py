from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from datetime import date
from uuid import uuid4

from fastapi import HTTPException

from sqlalchemy import (
    func,
    select,
)

from sqlalchemy.orm import Session

from app.models.cargo import Cargo

from app.models.maar import (
    MAAR,
    MAAREvidencia,
    MAARSeguimiento,
)

from app.models.proyecto import Proyecto
from app.models.trabajador import Trabajador

from app.schemas.maar import (
    MAARAnular,
    MAARCerrar,
    MAARCrear,
    MAARHistorialRespuesta,
    MAARRespuesta,
    MAARSeguimientoCrear,
    MAARSeguimientoRespuesta,
)

from app.services.auditoria import (
    registrar_auditoria,
)


TIPOS_HALLAZGO_VALIDOS = {
    "ACTO_INSEGURO",
    "CONDICION_INSEGURA",
    "ACTO_Y_CONDICION",
    "OBSERVACION_POSITIVA",
    "OTRO",
}


NIVELES_RIESGO_VALIDOS = {
    "BAJO",
    "MEDIO",
    "ALTO",
    "CRITICO",
}


ESTADOS_VALIDOS = {
    "ABIERTO",
    "EN_SEGUIMIENTO",
    "CERRADO",
    "ANULADO",
}


TIPOS_SEGUIMIENTO_VALIDOS = {
    "SEGUIMIENTO",
    "CORRECCION",
    "VERIFICACION",
}


ESTADOS_TERMINALES = {
    "CERRADO",
    "ANULADO",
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


def _obtener_maar(
    db: Session,
    maar_id: int,
    bloquear: bool = False,
) -> MAAR:

    stmt = (
        select(MAAR)
        .where(
            MAAR.id == maar_id
        )
    )

    if bloquear:
        stmt = stmt.with_for_update()

    maar = db.scalar(stmt)

    if maar is None:
        raise HTTPException(
            status_code=404,
            detail="MAAR no encontrado.",
        )

    return maar


def _obtener_proyecto(
    db: Session,
    proyecto_id: int,
) -> Proyecto:

    proyecto = db.get(
        Proyecto,
        proyecto_id,
    )

    if proyecto is None:
        raise HTTPException(
            status_code=404,
            detail="Proyecto no encontrado.",
        )

    estado = getattr(
        proyecto,
        "estado",
        None,
    )

    if (
        estado is not None
        and str(
            estado
        ).strip().upper()
        != "ACTIVO"
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "El proyecto esta inactivo."
            ),
        )

    return proyecto


def _obtener_trabajador(
    db: Session,
    trabajador_id: int | None,
    etiqueta: str,
) -> Trabajador | None:

    if trabajador_id is None:
        return None

    trabajador = db.get(
        Trabajador,
        trabajador_id,
    )

    if trabajador is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"{etiqueta} no encontrado."
            ),
        )

    if not trabajador.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                f"{etiqueta} esta inactivo."
            ),
        )

    return trabajador


def _nombre_proyecto(
    proyecto: Proyecto | None,
) -> str | None:

    if proyecto is None:
        return None

    for atributo in (
        "nombre",
        "proyecto",
        "descripcion",
    ):
        valor = getattr(
            proyecto,
            atributo,
            None,
        )

        if valor:
            return str(valor)

    return f"Proyecto {proyecto.id}"


def _nombre_cargo(
    db: Session,
    trabajador: Trabajador | None,
) -> str | None:

    if trabajador is None:
        return None

    cargo_id = getattr(
        trabajador,
        "cargo_id",
        None,
    )

    if cargo_id is None:
        return None

    cargo = db.get(
        Cargo,
        cargo_id,
    )

    if cargo is None:
        return None

    for atributo in (
        "nombre",
        "cargo",
        "descripcion",
    ):
        valor = getattr(
            cargo,
            atributo,
            None,
        )

        if valor:
            return str(valor)

    return f"Cargo {cargo.id}"


def _validar_tipo_hallazgo(
    tipo: str,
) -> str:

    tipo = (
        tipo
        .strip()
        .upper()
    )

    if (
        tipo
        not in TIPOS_HALLAZGO_VALIDOS
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Tipo de hallazgo MAAR "
                "no valido."
            ),
        )

    return tipo


def _validar_nivel_riesgo(
    nivel: str,
) -> str:

    nivel = (
        nivel
        .strip()
        .upper()
    )

    if (
        nivel
        not in NIVELES_RIESGO_VALIDOS
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Nivel de riesgo MAAR "
                "no valido."
            ),
        )

    return nivel


def _respuesta_seguimiento(
    seguimiento: MAARSeguimiento,
) -> MAARSeguimientoRespuesta:

    return MAARSeguimientoRespuesta(
        id=seguimiento.id,
        maar_id=seguimiento.maar_id,
        fecha=seguimiento.fecha,
        tipo=seguimiento.tipo,
        comentario=seguimiento.comentario,
        porcentaje_avance=(
            seguimiento.porcentaje_avance
        ),
        responsable_id=(
            seguimiento.responsable_id
        ),
        responsable=(
            seguimiento
            .responsable_nombre_snapshot
        ),
        usuario_id=(
            seguimiento.usuario_id
        ),
        creado_en=(
            seguimiento.creado_en
        ),
    )


def _respuesta_maar(
    db: Session,
    maar: MAAR,
) -> MAARRespuesta:

    proyecto = db.get(
        Proyecto,
        maar.proyecto_id,
    )

    total_seguimientos = (
        db.scalar(
            select(
                func.count(
                    MAARSeguimiento.id
                )
            )
            .where(
                MAARSeguimiento.maar_id
                == maar.id
            )
        )
        or 0
    )

    total_evidencias = (
        db.scalar(
            select(
                func.count(
                    MAAREvidencia.id
                )
            )
            .where(
                MAAREvidencia.maar_id
                == maar.id
            )
        )
        or 0
    )

    return MAARRespuesta(
        id=maar.id,
        codigo=maar.codigo,
        fecha=maar.fecha,

        proyecto_id=maar.proyecto_id,
        proyecto=_nombre_proyecto(
            proyecto
        ),

        trabajador_observado_id=(
            maar.trabajador_observado_id
        ),

        trabajador_observado=(
            maar
            .trabajador_nombre_snapshot
        ),

        cargo_snapshot=(
            maar.cargo_snapshot
        ),

        supervisor_id=(
            maar.supervisor_id
        ),

        supervisor=(
            maar
            .supervisor_nombre_snapshot
        ),

        tipo_hallazgo=(
            maar.tipo_hallazgo
        ),

        nivel_riesgo=(
            maar.nivel_riesgo
        ),

        descripcion_hallazgo=(
            maar.descripcion_hallazgo
        ),

        ubicacion=maar.ubicacion,

        accion_inmediata=(
            maar.accion_inmediata
        ),

        accion_correctiva=(
            maar.accion_correctiva
        ),

        responsable_accion_id=(
            maar.responsable_accion_id
        ),

        responsable_accion=(
            maar
            .responsable_nombre_snapshot
        ),

        fecha_compromiso=(
            maar.fecha_compromiso
        ),

        estado=maar.estado,

        fecha_cierre=(
            maar.fecha_cierre
        ),

        resultado_cierre=(
            maar.resultado_cierre
        ),

        motivo_anulacion=(
            maar.motivo_anulacion
        ),

        usuario_creador_id=(
            maar.usuario_creador_id
        ),

        usuario_cierre_id=(
            maar.usuario_cierre_id
        ),

        total_seguimientos=int(
            total_seguimientos
        ),

        total_evidencias=int(
            total_evidencias
        ),

        creado_en=maar.creado_en,
        actualizado_en=(
            maar.actualizado_en
        ),
    )


# =========================================================
# CREAR
# =========================================================


def crear_maar(
    db: Session,
    datos: MAARCrear,
    usuario_id: int,
) -> MAARRespuesta:

    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo='maar.crear')
    tipo_hallazgo = (
        _validar_tipo_hallazgo(
            datos.tipo_hallazgo
        )
    )

    nivel_riesgo = (
        _validar_nivel_riesgo(
            datos.nivel_riesgo
        )
    )

    proyecto = _obtener_proyecto(
        db=db,
        proyecto_id=datos.proyecto_id,
    )

    trabajador = (
        _obtener_trabajador(
            db=db,
            trabajador_id=(
                datos
                .trabajador_observado_id
            ),
            etiqueta=(
                "Trabajador observado"
            ),
        )
    )

    # Un acto inseguro necesariamente
    # involucra una persona observada.
    if (
        tipo_hallazgo
        in {
            "ACTO_INSEGURO",
            "ACTO_Y_CONDICION",
        }
        and trabajador is None
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Debe indicar el trabajador "
                "observado para este tipo "
                "de hallazgo."
            ),
        )

    supervisor = (
        _obtener_trabajador(
            db=db,
            trabajador_id=(
                datos.supervisor_id
            ),
            etiqueta="Supervisor",
        )
    )

    responsable = (
        _obtener_trabajador(
            db=db,
            trabajador_id=(
                datos.responsable_accion_id
            ),
            etiqueta=(
                "Responsable de la accion"
            ),
        )
    )

    if (
        datos.fecha_compromiso is not None
        and datos.fecha_compromiso
        < datos.fecha
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "La fecha de compromiso "
                "no puede ser anterior "
                "a la fecha del MAAR."
            ),
        )

    descripcion = _texto(
        datos.descripcion_hallazgo
    )

    if descripcion is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Debe indicar la descripcion "
                "del hallazgo."
            ),
        )

    # codigo es NOT NULL.
    # Se usa un valor temporal unico
    # hasta obtener el ID.
    codigo_temporal = (
        "TMP-MAAR-"
        + uuid4().hex
    )

    maar = MAAR(
        codigo=codigo_temporal,
        fecha=datos.fecha,

        proyecto_id=proyecto.id,

        trabajador_observado_id=(
            trabajador.id
            if trabajador is not None
            else None
        ),

        trabajador_nombre_snapshot=(
            trabajador.nombre_completo
            if trabajador is not None
            else None
        ),

        cargo_snapshot=(
            _nombre_cargo(
                db,
                trabajador,
            )
        ),

        supervisor_id=(
            supervisor.id
            if supervisor is not None
            else None
        ),

        supervisor_nombre_snapshot=(
            supervisor.nombre_completo
            if supervisor is not None
            else None
        ),

        tipo_hallazgo=tipo_hallazgo,
        nivel_riesgo=nivel_riesgo,

        descripcion_hallazgo=descripcion,

        ubicacion=_texto(
            datos.ubicacion
        ),

        accion_inmediata=_texto(
            datos.accion_inmediata
        ),

        accion_correctiva=_texto(
            datos.accion_correctiva
        ),

        responsable_accion_id=(
            responsable.id
            if responsable is not None
            else None
        ),

        responsable_nombre_snapshot=(
            responsable.nombre_completo
            if responsable is not None
            else None
        ),

        fecha_compromiso=(
            datos.fecha_compromiso
        ),

        estado="ABIERTO",

        fecha_cierre=None,
        resultado_cierre=None,
        motivo_anulacion=None,

        usuario_creador_id=usuario_id,
        usuario_cierre_id=None,
    )

    db.add(maar)
    db.flush()

    maar.codigo = (
        f"MAAR-{maar.id:08d}"
    )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CREAR_MAAR",
        entidad="MAAR",
        entidad_id=maar.id,
        detalle=(
            f"Creado {maar.codigo} "
            f"{tipo_hallazgo} "
            f"riesgo {nivel_riesgo}"
        ),
    )

    db.flush()

    return _respuesta_maar(
        db,
        maar,
    )


# =========================================================
# LISTAR
# =========================================================


def listar_maars(
    db: Session,
    proyecto_id: int | None = None,
    estado: str | None = None,
    tipo_hallazgo: str | None = None,
    nivel_riesgo: str | None = None,
    trabajador_observado_id: int | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
) -> list[MAARRespuesta]:

    actor = contexto_sesion_verificado(db, permiso_codigo='maar.ver')
    if (
        fecha_desde is not None
        and fecha_hasta is not None
        and fecha_hasta < fecha_desde
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "fecha_hasta no puede ser "
                "anterior a fecha_desde."
            ),
        )

    stmt = select(MAAR)

    if proyecto_id is not None:
        stmt = stmt.where(
            MAAR.proyecto_id
            == proyecto_id
        )

    if estado is not None:

        estado_limpio = (
            estado
            .strip()
            .upper()
        )

        if (
            estado_limpio
            not in ESTADOS_VALIDOS
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Estado MAAR no valido."
                ),
            )

        stmt = stmt.where(
            MAAR.estado
            == estado_limpio
        )

    if tipo_hallazgo is not None:

        tipo_limpio = (
            _validar_tipo_hallazgo(
                tipo_hallazgo
            )
        )

        stmt = stmt.where(
            MAAR.tipo_hallazgo
            == tipo_limpio
        )

    if nivel_riesgo is not None:

        nivel_limpio = (
            _validar_nivel_riesgo(
                nivel_riesgo
            )
        )

        stmt = stmt.where(
            MAAR.nivel_riesgo
            == nivel_limpio
        )

    if trabajador_observado_id is not None:
        stmt = stmt.where(
            MAAR.trabajador_observado_id
            == trabajador_observado_id
        )

    if fecha_desde is not None:
        stmt = stmt.where(
            MAAR.fecha
            >= fecha_desde
        )

    if fecha_hasta is not None:
        stmt = stmt.where(
            MAAR.fecha
            <= fecha_hasta
        )

    stmt = stmt.order_by(
        MAAR.fecha.desc(),
        MAAR.id.desc(),
    )

    maars = db.scalars(
        stmt
    ).all()

    return [
        _respuesta_maar(
            db,
            maar,
        )
        for maar in maars
    ]


# =========================================================
# OBTENER
# =========================================================


def obtener_maar(
    db: Session,
    maar_id: int,
) -> MAARRespuesta:

    actor = contexto_sesion_verificado(db, permiso_codigo='maar.ver')
    maar = _obtener_maar(
        db=db,
        maar_id=maar_id,
    )

    return _respuesta_maar(
        db,
        maar,
    )


# =========================================================
# AGREGAR SEGUIMIENTO
# =========================================================


def agregar_seguimiento_maar(
    db: Session,
    maar_id: int,
    datos: MAARSeguimientoCrear,
    usuario_id: int,
) -> MAARSeguimientoRespuesta:

    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo='maar.seguimientos.crear')
    maar = _obtener_maar(
        db=db,
        maar_id=maar_id,
        bloquear=True,
    )

    if (
        maar.estado
        in ESTADOS_TERMINALES
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "No puede agregarse seguimiento "
                "a un MAAR cerrado o anulado."
            ),
        )

    if datos.fecha < maar.fecha:
        raise HTTPException(
            status_code=400,
            detail=(
                "La fecha del seguimiento "
                "no puede ser anterior "
                "a la fecha del MAAR."
            ),
        )

    tipo = (
        datos.tipo
        .strip()
        .upper()
    )

    if (
        tipo
        not in TIPOS_SEGUIMIENTO_VALIDOS
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Tipo de seguimiento no valido. "
                "Use SEGUIMIENTO, CORRECCION "
                "o VERIFICACION."
            ),
        )

    comentario = _texto(
        datos.comentario
    )

    if comentario is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Debe indicar el comentario "
                "del seguimiento."
            ),
        )

    responsable = (
        _obtener_trabajador(
            db=db,
            trabajador_id=(
                datos.responsable_id
            ),
            etiqueta=(
                "Responsable del seguimiento"
            ),
        )
    )

    seguimiento = MAARSeguimiento(
        maar_id=maar.id,
        fecha=datos.fecha,
        tipo=tipo,
        comentario=comentario,

        porcentaje_avance=(
            datos.porcentaje_avance
        ),

        responsable_id=(
            responsable.id
            if responsable is not None
            else None
        ),

        responsable_nombre_snapshot=(
            responsable.nombre_completo
            if responsable is not None
            else None
        ),

        usuario_id=usuario_id,
    )

    db.add(seguimiento)

    if maar.estado == "ABIERTO":
        maar.estado = (
            "EN_SEGUIMIENTO"
        )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="AGREGAR_SEGUIMIENTO_MAAR",
        entidad="MAAR",
        entidad_id=maar.id,
        detalle=(
            f"Seguimiento {tipo} "
            f"agregado a {maar.codigo}"
        ),
    )

    db.flush()

    return _respuesta_seguimiento(
        seguimiento
    )


# =========================================================
# HISTORIAL
# =========================================================


def obtener_historial_maar(db: Session, maar_id: int) -> MAARHistorialRespuesta:
    contexto_sesion_verificado(db, permiso_codigo='maar.seguimientos.ver')
    return _historial_maar(db, maar_id)


def _historial_maar(
    db: Session,
    maar_id: int,
) -> MAARHistorialRespuesta:

    maar = _obtener_maar(
        db=db,
        maar_id=maar_id,
    )

    seguimientos = db.scalars(
        select(
            MAARSeguimiento
        )
        .where(
            MAARSeguimiento.maar_id
            == maar.id
        )
        .order_by(
            MAARSeguimiento.fecha.desc(),
            MAARSeguimiento.id.desc(),
        )
    ).all()

    respuestas = [
        _respuesta_seguimiento(
            seguimiento
        )
        for seguimiento
        in seguimientos
    ]

    return MAARHistorialRespuesta(
        maar=_respuesta_maar(
            db,
            maar,
        ),

        total_seguimientos=len(
            respuestas
        ),

        seguimientos=respuestas,
    )


# =========================================================
# CERRAR
# =========================================================


def cerrar_maar(
    db: Session,
    maar_id: int,
    datos: MAARCerrar,
    usuario_id: int,
) -> MAARHistorialRespuesta:

    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo='maar.cerrar')
    maar = _obtener_maar(
        db=db,
        maar_id=maar_id,
        bloquear=True,
    )

    if maar.estado == "CERRADO":
        raise HTTPException(
            status_code=409,
            detail=(
                "El MAAR ya se encuentra "
                "cerrado."
            ),
        )

    if maar.estado == "ANULADO":
        raise HTTPException(
            status_code=409,
            detail=(
                "No puede cerrarse "
                "un MAAR anulado."
            ),
        )

    if (
        datos.fecha_cierre
        < maar.fecha
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "La fecha de cierre no puede "
                "ser anterior a la fecha "
                "del MAAR."
            ),
        )

    resultado = _texto(
        datos.resultado_cierre
    )

    if resultado is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Debe indicar el resultado "
                "del cierre."
            ),
        )

    maar.estado = "CERRADO"
    maar.fecha_cierre = (
        datos.fecha_cierre
    )
    maar.resultado_cierre = resultado
    maar.usuario_cierre_id = (
        usuario_id
    )

    seguimiento_cierre = (
        MAARSeguimiento(
            maar_id=maar.id,
            fecha=datos.fecha_cierre,
            tipo="CIERRE",
            comentario=resultado,
            porcentaje_avance=100,
            responsable_id=None,
            responsable_nombre_snapshot=None,
            usuario_id=usuario_id,
        )
    )

    db.add(
        seguimiento_cierre
    )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="CERRAR_MAAR",
        entidad="MAAR",
        entidad_id=maar.id,
        detalle=(
            f"Cerrado {maar.codigo}"
        ),
    )

    db.flush()

    return _historial_maar(
        db=db,
        maar_id=maar.id,
    )


# =========================================================
# ANULAR
# =========================================================


def anular_maar(
    db: Session,
    maar_id: int,
    datos: MAARAnular,
    usuario_id: int,
) -> MAARRespuesta:

    actor = contexto_operativo_verificado(db, usuario_id, permiso_codigo='maar.anular')
    maar = _obtener_maar(
        db=db,
        maar_id=maar_id,
        bloquear=True,
    )

    if maar.estado == "CERRADO":
        raise HTTPException(
            status_code=409,
            detail=(
                "No puede anularse "
                "un MAAR cerrado."
            ),
        )

    if maar.estado == "ANULADO":
        raise HTTPException(
            status_code=409,
            detail=(
                "El MAAR ya se encuentra "
                "anulado."
            ),
        )

    motivo = _texto(
        datos.motivo_anulacion
    )

    if motivo is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Debe indicar el motivo "
                "de anulacion."
            ),
        )

    maar.estado = "ANULADO"

    maar.motivo_anulacion = (
        motivo
    )

    db.flush()

    registrar_auditoria(
        db=db,
        usuario_id=usuario_id,
        accion="ANULAR_MAAR",
        entidad="MAAR",
        entidad_id=maar.id,
        detalle=(
            f"Anulado {maar.codigo}: "
            f"{motivo}"
        ),
    )

    db.flush()

    return _respuesta_maar(
        db,
        maar,
    )