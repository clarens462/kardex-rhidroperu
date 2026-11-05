from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from hashlib import sha256
import os
from app.services.documento_compra import ruta_empresarial_documento
from pathlib import Path

from app.core.storage import storage_root
from uuid import uuid4

from fastapi import (
    HTTPException,
    UploadFile,
)

from sqlalchemy import (
    select,
)

from sqlalchemy.exc import (
    IntegrityError,
)

from sqlalchemy.orm import Session

from app.models.maar import (
    MAAR,
    MAAREvidencia,
    MAARSeguimiento,
)

from app.models.usuario import Usuario

from app.schemas.maar_evidencia import (
    MAAREvidenciaRespuesta,
    MAAREvidenciasListadoRespuesta,
)

from app.services.auditoria import (
    registrar_auditoria,
)


# =========================================================
# CONFIGURACION
# =========================================================


MAX_ARCHIVO_BYTES = (
    20 * 1024 * 1024
)


STORAGE_MAAR = (
    storage_root()
    / "maar"
)


TIPOS_EVIDENCIA_VALIDOS = {
    "APERTURA",
    "SEGUIMIENTO",
    "CIERRE",
}


MIMES_VALIDOS = {
    "application/pdf",
    "image/jpeg",
    "image/png",
}


# =========================================================
# UTILIDADES
# =========================================================


def _validar_rol_hse(
    usuario_rol: str,
) -> None:

    rol = (
        usuario_rol
        .strip()
        .upper()
    )

    if rol not in {
        "ADMIN",
        "HSE",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo HSE o Administracion "
                "pueden acceder a evidencias MAAR."
            ),
        )


def _obtener_maar(
    db: Session,
    maar_id: int,
) -> MAAR:

    maar = db.get(
        MAAR,
        maar_id,
    )

    if maar is None:
        raise HTTPException(
            status_code=404,
            detail="MAAR no encontrado.",
        )

    return maar


def _sufijo_evidencia_maar(maar: MAAR) -> Path:
    codigo = maar.codigo
    if (not codigo or codigo in {'.', '..'} or Path(codigo).name != codigo
            or any(c in codigo for c in ('/', '\\', ':'))):
        raise HTTPException(status_code=500, detail='La ruta almacenada de la evidencia no es valida.')
    return Path(str(maar.fecha.year)) / f"{maar.fecha.month:02d}" / codigo


def _detectar_archivo(
    contenido: bytes,
) -> tuple[
    str,
    str,
    set[str],
]:

    if b"%PDF-" in contenido[:1024]:
        return (
            "application/pdf",
            ".pdf",
            {
                ".pdf",
            },
        )

    if contenido.startswith(
        b"\xFF\xD8\xFF"
    ):
        return (
            "image/jpeg",
            ".jpg",
            {
                ".jpg",
                ".jpeg",
            },
        )

    if contenido.startswith(
        b"\x89PNG\r\n\x1a\n"
    ):
        return (
            "image/png",
            ".png",
            {
                ".png",
            },
        )

    raise HTTPException(
        status_code=415,
        detail=(
            "Formato de archivo no permitido. "
            "Solo se aceptan PDF, JPG, JPEG "
            "o PNG."
        ),
    )


# =========================================================
# VALIDAR CONTEXTO DE LA EVIDENCIA
# =========================================================


