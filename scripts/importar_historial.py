import argparse
import os
import sys
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import win32com.client
from sqlalchemy import func, select


# =========================================================
# RUTAS
# =========================================================

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"

# Importante para que connection.py encuentre backend/.env
os.chdir(BACKEND)

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


from app.database.connection import SessionLocal
from app.models.almacen import Almacen
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.proveedor import Proveedor
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.lote import Lote
from app.models.consumo_fifo import ConsumoFIFO
from app.models.stock import StockAlmacen


ARCHIVO = (
    RAIZ
    / "data"
    / "legacy"
    / "KARDEX_RHIDROPERU.xlsm"
)


# =========================================================
# FUNCIONES DE NORMALIZACION
# =========================================================

def texto(valor):
    if valor is None:
        return ""

    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))

    return str(valor).strip()


def codigo(valor):
    if valor is None:
        return ""

    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))

    if isinstance(valor, int):
        return str(valor)

    valor = str(valor).strip()

    if valor.endswith(".0"):
        try:
            return str(int(float(valor)))
        except ValueError:
            pass

    return valor


def decimal(valor, default="0"):
    if valor in (None, ""):
        return Decimal(default)

    return Decimal(str(valor))


def decimal_nullable(valor):
    if valor in (None, ""):
        return None

    return Decimal(str(valor))


def a_fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()

    if isinstance(valor, date):
        return valor

    raise ValueError(
        f"Fecha no reconocida: {valor!r}"
    )


def a_datetime_nullable(valor):
    if valor in (None, ""):
        return None

    if isinstance(valor, datetime):
        return valor

    if isinstance(valor, date):
        return datetime.combine(
            valor,
            datetime.min.time(),
        )

    return None


def filas_tabla(tabla):
    if tabla.DataBodyRange is None:
        return []

    valores = tabla.DataBodyRange.Value

    if valores is None:
        return []

    if valores and not isinstance(
        valores[0],
        tuple,
    ):
        return [list(valores)]

    return [
        list(fila)
        for fila in valores
    ]


def valor_uniforme(valores):
    limpios = [
        v
        for v in valores
        if v not in (None, "")
    ]

    if not limpios:
        return None

    primero = limpios[0]

    if all(v == primero for v in limpios):
        return primero

    return None


def combinar_textos(valores):
    unicos = []

    for valor in valores:
        valor = texto(valor)

        if valor and valor not in unicos:
            unicos.append(valor)

    if not unicos:
        return None

    return " | ".join(unicos)


# =========================================================
# LEER EXCEL
# =========================================================

def leer_excel():
    if not ARCHIVO.exists():
        raise FileNotFoundError(
            f"No se encontro:\n{ARCHIVO}"
        )

    excel = None
    libro = None

    try:
        excel = win32com.client.DispatchEx(
            "Excel.Application"
        )

        excel.Visible = False
        excel.DisplayAlerts = False

        libro = excel.Workbooks.Open(
            str(ARCHIVO),
            ReadOnly=True,
        )

        # ---------------------------------------------
        # MOVIMIENTOS
        # ---------------------------------------------

        tabla_mov = (
            libro
            .Worksheets("MOVIMIENTOS")
            .ListObjects("tblMovimientos")
        )

        movimientos = [
            fila
            for fila in filas_tabla(tabla_mov)
            if texto(fila[0])
        ]

        # ---------------------------------------------
        # LOTES
        # ---------------------------------------------

        tabla_lotes = (
            libro
            .Worksheets("LOTES")
            .ListObjects("tblLotes")
        )

        lotes = [
            fila
            for fila in filas_tabla(tabla_lotes)
            if texto(fila[0])
        ]

        # ---------------------------------------------
        # FIFO
        # ---------------------------------------------

        tabla_fifo = (
            libro
            .Worksheets("CONSUMO_FIFO")
            .ListObjects("tblConsumoFIFO")
        )

        consumos = [
            fila
            for fila in filas_tabla(tabla_fifo)
            if texto(fila[0])
        ]

        # ---------------------------------------------
        # STOCK
        # ---------------------------------------------

        tabla_stock = (
            libro
            .Worksheets("STOCK")
            .ListObjects("tblStock")
        )

        stock = [
            fila
            for fila in filas_tabla(tabla_stock)
            if codigo(fila[0])
        ]

        return (
            movimientos,
            lotes,
            consumos,
            stock,
        )

    finally:
        if libro is not None:
            libro.Close(
                SaveChanges=False
            )

        if excel is not None:
            excel.Quit()


