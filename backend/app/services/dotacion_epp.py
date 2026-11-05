from app.services.proyecto_scope import contexto_operativo_verificado, contexto_sesion_verificado
from datetime import date
from decimal import Decimal

from fastapi import HTTPException

from sqlalchemy import (
    or_,
    select,
)

from sqlalchemy.orm import Session

from app.models.almacen import Almacen
from app.models.cargo import Cargo

from app.models.entrega_epp import (
    EntregaEPP,
    EntregaEPPDetalle,
)

from app.models.matriz_epp import (
    MatrizEPP,
    MatrizEPPDetalle,
)

from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)

from app.models.producto import Producto
from app.models.producto_epp import ProductoEPP
from app.models.stock import StockAlmacen
from app.models.tipo_epp import TipoEPP
from app.models.trabajador import Trabajador

from app.schemas.dotacion_epp import (
    DotacionEPPItem,
    DotacionEPPTrabajadorRespuesta,
    VarianteEPPDisponible,
)
from app.services.vida_util_epp import (
    sumar_vida_util,
)
from app.services.almacen_operativo import ROLES_HSE, almacen_por_rol, codigo_rol, filtro_roles, rol_almacen, rol_de_codigo, error_configuracion


# =========================================================
# MATRIZ VIGENTE
# =========================================================


def _obtener_matriz_actual(
    db: Session,
    cargo_id: int,
    fecha_referencia: date,
) -> MatrizEPP:

    matrices = db.scalars(
        select(MatrizEPP)
        .where(
            MatrizEPP.cargo_id
            == cargo_id,

            MatrizEPP.activo.is_(True),

            or_(
                MatrizEPP.vigencia_desde.is_(None),
                MatrizEPP.vigencia_desde
                <= fecha_referencia,
            ),

            or_(
                MatrizEPP.vigencia_hasta.is_(None),
                MatrizEPP.vigencia_hasta
                >= fecha_referencia,
            ),
        )
        .order_by(
            MatrizEPP.vigencia_desde.desc(),
            MatrizEPP.id.desc(),
        )
    ).all()

    if not matrices:
        raise HTTPException(
            status_code=409,
            detail=(
                "El cargo del trabajador no tiene "
                "una matriz EPP vigente."
            ),
        )

    if len(matrices) > 1:
        raise HTTPException(
            status_code=409,
            detail=(
                "El cargo tiene mas de una matriz "
                "EPP vigente. Corrija las vigencias."
            ),
        )

    return matrices[0]


# =========================================================
# VARIANTES / TALLAS DISPONIBLES
# =========================================================


def _listar_variantes(
    db: Session,
    almacen_id: int,
    tipo_epp_id: int,
) -> list[VarianteEPPDisponible]:

    filas = db.execute(
        select(
            ProductoEPP,
            Producto,
            StockAlmacen,
        )
        .join(
            Producto,
            Producto.id
            == ProductoEPP.producto_id,
        )
        .outerjoin(
            StockAlmacen,
            (
                StockAlmacen.producto_id
                == Producto.id
            )
            & (
                StockAlmacen.almacen_id
                == almacen_id
            ),
        )
        .where(
            ProductoEPP.tipo_epp_id
            == tipo_epp_id,

            ProductoEPP.activo.is_(True),

            Producto.activo.is_(True),
        )
        .order_by(
            ProductoEPP.talla,
            Producto.descripcion,
            Producto.id,
        )
    ).all()

    respuesta = []

    for (
        producto_epp,
        producto,
        stock,
    ) in filas:

        stock_actual = (
            Decimal(stock.cantidad)
            if stock is not None
            else Decimal("0")
        )

        reservado = (
            Decimal(stock.reservado)
            if stock is not None
            else Decimal("0")
        )

        disponible = (
            stock_actual
            - reservado
        )

        stock_minimo = Decimal(
            producto_epp.stock_minimo
            or 0
        )

        respuesta.append(
            VarianteEPPDisponible(
                producto_epp_id=(
                    producto_epp.id
                ),
                producto_id=producto.id,
                codigo=producto.codigo,
                descripcion=(
                    producto.descripcion
                ),
                marca=producto.marca,
                talla=producto_epp.talla,
                unidad=producto.unidad,
                stock_actual=stock_actual,
                stock_reservado=reservado,
                stock_disponible=disponible,
                stock_minimo=stock_minimo,
                bajo_stock_minimo=(
                    disponible
                    <= stock_minimo
                ),
            )
        )

    return respuesta