def _validar_contexto_evidencia(
    db: Session,
    maar: MAAR,
    tipo_evidencia: str,
    seguimiento_id: int | None,
) -> MAARSeguimiento | None:

    tipo = (
        tipo_evidencia
        .strip()
        .upper()
    )

    if tipo not in TIPOS_EVIDENCIA_VALIDOS:
        raise HTTPException(
            status_code=400,
            detail=(
                "Tipo de evidencia MAAR "
                "no valido."
            ),
        )

    if maar.estado == "ANULADO":
        raise HTTPException(
            status_code=409,
            detail=(
                "No pueden agregarse evidencias "
                "a un MAAR anulado."
            ),
        )

    seguimiento = None

    if seguimiento_id is not None:

        seguimiento = db.get(
            MAARSeguimiento,
            seguimiento_id,
        )

        if seguimiento is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Seguimiento MAAR "
                    "no encontrado."
                ),
            )

        if (
            seguimiento.maar_id
            != maar.id
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "El seguimiento indicado "
                    "no pertenece a este MAAR."
                ),
            )

    # =====================================================
    # APERTURA
    # =====================================================

    if tipo == "APERTURA":

        if seguimiento_id is not None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Una evidencia de APERTURA "
                    "no debe asociarse a "
                    "un seguimiento."
                ),
            )

        if maar.estado == "CERRADO":
            raise HTTPException(
                status_code=409,
                detail=(
                    "No puede agregarse evidencia "
                    "de APERTURA a un MAAR cerrado."
                ),
            )

    # =====================================================
    # SEGUIMIENTO
    # =====================================================

    elif tipo == "SEGUIMIENTO":

        if seguimiento is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Una evidencia de SEGUIMIENTO "
                    "debe indicar seguimiento_id."
                ),
            )

        if (
            seguimiento.tipo
            == "CIERRE"
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Un seguimiento de tipo CIERRE "
                    "debe utilizar evidencia CIERRE."
                ),
            )

        if maar.estado == "CERRADO":
            raise HTTPException(
                status_code=409,
                detail=(
                    "No puede agregarse evidencia "
                    "de SEGUIMIENTO a un MAAR "
                    "ya cerrado."
                ),
            )

    # =====================================================
    # CIERRE
    # =====================================================

    elif tipo == "CIERRE":

        if maar.estado != "CERRADO":
            raise HTTPException(
                status_code=409,
                detail=(
                    "La evidencia de CIERRE "
                    "solo puede registrarse "
                    "cuando el MAAR esta cerrado."
                ),
            )

        if seguimiento is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "La evidencia de CIERRE "
                    "debe asociarse al seguimiento "
                    "de cierre."
                ),
            )

        if (
            seguimiento.tipo
            != "CIERRE"
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "La evidencia de CIERRE "
                    "debe asociarse a un "
                    "seguimiento tipo CIERRE."
                ),
            )

    return seguimiento


# =========================================================
# GUARDAR EVIDENCIA
# =========================================================