# =========================================================
# VALIDAR QUE EL DESTINO ESTE VACIO
# =========================================================

def comprobar_destino_vacio(session):
    tablas = [
        ("movimientos", Movimiento),
        (
            "movimiento_detalles",
            MovimientoDetalle,
        ),
        ("lotes", Lote),
        ("consumos_fifo", ConsumoFIFO),
        ("stock_almacen", StockAlmacen),
    ]

    ocupadas = []

    for nombre, modelo in tablas:
        cantidad = session.scalar(
            select(func.count())
            .select_from(modelo)
        )

        if cantidad:
            ocupadas.append(
                (nombre, cantidad)
            )

    if ocupadas:
        print()
        print("=" * 70)
        print(
            "MIGRACION CANCELADA: "
            "EL DESTINO NO ESTA VACIO"
        )
        print("=" * 70)

        for nombre, cantidad in ocupadas:
            print(
                f"{nombre:<25}: {cantidad}"
            )

        raise RuntimeError(
            "Existen datos transaccionales "
            "en PostgreSQL."
        )


# =========================================================
# MIGRACION
# =========================================================

def migrar(commit=False):
    (
        filas_mov,
        filas_lotes,
        filas_fifo,
        filas_stock,
    ) = leer_excel()

    session = SessionLocal()

    try:
        comprobar_destino_vacio(session)

        # =================================================
        # MAESTROS EXISTENTES EN POSTGRESQL
        # =================================================

        almacen = session.scalar(
            select(Almacen).where(
                Almacen.codigo == "ALM-001"
            )
        )

        if almacen is None:
            raise RuntimeError(
                "No existe ALM-001."
            )

        productos = {
            p.codigo: p
            for p in session.scalars(
                select(Producto)
            ).all()
        }

        proyectos = {
            p.nombre.strip().upper(): p
            for p in session.scalars(
                select(Proyecto)
            ).all()
        }

        proveedores = {
            p.razon_social.strip().upper(): p
            for p in session.scalars(
                select(Proveedor)
            ).all()
        }

        errores = []

        # =================================================
        # VALIDAR IDs LEGACY
        # =================================================

        ids_mov_legacy = [
            texto(fila[0])
            for fila in filas_mov
        ]

        if (
            len(ids_mov_legacy)
            != len(set(ids_mov_legacy))
        ):
            errores.append(
                "Hay IDs duplicados en MOVIMIENTOS."
            )

        ids_lote_legacy = [
            texto(fila[0])
            for fila in filas_lotes
        ]

        if (
            len(ids_lote_legacy)
            != len(set(ids_lote_legacy))
        ):
            errores.append(
                "Hay IDs duplicados en LOTES."
            )

        ids_fifo_legacy = [
            texto(fila[0])
            for fila in filas_fifo
        ]

        if (
            len(ids_fifo_legacy)
            != len(set(ids_fifo_legacy))
        ):
            errores.append(
                "Hay IDs duplicados en CONSUMO_FIFO."
            )

        # =================================================
        # AGRUPAR MOVIMIENTOS
        # =================================================

        grupos = {}

        for fila in filas_mov:
            tipo = texto(
                fila[2]
            ).upper()

            fecha = a_fecha(
                fila[1]
            )

            nombre_proyecto = texto(
                fila[3]
            )

            nombre_proveedor = texto(
                fila[4]
            )

            tipo_documento = texto(
                fila[5]
            )

            numero_documento = texto(
                fila[6]
            )

            clave = (
                tipo,
                fecha,
                nombre_proyecto.upper(),
                nombre_proveedor.upper(),
                tipo_documento.upper(),
                numero_documento.upper(),
            )

            if clave not in grupos:
                grupos[clave] = []

            grupos[clave].append(
                fila
            )

        # =================================================
        # CREAR CABECERAS Y DETALLES
        # =================================================

        detalle_por_legacy = {}

        movimientos_creados = []

        for clave, filas in grupos.items():
            (
                tipo,
                fecha,
                proyecto_key,
                proveedor_key,
                tipo_documento_key,
                numero_documento_key,
            ) = clave

            proyecto = None
            proveedor = None

            if proyecto_key:
                proyecto = proyectos.get(
                    proyecto_key
                )

                if proyecto is None:
                    errores.append(
                        f"Proyecto inexistente: "
                        f"{proyecto_key}"
                    )

            if proveedor_key:
                proveedor = proveedores.get(
                    proveedor_key
                )

                if proveedor is None:
                    errores.append(
                        f"Proveedor inexistente: "
                        f"{proveedor_key}"
                    )

            usuarios = [
                texto(f[14])
                for f in filas
                if texto(f[14])
            ]

            fechas_registro = [
                a_datetime_nullable(f[15])
                for f in filas
                if a_datetime_nullable(f[15])
                is not None
            ]

            usuario_cabecera = (
                valor_uniforme(
                    usuarios
                )
            )

            fecha_registro_cabecera = (
                valor_uniforme(
                    fechas_registro
                )
            )

            observacion = combinar_textos(
                [
                    f[16]
                    for f in filas
                ]
            )

            movimiento = Movimiento(
                tipo=tipo,
                fecha=fecha,
                almacen_id=almacen.id,
                proyecto_id=(
                    proyecto.id
                    if proyecto
                    else None
                ),
                proveedor_id=(
                    proveedor.id
                    if proveedor
                    else None
                ),
                tipo_documento=(
                    texto(filas[0][5])
                    or None
                ),
                numero_documento=(
                    texto(filas[0][6])
                    or None
                ),
                observacion=observacion,
                estado="CONFIRMADO",
                origen="LEGACY_EXCEL",
                usuario_legacy=(
                    usuario_cabecera
                ),
                fecha_registro_legacy=(
                    fecha_registro_cabecera
                ),
            )

            session.add(movimiento)
            session.flush()

            movimientos_creados.append(
                movimiento
            )

            for fila in filas:
                legacy_id = texto(
                    fila[0]
                )

                cod = codigo(
                    fila[7]
                )

                producto = productos.get(
                    cod
                )

                if producto is None:
                    errores.append(
                        f"Producto inexistente "
                        f"en movimiento "
                        f"{legacy_id}: {cod}"
                    )

                    continue

                detalle = MovimientoDetalle(
                    movimiento_id=movimiento.id,
                    legacy_id=legacy_id,
                    producto_id=producto.id,
                    cantidad=decimal(
                        fila[12]
                    ),
                    descripcion_snapshot=(
                        texto(fila[8])
                    ),
                    marca_snapshot=(
                        texto(fila[9])
                        or None
                    ),
                    unidad_snapshot=(
                        texto(fila[10])
                    ),
                    costo_unitario=(
                        decimal_nullable(
                            fila[17]
                        )
                    ),
                    costo_total=(
                        decimal_nullable(
                            fila[18]
                        )
                    ),
                    metodo_valorizacion=(
                        texto(fila[19])
                        or None
                    ),
                    id_lote_legacy=(
                        texto(fila[11])
                        or None
                    ),
                    cantidad_neta_legacy=(
                        decimal_nullable(
                            fila[13]
                        )
                    ),
                    usuario_legacy=(
                        texto(fila[14])
                        or None
                    ),
                    fecha_registro_legacy=(
                        a_datetime_nullable(
                            fila[15]
                        )
                    ),
                    observacion_legacy=(
                        texto(fila[16])
                        or None
                    ),
                )

                session.add(detalle)
                session.flush()

                detalle_por_legacy[
                    legacy_id
                ] = detalle

        # =================================================
        # CREAR LOTES
        # =================================================

        lote_por_legacy = {}

        for fila in filas_lotes:
            legacy_id = texto(
                fila[0]
            )

            cod = codigo(
                fila[3]
            )

            producto = productos.get(
                cod
            )

            if producto is None:
                errores.append(
                    f"Producto inexistente "
                    f"en lote {legacy_id}: "
                    f"{cod}"
                )
                continue

            origen_legacy = texto(
                fila[13]
            )

            detalle_origen = None

            if origen_legacy:
                detalle_origen = (
                    detalle_por_legacy.get(
                        origen_legacy
                    )
                )

                if detalle_origen is None:
                    errores.append(
                        f"Movimiento origen "
                        f"inexistente para lote "
                        f"{legacy_id}: "
                        f"{origen_legacy}"
                    )

            lote = Lote(
                legacy_id=legacy_id,
                almacen_id=almacen.id,
                producto_id=producto.id,
                movimiento_detalle_origen_id=(
                    detalle_origen.id
                    if detalle_origen
                    else None
                ),
                fecha_entrada=a_fecha(
                    fila[1]
                ),
                tipo_entrada=texto(
                    fila[2]
                ).upper(),
                documento_legacy=(
                    texto(fila[7])
                    or None
                ),
                referencia_legacy=(
                    texto(fila[8])
                    or None
                ),
                cantidad_inicial=decimal(
                    fila[9]
                ),
                cantidad_disponible=decimal(
                    fila[10]
                ),
                costo_unitario=decimal(
                    fila[11]
                ),
            )

            session.add(lote)
            session.flush()

            lote_por_legacy[
                legacy_id
            ] = lote

        # =================================================
        # CREAR CONSUMOS FIFO
        # =================================================

        for fila in filas_fifo:
            legacy_id = texto(
                fila[0]
            )

            movimiento_legacy = texto(
                fila[1]
            )

            lote_legacy = texto(
                fila[9]
            )

            detalle = (
                detalle_por_legacy.get(
                    movimiento_legacy
                )
            )

            lote = (
                lote_por_legacy.get(
                    lote_legacy
                )
            )

            if detalle is None:
                errores.append(
                    f"FIFO {legacy_id}: "
                    f"movimiento inexistente "
                    f"{movimiento_legacy}"
                )
                continue

            if lote is None:
                errores.append(
                    f"FIFO {legacy_id}: "
                    f"lote inexistente "
                    f"{lote_legacy}"
                )
                continue

            consumo = ConsumoFIFO(
                legacy_id=legacy_id,
                movimiento_detalle_id=(
                    detalle.id
                ),
                lote_id=lote.id,
                cantidad_consumida=decimal(
                    fila[10]
                ),
                costo_unitario_real=decimal(
                    fila[11]
                ),
                costo_total_real=decimal(
                    fila[12]
                ),
                metodo=(
                    texto(fila[13])
                    or "FIFO"
                ),
            )

            session.add(consumo)

        session.flush()

        # =================================================
        # CREAR STOCK ACTUAL
        # =================================================

        for fila in filas_stock:
            cod = codigo(
                fila[0]
            )

            producto = productos.get(
                cod
            )

            if producto is None:
                errores.append(
                    f"Producto inexistente "
                    f"en STOCK: {cod}"
                )
                continue

            stock = StockAlmacen(
                almacen_id=almacen.id,
                producto_id=producto.id,
                cantidad=decimal(
                    fila[9]
                ),
                reservado=Decimal("0"),
            )

            session.add(stock)

        session.flush()

        # =================================================
        # SI HAY ERRORES, ABORTAR
        # =================================================

        if errores:
            session.rollback()

            print()
            print("=" * 70)
            print(
                "MIGRACION CANCELADA "
                "POR ERRORES"
            )
            print("=" * 70)

            for error in errores:
                print("-", error)

            print("=" * 70)

            return

        # =================================================
        # VALIDAR CANTIDADES EN TRANSACCION
        # =================================================

        conteo_movimientos = session.scalar(
            select(func.count())
            .select_from(Movimiento)
        )

        conteo_detalles = session.scalar(
            select(func.count())
            .select_from(
                MovimientoDetalle
            )
        )

        conteo_lotes = session.scalar(
            select(func.count())
            .select_from(Lote)
        )

        conteo_fifo = session.scalar(
            select(func.count())
            .select_from(ConsumoFIFO)
        )

        conteo_stock = session.scalar(
            select(func.count())
            .select_from(StockAlmacen)
        )

        # =================================================
        # VALIDAR STOCK vs LOTES EN POSTGRESQL
        # =================================================

        saldos_lote = {
            producto_id: (
                total
                or Decimal("0")
            )
            for producto_id, total
            in session.execute(
                select(
                    Lote.producto_id,
                    func.sum(
                        Lote.cantidad_disponible
                    ),
                )
                .group_by(
                    Lote.producto_id
                )
            ).all()
        }

        diferencias = []

        stocks = session.scalars(
            select(StockAlmacen)
        ).all()

        for stock in stocks:
            saldo_lote = (
                saldos_lote.get(
                    stock.producto_id,
                    Decimal("0"),
                )
            )

            if (
                abs(
                    stock.cantidad
                    - saldo_lote
                )
                > Decimal("0.0001")
            ):
                producto = session.get(
                    Producto,
                    stock.producto_id,
                )

                diferencias.append(
                    (
                        producto.codigo,
                        stock.cantidad,
                        saldo_lote,
                    )
                )

        # =================================================
        # INFORME
        # =================================================

        print()
        print("=" * 70)

        if commit:
            print(
                "MIGRACION HISTORICA "
                "RHIDROPERU"
            )
        else:
            print(
                "SIMULACION DE MIGRACION "
                "HISTORICA"
            )

        print("=" * 70)

        print(
            f"Movimientos/cabeceras : "
            f"{conteo_movimientos}"
        )

        print(
            f"Detalles              : "
            f"{conteo_detalles}"
        )

        print(
            f"Lotes                 : "
            f"{conteo_lotes}"
        )

        print(
            f"Consumos FIFO         : "
            f"{conteo_fifo}"
        )

        print(
            f"Registros de stock    : "
            f"{conteo_stock}"
        )

        print()
        print(
            f"Diferencias "
            f"stock vs lotes        : "
            f"{len(diferencias)}"
        )

        if diferencias:
            print()
            print(
                "DIFERENCIAS:"
            )

            for (
                cod,
                cantidad_stock,
                cantidad_lotes,
            ) in diferencias:
                print(
                    f"{cod}: "
                    f"stock={cantidad_stock} "
                    f"| lotes={cantidad_lotes}"
                )

        # =================================================
        # DECIDIR COMMIT / ROLLBACK
        # =================================================

        if diferencias:
            session.rollback()

            print()
            print(
                "RESULTADO: ROLLBACK "
                "POR DIFERENCIAS."
            )

            return

        if commit:
            session.commit()

            print()
            print(
                "RESULTADO: DATOS GUARDADOS "
                "EN POSTGRESQL."
            )

        else:
            session.rollback()

            print()
            print(
                "RESULTADO: SIMULACION "
                "CORRECTA."
            )

            print(
                "No se guardo ningun "
                "registro transaccional."
            )

        print("=" * 70)

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()


# =========================================================
# MAIN
# =========================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--commit",
        action="store_true",
        help=(
            "Guarda la migracion. "
            "Sin este parametro "
            "siempre se hace rollback."
        ),
    )

    args = parser.parse_args()

    migrar(
        commit=args.commit
    )