# =========================================================
# CONSULTAR DOTACIÓN DEL TRABAJADOR
# =========================================================


def consultar_dotacion_trabajador(
    db: Session,
    trabajador_id: int,
    usuario_rol: str,
) -> DotacionEPPTrabajadorRespuesta:

    contexto_sesion_verificado(db, usuario_rol, permiso_codigo='trabajadores.dotacion.ver')
    rol = usuario_rol.strip().upper()

    if rol not in {
        "ADMIN",
        "HSE",
    }:
        raise HTTPException(
            status_code=403,
            detail=(
                "Solo HSE o Administracion pueden "
                "consultar la dotacion EPP."
            ),
        )

    fecha_referencia = date.today()

    # =====================================================
    # 1. TRABAJADOR
    # =====================================================

    trabajador = db.scalar(
        select(Trabajador)
        .where(
            Trabajador.id
            == trabajador_id
        )
    )

    if trabajador is None:
        raise HTTPException(
            status_code=404,
            detail="Trabajador no encontrado.",
        )

    if not trabajador.activo:
        raise HTTPException(
            status_code=400,
            detail=(
                "El trabajador esta inactivo."
            ),
        )

    if trabajador.cargo_id is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El trabajador no tiene "
                "un cargo asignado."
            ),
        )

    cargo = db.get(
        Cargo,
        trabajador.cargo_id,
    )

    if cargo is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "El cargo asignado al trabajador "
                "no existe."
            ),
        )

    # =====================================================
    # 2. MATRIZ ACTUAL
    # =====================================================

    matriz = _obtener_matriz_actual(
        db=db,
        cargo_id=cargo.id,
        fecha_referencia=(
            fecha_referencia
        ),
    )

    # =====================================================
    # 3. HSE-EPP
    # =====================================================

    almacen = db.scalar(
        select(Almacen)
        .where(
            filtro_roles("EPP")
        )
    )

    if almacen is None:
        raise HTTPException(
            status_code=409,
            detail=(
                error_configuracion("EPP").detail
            ),
        )

    # =====================================================
    # 4. REQUISITOS DE LA MATRIZ
    # =====================================================

    requisitos = db.execute(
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

    if not requisitos:
        raise HTTPException(
            status_code=409,
            detail=(
                "La matriz EPP vigente no tiene "
                "detalles configurados."
            ),
        )

    ids_tipos = [
        tipo.id
        for _, tipo
        in requisitos
    ]

    # =====================================================
    # 5. TODAS LAS ENTREGAS HISTÓRICAS RELEVANTES
    #
    # Se ordenan de más reciente a más antigua.
    # Guardaremos solo la última por tipo.
    # =====================================================

    from app.services.entrega_epp import _filas_historial_vida_util
    filas_historial = _filas_historial_vida_util(db, trabajador.id, ids_tipos, fecha_referencia)

    ultima_por_tipo = {}

    for (
        detalle_epp,
        movimiento,
        movimiento_detalle,
        producto_epp,
        producto,
    ) in filas_historial:

        tipo_id = (
            producto_epp.tipo_epp_id
        )

        if tipo_id not in ultima_por_tipo:
            ultima_por_tipo[
                tipo_id
            ] = {
                "detalle_epp": detalle_epp,
                "movimiento": movimiento,
                "movimiento_detalle": (
                    movimiento_detalle
                ),
                "producto_epp": (
                    producto_epp
                ),
                "producto": producto,
            }

    # =====================================================
    # 6. CONSTRUIR ESTADO POR TIPO
    # =====================================================

    items = []

    total_cumplidos = 0
    total_pendientes = 0
    total_por_vencer = 0
    total_vencidos = 0

    DIAS_ALERTA = 30

    for (
        requisito,
        tipo_epp,
    ) in requisitos:

        ultima = ultima_por_tipo.get(
            tipo_epp.id
        )

        cantidad_requerida = Decimal(
            requisito.cantidad_requerida
        )

        vida_matriz_valor = (
            requisito.vida_util_valor
        )
        vida_matriz_unidad = (
            requisito.vida_util_unidad
        )

        vida_general_valor = (
            tipo_epp.vida_util_valor
        )
        vida_general_unidad = (
            tipo_epp.vida_util_unidad
        )

        tiene_entrega = (
            ultima is not None
        )

        ultima_fecha = None
        ultima_cantidad = None

        ultimo_producto_epp_id = None
        ultimo_producto = None
        ultima_talla = None

        motivo_ultima = None

        vida_ultima_valor = None
        vida_ultima_unidad = None

        proxima_reposicion = None
        dias_para_reposicion = None

        cantidad_por_entregar = (
            cantidad_requerida
        )

        cumple = False
        requiere_atencion = True

        # =================================================
        # SIN ENTREGA
        # =================================================

        if ultima is None:
            estado = "SIN_ENTREGA"

        else:
            detalle_epp = ultima[
                "detalle_epp"
            ]

            movimiento = ultima[
                "movimiento"
            ]

            movimiento_detalle = ultima[
                "movimiento_detalle"
            ]

            producto_epp = ultima[
                "producto_epp"
            ]

            producto = ultima[
                "producto"
            ]

            ultima_fecha = (
                movimiento.fecha
            )

            ultima_cantidad = Decimal(
                movimiento_detalle.cantidad
            )

            ultimo_producto_epp_id = (
                producto_epp.id
            )

            ultimo_producto = (
                producto.descripcion
            )

            ultima_talla = (
                producto_epp.talla
            )

            motivo_ultima = (
                detalle_epp.motivo_entrega
            )

            vida_ultima_valor = (
                detalle_epp
                .vida_util_valor_aplicada
            )
            vida_ultima_unidad = (
                detalle_epp
                .vida_util_unidad_aplicada
            )

            # ---------------------------------------------
            # VIGENCIA SEGÚN SNAPSHOT HISTÓRICO
            # ---------------------------------------------

            proxima_reposicion = (
                sumar_vida_util(
                    ultima_fecha,
                    vida_ultima_valor,
                    vida_ultima_unidad,
                )
            )

            if proxima_reposicion is not None:
                dias_para_reposicion = (
                    proxima_reposicion
                    - fecha_referencia
                ).days

            # ---------------------------------------------
            # TIPO EPP INACTIVO
            # ---------------------------------------------

            if not tipo_epp.activo:
                estado = "TIPO_INACTIVO"

                cantidad_por_entregar = (
                    cantidad_requerida
                )

            # ---------------------------------------------
            # VENCIDO
            # ---------------------------------------------

            elif (
                proxima_reposicion
                is not None
                and proxima_reposicion
                < fecha_referencia
            ):
                estado = "VENCIDO"

                cantidad_por_entregar = (
                    cantidad_requerida
                )

                total_vencidos += 1

            # ---------------------------------------------
            # VENCE HOY
            # ---------------------------------------------

            elif (
                proxima_reposicion
                == fecha_referencia
            ):
                estado = "VENCE_HOY"

                cantidad_por_entregar = (
                    cantidad_requerida
                )

            # ---------------------------------------------
            # ENTREGA INCOMPLETA
            # ---------------------------------------------

            elif (
                ultima_cantidad
                < cantidad_requerida
            ):
                estado = "INCOMPLETO"

                cantidad_por_entregar = (
                    cantidad_requerida
                    - ultima_cantidad
                )

            # ---------------------------------------------
            # NO HAY VIDA ÚTIL HISTÓRICA
            # ---------------------------------------------

            elif vida_ultima_valor is None:
                estado = "SIN_VIDA_UTIL"

                cantidad_por_entregar = (
                    Decimal("0")
                )

                cumple = True

            # ---------------------------------------------
            # PRÓXIMO A VENCER
            # ---------------------------------------------

            elif (
                dias_para_reposicion
                is not None
                and dias_para_reposicion
                <= DIAS_ALERTA
            ):
                estado = "POR_VENCER"

                cantidad_por_entregar = (
                    Decimal("0")
                )

                cumple = True

                total_por_vencer += 1

            # ---------------------------------------------
            # VIGENTE
            # ---------------------------------------------

            else:
                estado = "VIGENTE"

                cantidad_por_entregar = (
                    Decimal("0")
                )

                cumple = True
                requiere_atencion = False

        if estado in {
            "VIGENTE",
            "POR_VENCER",
            "SIN_VIDA_UTIL",
        }:
            cumple = True

        if estado == "VIGENTE":
            requiere_atencion = False

        else:
            requiere_atencion = True

        if cumple:
            total_cumplidos += 1

        if cantidad_por_entregar > 0:
            total_pendientes += 1

        variantes = _listar_variantes(
            db=db,
            almacen_id=almacen.id,
            tipo_epp_id=tipo_epp.id,
        )

        items.append(
            DotacionEPPItem(
                tipo_epp_id=tipo_epp.id,
                tipo_epp_codigo=(
                    tipo_epp.codigo
                ),
                tipo_epp=tipo_epp.nombre,
                categoria=(
                    tipo_epp.categoria
                ),
                obligatorio=(
                    requisito.obligatorio
                ),
                cantidad_requerida=(
                    requisito
                    .cantidad_requerida
                ),
                vida_util_valor_matriz=(
                    vida_matriz_valor
                ),
                vida_util_unidad_matriz=(
                    vida_matriz_unidad
                ),
                vida_util_valor_general=(
                    vida_general_valor
                ),
                vida_util_unidad_general=(
                    vida_general_unidad
                ),
                observacion_matriz=(
                    requisito.observacion
                ),
                tiene_entrega_previa=(
                    tiene_entrega
                ),
                ultima_entrega_fecha=(
                    ultima_fecha
                ),
                ultima_entrega_cantidad=(
                    ultima_cantidad
                ),
                ultimo_producto_epp_id=(
                    ultimo_producto_epp_id
                ),
                ultimo_producto=(
                    ultimo_producto
                ),
                ultima_talla=(
                    ultima_talla
                ),
                motivo_ultima_entrega=(
                    motivo_ultima
                ),
                vida_util_valor_ultima_entrega=(
                    vida_ultima_valor
                ),
                vida_util_unidad_ultima_entrega=(
                    vida_ultima_unidad
                ),
                proxima_reposicion=(
                    proxima_reposicion
                ),
                dias_para_reposicion=(
                    dias_para_reposicion
                ),
                estado=estado,
                cantidad_por_entregar=(
                    cantidad_por_entregar
                ),
                cumple_dotacion=cumple,
                requiere_atencion=(
                    requiere_atencion
                ),
                variantes=variantes,
            )
        )

    total_requeridos = len(items)

    dotacion_completa = (
        total_pendientes == 0
        and total_vencidos == 0
    )

    return DotacionEPPTrabajadorRespuesta(
        trabajador_id=trabajador.id,
        trabajador=(
            trabajador.nombre_completo
        ),
        documento=trabajador.documento,
        cargo_id=cargo.id,
        cargo=cargo.nombre,
        fecha_referencia=(
            fecha_referencia
        ),
        matriz_epp_id=matriz.id,
        matriz_epp=matriz.nombre,
        matriz_vigencia_desde=(
            matriz.vigencia_desde
        ),
        matriz_vigencia_hasta=(
            matriz.vigencia_hasta
        ),
        total_tipos_requeridos=(
            total_requeridos
        ),
        total_cumplidos=(
            total_cumplidos
        ),
        total_pendientes=(
            total_pendientes
        ),
        total_por_vencer=(
            total_por_vencer
        ),
        total_vencidos=(
            total_vencidos
        ),
        dotacion_completa=(
            dotacion_completa
        ),
        items=items,
    )