async def guardar_evidencia_maar(
    db: Session,
    maar_id: int,
    tipo_evidencia: str,
    seguimiento_id: int | None,
    archivo: UploadFile,
    usuario_id: int,
    usuario_rol: str,
) -> tuple[
    MAAREvidenciaRespuesta,
    Path,
]:

    actor = contexto_operativo_verificado(db, usuario_id, usuario_rol, permiso_codigo='maar.evidencias.crear')
    _validar_rol_hse(
        usuario_rol
    )

    maar = _obtener_maar(
        db=db,
        maar_id=maar_id,
    )

    tipo = (
        tipo_evidencia
        .strip()
        .upper()
    )

    seguimiento = (
        _validar_contexto_evidencia(
            db=db,
            maar=maar,
            tipo_evidencia=tipo,
            seguimiento_id=(
                seguimiento_id
            ),
        )
    )

    # =====================================================
    # LEER CON LIMITE
    # =====================================================

    contenido = await archivo.read(
        MAX_ARCHIVO_BYTES + 1
    )

    if not contenido:
        raise HTTPException(
            status_code=400,
            detail=(
                "El archivo esta vacio."
            ),
        )

    if (
        len(contenido)
        > MAX_ARCHIVO_BYTES
    ):
        raise HTTPException(
            status_code=413,
            detail=(
                "El archivo supera el limite "
                "permitido de 20 MB."
            ),
        )

    (
        mime_real,
        extension_guardado,
        extensiones_validas,
    ) = _detectar_archivo(
        contenido
    )

    # =====================================================
    # NOMBRE Y EXTENSION
    # =====================================================

    nombre_original = Path(
        archivo.filename
        or "archivo"
    ).name

    extension_original = (
        Path(nombre_original)
        .suffix
        .lower()
    )

    if (
        extension_original
        not in extensiones_validas
    ):
        raise HTTPException(
            status_code=415,
            detail=(
                "La extension del archivo "
                "no coincide con su "
                "contenido real."
            ),
        )

    if len(nombre_original) > 255:
        nombre_original = (
            nombre_original[-255:]
        )

    # =====================================================
    # SHA-256
    # =====================================================

    hash_archivo = sha256(
        contenido
    ).hexdigest()

    duplicado = db.scalar(
        select(
            MAAREvidencia.id
        )
        .where(
            MAAREvidencia.maar_id
            == maar.id,

            MAAREvidencia.sha256
            == hash_archivo,
        )
        .limit(1)
    )

    if duplicado is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Este mismo archivo ya fue "
                "cargado en el MAAR."
            ),
        )

    # =====================================================
    # CARPETA
    # =====================================================

    carpeta = STORAGE_MAAR / f"tenant_{actor.tenant_id}" / _sufijo_evidencia_maar(maar)
    expected_folder = STORAGE_MAAR.resolve() / carpeta.relative_to(STORAGE_MAAR)
    if carpeta.resolve() != expected_folder:
        raise HTTPException(status_code=500, detail='La ruta de almacenamiento no es valida.')

    carpeta.mkdir(
        parents=True,
        exist_ok=True,
    )

    referencia = (
        f"S{seguimiento.id}"
        if seguimiento is not None
        else "GENERAL"
    )

    nombre_guardado = (
        f"{tipo}_"
        f"{referencia}_"
        f"{uuid4().hex[:12]}"
        f"{extension_guardado}"
    )

    ruta_absoluta = (
        carpeta
        / nombre_guardado
    )

    ruta_temporal = (
        carpeta
        / f".{nombre_guardado}.tmp"
    )

    # =====================================================
    # ESCRITURA ATOMICA
    # =====================================================

    temp_created = False
    final_created = False
    try:
        # Exclusive creation and non-replacing publication prevent collisions
        # from overwriting a pre-existing evidence or becoming cleanup targets.
        with ruta_temporal.open('xb') as stream:
            temp_created = True
            stream.write(contenido)
        os.link(ruta_temporal, ruta_absoluta)
        final_created = True
        ruta_temporal.unlink()
    except Exception:
        if final_created and ruta_absoluta.exists():
            ruta_absoluta.unlink(missing_ok=True)
        if temp_created and ruta_temporal.exists():
            ruta_temporal.unlink(
                missing_ok=True
            )

        raise HTTPException(
            status_code=500,
            detail=(
                "No se pudo almacenar "
                "la evidencia MAAR."
            ),
        )

    # Relativa a backend/storage
    ruta_relativa = (
        ruta_absoluta
        .relative_to(
            STORAGE_MAAR.parent
        )
        .as_posix()
    )

    # =====================================================
    # REGISTRO BD
    # =====================================================

    try:

        evidencia = MAAREvidencia(
            maar_id=maar.id,

            seguimiento_id=(
                seguimiento.id
                if seguimiento is not None
                else None
            ),

            tipo_evidencia=tipo,

            nombre_original=(
                nombre_original
            ),

            nombre_guardado=(
                nombre_guardado
            ),

            ruta_relativa=(
                ruta_relativa
            ),

            mime_type=mime_real,

            tamano_bytes=(
                len(contenido)
            ),

            sha256=hash_archivo,

            usuario_id=usuario_id,
        )

        db.add(evidencia)
        db.flush()

        registrar_auditoria(
            db=db,
            usuario_id=usuario_id,
            accion="SUBIR_EVIDENCIA_MAAR",
            entidad="MAAR_EVIDENCIA",
            entidad_id=evidencia.id,
            detalle=(
                f"{tipo} cargada para "
                f"{maar.codigo}"
            ),
        )

        db.flush()

        usuario = db.get(
            Usuario,
            usuario_id,
        )

        respuesta = (
            MAAREvidenciaRespuesta(
                id=evidencia.id,

                maar_id=maar.id,

                seguimiento_id=(
                    evidencia
                    .seguimiento_id
                ),

                seguimiento_tipo=(
                    seguimiento.tipo
                    if seguimiento
                    is not None
                    else None
                ),

                tipo_evidencia=(
                    evidencia
                    .tipo_evidencia
                ),

                nombre_original=(
                    evidencia
                    .nombre_original
                ),

                mime_type=(
                    evidencia.mime_type
                ),

                tamano_bytes=(
                    evidencia
                    .tamano_bytes
                ),

                sha256=(
                    evidencia.sha256
                ),

                usuario_id=(
                    evidencia.usuario_id
                ),

                usuario_subida=(
                    usuario.username
                    if usuario is not None
                    else None
                ),

                creado_en=(
                    evidencia.creado_en
                ),
            )
        )

        return (
            respuesta,
            ruta_absoluta,
        )

    except IntegrityError:

        if ruta_absoluta.exists():
            ruta_absoluta.unlink(
                missing_ok=True
            )

        raise HTTPException(
            status_code=409,
            detail=(
                "Esta evidencia ya existe "
                "en el MAAR."
            ),
        )

    except Exception:

        if ruta_absoluta.exists():
            ruta_absoluta.unlink(
                missing_ok=True
            )

        raise


# =========================================================
# LISTAR EVIDENCIAS
# =========================================================


def listar_evidencias_maar(
    db: Session,
    maar_id: int,
    usuario_rol: str,
) -> MAAREvidenciasListadoRespuesta:

    actor = contexto_sesion_verificado(db, usuario_rol, permiso_codigo='maar.evidencias.ver')
    _validar_rol_hse(
        usuario_rol
    )

    maar = _obtener_maar(
        db=db,
        maar_id=maar_id,
    )

    filas = db.execute(
        select(
            MAAREvidencia,
            Usuario.username,
            MAARSeguimiento.tipo,
        )
        .outerjoin(
            Usuario,
            Usuario.id
            == MAAREvidencia.usuario_id,
        )
        .outerjoin(
            MAARSeguimiento,
            MAARSeguimiento.id
            == MAAREvidencia.seguimiento_id,
        )
        .where(
            MAAREvidencia.maar_id
            == maar.id
        )
        .order_by(
            MAAREvidencia.creado_en.desc(),
            MAAREvidencia.id.desc(),
        )
    ).all()

    evidencias = []

    for (
        evidencia,
        username,
        seguimiento_tipo,
    ) in filas:

        evidencias.append(
            MAAREvidenciaRespuesta(
                id=evidencia.id,

                maar_id=evidencia.maar_id,

                seguimiento_id=(
                    evidencia
                    .seguimiento_id
                ),

                seguimiento_tipo=(
                    seguimiento_tipo
                ),

                tipo_evidencia=(
                    evidencia
                    .tipo_evidencia
                ),

                nombre_original=(
                    evidencia
                    .nombre_original
                ),

                mime_type=(
                    evidencia.mime_type
                ),

                tamano_bytes=(
                    evidencia
                    .tamano_bytes
                ),

                sha256=(
                    evidencia.sha256
                ),

                usuario_id=(
                    evidencia.usuario_id
                ),

                usuario_subida=(
                    username
                ),

                creado_en=(
                    evidencia.creado_en
                ),
            )
        )

    return (
        MAAREvidenciasListadoRespuesta(
            maar_id=maar.id,
            maar_codigo=maar.codigo,
            total_evidencias=len(
                evidencias
            ),
            evidencias=evidencias,
        )
    )


# =========================================================
# OBTENER ARCHIVO FISICO
# =========================================================


def obtener_archivo_evidencia_maar(
    db: Session,
    maar_id: int,
    evidencia_id: int,
    usuario_rol: str,
) -> tuple[
    MAAREvidencia,
    Path,
]:

    actor = contexto_sesion_verificado(db, usuario_rol, permiso_codigo='maar.evidencias.archivo.ver')
    _validar_rol_hse(
        usuario_rol
    )

    maar = _obtener_maar(
        db=db,
        maar_id=maar_id,
    )

    evidencia = db.scalar(
        select(
            MAAREvidencia
        )
        .where(
            MAAREvidencia.id
            == evidencia_id,

            MAAREvidencia.maar_id
            == maar.id,
        )
    )

    if evidencia is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "Evidencia MAAR "
                "no encontrada."
            ),
        )

    ruta = ruta_empresarial_documento(
        STORAGE_MAAR, evidencia.ruta_relativa, evidencia.nombre_guardado,
        _sufijo_evidencia_maar(maar), actor.tenant_id,
    )

    if not ruta.is_file():
        raise HTTPException(
            status_code=404,
            detail=(
                "El registro de evidencia existe, "
                "pero el archivo fisico "
                "no fue encontrado."
            ),
        )

    if (ruta.stat().st_size != evidencia.tamano_bytes
            or sha256(ruta.read_bytes()).hexdigest() != evidencia.sha256.lower()):
        raise HTTPException(status_code=500, detail='La evidencia almacenada no coincide con su registro.')

    if (
        evidencia.mime_type
        not in MIMES_VALIDOS
    ):
        raise HTTPException(
            status_code=415,
            detail=(
                "El tipo del archivo almacenado "
                "no esta permitido."
            ),
        )

    return (
        evidencia,
        ruta,
    )
