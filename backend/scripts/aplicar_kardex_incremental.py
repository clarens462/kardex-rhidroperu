from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.connection import engine

from app.models.almacen import Almacen
from app.models.consumo_fifo import ConsumoFIFO
from app.models.importacion import (
    ImportacionArchivo,
    ImportacionReferencia,
)
from app.models.lote import Lote
from app.models.movimiento import (
    Movimiento,
    MovimientoDetalle,
)
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.proyecto import Proyecto
from app.models.stock import StockAlmacen

from app.services.integridad import (
    validar_integridad_kardex,
)

from importar_kardex import (
    cargar_excel,
    clave_cabecera,
    codigo,
    hash_archivo,
    legacy_cabecera,
    normalizar,
)


TOL = Decimal("0.0001")
TOL_VALOR = Decimal("0.02")


# =========================================================
# HASH DE REGISTRO NORMALIZADO
# =========================================================


def hash_datos(data) -> str:

    contenido = json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True,
        default=str,
        separators=(
            ",",
            ":",
        ),
    )

    return hashlib.sha256(
        contenido.encode("utf-8")
    ).hexdigest()


# =========================================================
# REFERENCIAS DE IMPORTACION
# =========================================================


def registrar_referencia(
    db: Session,
    *,
    importacion_id: int,
    entidad: str,
    legacy_id: str,
    tabla_destino: str,
    destino_id: int,
    datos,
):

    referencia = db.scalar(
        select(
            ImportacionReferencia
        )
        .where(
            ImportacionReferencia.fuente
            == "KARDEX"
        )
        .where(
            ImportacionReferencia.entidad
            == entidad
        )
        .where(
            ImportacionReferencia.legacy_id
            == legacy_id
        )
    )

    nuevo_hash = hash_datos(
        datos
    )

    if referencia is None:

        referencia = ImportacionReferencia(
            fuente="KARDEX",
            entidad=entidad,
            legacy_id=legacy_id,
            tabla_destino=tabla_destino,
            destino_id=destino_id,
            hash_datos=nuevo_hash,
            importacion_origen_id=(
                importacion_id
            ),
            ultima_importacion_id=(
                importacion_id
            ),
        )

        db.add(
            referencia
        )

        return

    if (
        referencia.tabla_destino
        != tabla_destino
        or referencia.destino_id
        != destino_id
    ):

        raise RuntimeError(
            "Referencia historica "
            "apunta a otro destino: "
            f"{entidad} / {legacy_id}"
        )

    referencia.ultima_importacion_id = (
        importacion_id
    )

    referencia.hash_datos = (
        nuevo_hash
    )


# =========================================================
# MAIN
# =========================================================


def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "Importacion incremental "
            "del Kardex RHIDROPERU."
        )
    )

    parser.add_argument(
        "--file",
        required=True,
    )

    parser.add_argument(
        "--expected-sha256",
        required=True,
        help=(
            "SHA256 obtenido en el "
            "dry-run aprobado."
        ),
    )

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    # =====================================================
    # PROTECCION
    # =====================================================

    if not args.apply:

        print(
            "ABORTADO: falta --apply."
        )
        return 2

    if (
        engine.url.database
        != "kardex_rhidroperu_test"
    ):

        print(
            "ABORTADO: este script "
            "solo puede ejecutarse "
            "contra kardex_rhidroperu_test."
        )
        return 2

    ruta = (
        Path(args.file)
        .expanduser()
        .resolve()
    )

    if not ruta.is_file():

        print(
            "ABORTADO: archivo "
            "no encontrado:",
            ruta,
        )
        return 2

    sha = hash_archivo(
        ruta
    )

    if (
        sha.lower()
        != args.expected_sha256.lower()
    ):

        print(
            "ABORTADO: el archivo "
            "cambio despues del dry-run."
        )

        print(
            "Esperado:",
            args.expected_sha256,
        )

        print(
            "Actual:",
            sha,
        )

        return 2

    print()
    print("=" * 78)
    print(
        "15.8.5.4C - "
        "IMPORTACION INCREMENTAL KARDEX"
    )
    print("=" * 78)

    print(
        "BASE:",
        engine.url.database,
    )

    print(
        "ARCHIVO:",
        ruta.name,
    )

    print(
        "SHA256:",
        sha,
    )

    # =====================================================
    # CARGAR EXCEL
    # =====================================================

    data = cargar_excel(
        ruta
    )

    grupos_excel = defaultdict(
        list
    )

    for fila in data[
        "movimientos"
    ]:

        grupos_excel[
            clave_cabecera(
                fila
            )
        ].append(
            fila
        )

    # =====================================================
    # TRANSACCION
    # =====================================================

    with Session(engine) as db:

        try:

            # =================================================
            # INTEGRIDAD ANTES
            # =================================================

            integridad_antes = (
                validar_integridad_kardex(
                    db
                )
            )

            assert (
                integridad_antes.total_problemas
                == 0
            ), (
                "TEST ya tenia problemas "
                "de integridad."
            )

            almacen = db.scalar(
                select(Almacen)
                .where(
                    Almacen.codigo
                    == "ALM-001"
                )
            )

            assert almacen is not None

            # =================================================
            # DETERMINAR MODO
            # =================================================

            legacy_existentes = (
                db.scalar(
                    select(
                        func.count()
                    )
                    .select_from(
                        MovimientoDetalle
                    )
                    .where(
                        MovimientoDetalle.legacy_id
                        .is_not(None)
                    )
                )
                or 0
            )

            modo = (
                "INCREMENTAL"
                if legacy_existentes
                else "INICIAL"
            )

            # =================================================
            # REGISTRO DE IMPORTACION
            # =================================================

            importacion = (
                ImportacionArchivo(
                    fuente="KARDEX",
                    nombre_archivo=(
                        ruta.name
                    ),
                    sha256=sha,
                    tamano_bytes=(
                        ruta.stat().st_size
                    ),
                    modo=modo,
                    estado="INICIADA",
                    registros_leidos=0,
                    registros_nuevos=0,
                    registros_existentes=0,
                    registros_actualizados=0,
                    total_incidencias=0,
                    usuario_id=None,
                )
            )

            db.add(
                importacion
            )

            db.flush()

            # =================================================
            # PROYECTOS
            # =================================================

            proyectos_db = {
                normalizar(
                    p.nombre
                ):
                p
                for p
                in db.scalars(
                    select(Proyecto)
                ).all()
            }

            proyectos_nuevos = 0

            for p in data[
                "proyectos"
            ]:

                key = normalizar(
                    p["nombre"]
                )

                if key in proyectos_db:
                    continue

                obj = Proyecto(
                    nombre=p[
                        "nombre"
                    ],
                    estado=(
                        p["estado"]
                        or "ACTIVO"
                    ),
                )

                db.add(
                    obj
                )

                db.flush()

                proyectos_db[
                    key
                ] = obj

                proyectos_nuevos += 1

            # =================================================
            # PROVEEDORES
            # =================================================

            proveedores = db.scalars(
                select(Proveedor)
            ).all()

            prov_ruc = {
                codigo(
                    p.ruc
                ):
                p
                for p
                in proveedores
                if p.ruc
            }

            prov_nombre = {
                normalizar(
                    p.razon_social
                ):
                p
                for p
                in proveedores
            }

            proveedores_nuevos = 0

            for p in data[
                "proveedores"
            ]:

                obj = None

                if p["ruc"]:

                    obj = prov_ruc.get(
                        codigo(
                            p["ruc"]
                        )
                    )

                if obj is None:

                    obj = prov_nombre.get(
                        normalizar(
                            p[
                                "razon_social"
                            ]
                        )
                    )

                if obj is not None:
                    continue

                obj = Proveedor(
                    razon_social=p[
                        "razon_social"
                    ],
                    ruc=p[
                        "ruc"
                    ],
                    estado=(
                        p["estado"]
                        or "ACTIVO"
                    ),
                )

                db.add(
                    obj
                )

                db.flush()

                if obj.ruc:
                    prov_ruc[
                        codigo(
                            obj.ruc
                        )
                    ] = obj

                prov_nombre[
                    normalizar(
                        obj.razon_social
                    )
                ] = obj

                proveedores_nuevos += 1

            # =================================================
            # PRODUCTOS
            # =================================================

            productos_db = {
                codigo(
                    p.codigo
                ):
                p
                for p
                in db.scalars(
                    select(Producto)
                ).all()
            }

            productos_nuevos = 0

            for p in data[
                "productos"
            ]:

                cod = p[
                    "codigo"
                ]

                if cod in productos_db:
                    continue

                obj = Producto(
                    codigo=cod,
                    descripcion=p[
                        "descripcion"
                    ],
                    marca=p[
                        "marca"
                    ],
                    unidad=p[
                        "unidad"
                    ],
                    activo=True,
                )

                db.add(
                    obj
                )

                db.flush()

                productos_db[
                    cod
                ] = obj

                productos_nuevos += 1

            # =================================================
            # DETALLES EXISTENTES
            # =================================================

            detalles_db = {
                d.legacy_id:
                d
                for d
                in db.scalars(
                    select(
                        MovimientoDetalle
                    )
                    .where(
                        MovimientoDetalle
                        .legacy_id
                        .is_not(None)
                    )
                ).all()
            }

            # =================================================
            # CABECERAS EXISTENTES
            # =================================================

            movimientos_db = (
                db.scalars(
                    select(Movimiento)
                    .where(
                        Movimiento.almacen_id
                        == almacen.id
                    )
                ).all()
            )

            movimientos_por_clave = (
                defaultdict(
                    list
                )
            )

            for m in movimientos_db:

                proyecto = (
                    db.get(
                        Proyecto,
                        m.proyecto_id,
                    )
                    if m.proyecto_id
                    else None
                )

                proveedor = (
                    db.get(
                        Proveedor,
                        m.proveedor_id,
                    )
                    if m.proveedor_id
                    else None
                )

                key = (
                    normalizar(
                        m.tipo
                    ),
                    m.fecha.isoformat(),
                    normalizar(
                        proyecto.nombre
                        if proyecto
                        else None
                    ),
                    normalizar(
                        proveedor.razon_social
                        if proveedor
                        else None
                    ),
                    normalizar(
                        m.tipo_documento
                    ),
                    normalizar(
                        m.numero_documento
                    ),
                )

                movimientos_por_clave[
                    key
                ].append(
                    m
                )

            cabeceras_nuevas = 0

            cabecera_por_key = {}

            # =================================================
            # RESOLVER / CREAR CABECERAS
            # =================================================

            for key, filas in (
                grupos_excel.items()
            ):

                mids = {
                    detalles_db[
                        fila[
                            "legacy_id"
                        ]
                    ].movimiento_id

                    for fila
                    in filas

                    if (
                        fila[
                            "legacy_id"
                        ]
                        in detalles_db
                    )
                }

                if len(mids) > 1:

                    raise RuntimeError(
                        "Cabecera ambigua "
                        f"{legacy_cabecera(key)}"
                    )

                if mids:

                    movimiento = db.get(
                        Movimiento,
                        next(iter(mids)),
                    )

                    if movimiento is None:
                        raise RuntimeError(
                            "Movimiento "
                            "existente no encontrado."
                        )

                    cabecera_por_key[
                        key
                    ] = movimiento

                    continue

                candidatos = (
                    movimientos_por_clave.get(
                        key,
                        [],
                    )
                )

                if len(candidatos) > 1:

                    raise RuntimeError(
                        "Existen varias "
                        "cabeceras iguales: "
                        f"{legacy_cabecera(key)}"
                    )

                if len(candidatos) == 1:

                    cabecera_por_key[
                        key
                    ] = candidatos[0]

                    continue

                primera = filas[
                    0
                ]

                proyecto_id = None

                if primera[
                    "proyecto"
                ]:

                    proyecto = (
                        proyectos_db.get(
                            normalizar(
                                primera[
                                    "proyecto"
                                ]
                            )
                        )
                    )

                    if proyecto is None:

                        raise RuntimeError(
                            "Proyecto no "
                            "encontrado: "
                            f"{primera['proyecto']}"
                        )

                    proyecto_id = (
                        proyecto.id
                    )

                proveedor_id = None

                if primera[
                    "proveedor"
                ]:

                    proveedor = (
                        prov_nombre.get(
                            normalizar(
                                primera[
                                    "proveedor"
                                ]
                            )
                        )
                    )

                    if proveedor is None:

                        raise RuntimeError(
                            "Proveedor no "
                            "encontrado: "
                            f"{primera['proveedor']}"
                        )

                    proveedor_id = (
                        proveedor.id
                    )

                fechas_registro = [
                    f[
                        "fecha_registro"
                    ]
                    for f
                    in filas
                    if f[
                        "fecha_registro"
                    ]
                    is not None
                ]

                usuarios = [
                    f[
                        "usuario"
                    ]
                    for f
                    in filas
                    if f[
                        "usuario"
                    ]
                ]

                movimiento = Movimiento(
                    tipo=primera[
                        "tipo"
                    ],
                    fecha=primera[
                        "fecha"
                    ],
                    almacen_id=(
                        almacen.id
                    ),
                    proyecto_id=(
                        proyecto_id
                    ),
                    proveedor_id=(
                        proveedor_id
                    ),
                    tipo_documento=primera[
                        "tipo_documento"
                    ],
                    numero_documento=primera[
                        "numero_documento"
                    ],
                    observacion=None,
                    estado="CONFIRMADO",
                    origen="LEGACY",
                    usuario_legacy=(
                        usuarios[0]
                        if usuarios
                        else None
                    ),
                    fecha_registro_legacy=(
                        min(
                            fechas_registro
                        )
                        if fechas_registro
                        else None
                    ),
                    motivo=None,
                    usuario_id=None,
                )

                db.add(
                    movimiento
                )

                db.flush()

                cabecera_por_key[
                    key
                ] = movimiento

                movimientos_por_clave[
                    key
                ].append(
                    movimiento
                )

                cabeceras_nuevas += 1

            # =================================================
            # CREAR DETALLES NUEVOS
            # =================================================

            detalles_nuevos = 0

            for fila in data[
                "movimientos"
            ]:

                legacy_id = fila[
                    "legacy_id"
                ]

                if legacy_id in detalles_db:
                    continue

                producto = (
                    productos_db.get(
                        fila[
                            "codigo"
                        ]
                    )
                )

                if producto is None:

                    raise RuntimeError(
                        "Producto no "
                        "encontrado: "
                        f"{fila['codigo']}"
                    )

                movimiento = (
                    cabecera_por_key[
                        clave_cabecera(
                            fila
                        )
                    ]
                )

                detalle = (
                    MovimientoDetalle(
                        movimiento_id=(
                            movimiento.id
                        ),
                        legacy_id=(
                            legacy_id
                        ),
                        producto_id=(
                            producto.id
                        ),
                        cantidad=(
                            fila[
                                "cantidad"
                            ]
                        ),
                        descripcion_snapshot=(
                            fila[
                                "descripcion"
                            ]
                        ),
                        marca_snapshot=(
                            fila[
                                "marca"
                            ]
                        ),
                        unidad_snapshot=(
                            fila[
                                "unidad"
                            ]
                        ),
                        costo_unitario=(
                            fila[
                                "costo_unitario"
                            ]
                        ),
                        costo_total=(
                            fila[
                                "costo_total"
                            ]
                        ),
                        metodo_valorizacion=(
                            fila[
                                "metodo"
                            ]
                        ),
                        id_lote_legacy=(
                            fila[
                                "id_lote"
                            ]
                        ),
                        cantidad_neta_legacy=(
                            fila[
                                "cantidad_neta"
                            ]
                        ),
                        usuario_legacy=(
                            fila[
                                "usuario"
                            ]
                        ),
                        fecha_registro_legacy=(
                            fila[
                                "fecha_registro"
                            ]
                        ),
                        observacion_legacy=(
                            fila[
                                "observacion"
                            ]
                        ),
                    )
                )

                db.add(
                    detalle
                )

                db.flush()

                detalles_db[
                    legacy_id
                ] = detalle

                detalles_nuevos += 1

            # =================================================
            # LOTES
            # =================================================

            lotes_db = {
                l.legacy_id:
                l
                for l
                in db.scalars(
                    select(Lote)
                    .where(
                        Lote.legacy_id
                        .is_not(None)
                    )
                ).all()
            }

            lotes_nuevos = 0

            for fila in data[
                "lotes"
            ]:

                legacy_id = fila[
                    "legacy_id"
                ]

                if legacy_id in lotes_db:
                    continue

                producto = (
                    productos_db.get(
                        fila[
                            "codigo"
                        ]
                    )
                )

                if producto is None:

                    raise RuntimeError(
                        "Producto de lote "
                        "no encontrado: "
                        f"{fila['codigo']}"
                    )

                origen_id = None

                if fila[
                    "id_movimiento_origen"
                ]:

                    detalle_origen = (
                        detalles_db.get(
                            fila[
                                "id_movimiento_origen"
                            ]
                        )
                    )

                    if detalle_origen is None:

                        raise RuntimeError(
                            "Detalle origen "
                            "de lote no "
                            "encontrado: "
                            f"{fila['id_movimiento_origen']}"
                        )

                    origen_id = (
                        detalle_origen.id
                    )

                lote = Lote(
                    legacy_id=(
                        legacy_id
                    ),
                    almacen_id=(
                        almacen.id
                    ),
                    producto_id=(
                        producto.id
                    ),
                    movimiento_detalle_origen_id=(
                        origen_id
                    ),
                    fecha_entrada=(
                        fila[
                            "fecha_entrada"
                        ]
                    ),
                    tipo_entrada=(
                        fila[
                            "tipo_entrada"
                        ]
                    ),
                    documento_legacy=(
                        fila[
                            "documento"
                        ]
                    ),
                    referencia_legacy=(
                        fila[
                            "referencia"
                        ]
                    ),
                    cantidad_inicial=(
                        fila[
                            "cantidad_inicial"
                        ]
                    ),
                    cantidad_disponible=(
                        fila[
                            "cantidad_inicial"
                        ]
                    ),
                    costo_unitario=(
                        fila[
                            "costo_unitario"
                        ]
                    ),
                )

                db.add(
                    lote
                )

                db.flush()

                lotes_db[
                    legacy_id
                ] = lote

                lotes_nuevos += 1

            # =================================================
            # FIFO
            # =================================================

            fifo_db = {
                f.legacy_id:
                f
                for f
                in db.scalars(
                    select(
                        ConsumoFIFO
                    )
                    .where(
                        ConsumoFIFO.legacy_id
                        .is_not(None)
                    )
                ).all()
            }

            fifo_nuevos = 0

            for fila in data[
                "fifo"
            ]:

                legacy_id = fila[
                    "legacy_id"
                ]

                if legacy_id in fifo_db:
                    continue

                detalle = (
                    detalles_db.get(
                        fila[
                            "movimiento_legacy_id"
                        ]
                    )
                )

                if detalle is None:

                    raise RuntimeError(
                        "Detalle FIFO "
                        "no encontrado: "
                        f"{fila['movimiento_legacy_id']}"
                    )

                lote = lotes_db.get(
                    fila[
                        "lote_legacy_id"
                    ]
                )

                if lote is None:

                    raise RuntimeError(
                        "Lote FIFO "
                        "no encontrado: "
                        f"{fila['lote_legacy_id']}"
                    )

                consumo = (
                    ConsumoFIFO(
                        legacy_id=(
                            legacy_id
                        ),
                        movimiento_detalle_id=(
                            detalle.id
                        ),
                        lote_id=(
                            lote.id
                        ),
                        cantidad_consumida=(
                            fila[
                                "cantidad"
                            ]
                        ),
                        costo_unitario_real=(
                            fila[
                                "costo_unitario"
                            ]
                        ),
                        costo_total_real=(
                            fila[
                                "costo_total"
                            ]
                        ),
                        metodo=(
                            fila[
                                "metodo"
                            ]
                            or "FIFO"
                        ),
                    )
                )

                db.add(
                    consumo
                )

                db.flush()

                fifo_db[
                    legacy_id
                ] = consumo

                fifo_nuevos += 1

            # =================================================
            # RECALCULAR SALDOS DE LOTES DEL EXCEL
            # =================================================

            for fila in data[
                "lotes"
            ]:

                lote = lotes_db[
                    fila[
                        "legacy_id"
                    ]
                ]

                consumido = (
                    db.scalar(
                        select(
                            func.coalesce(
                                func.sum(
                                    ConsumoFIFO
                                    .cantidad_consumida
                                ),
                                0,
                            )
                        )
                        .where(
                            ConsumoFIFO.lote_id
                            == lote.id
                        )
                    )
                    or Decimal("0")
                )

                saldo = (
                    lote.cantidad_inicial
                    - consumido
                )

                if (
                    abs(
                        saldo
                        - fila[
                            "cantidad_disponible"
                        ]
                    )
                    > TOL
                ):

                    raise RuntimeError(
                        "Saldo de lote "
                        "no coincide: "
                        f"{fila['legacy_id']} "
                        f"BD={saldo} "
                        "Excel="
                        f"{fila['cantidad_disponible']}"
                    )

                lote.cantidad_disponible = (
                    saldo
                )

            db.flush()

            # =================================================
            # RECALCULAR STOCK ALM-001
            # =================================================

            stocks = {
                s.producto_id:
                s
                for s
                in db.scalars(
                    select(
                        StockAlmacen
                    )
                    .where(
                        StockAlmacen.almacen_id
                        == almacen.id
                    )
                ).all()
            }

            for producto in (
                productos_db.values()
            ):

                cantidad = (
                    db.scalar(
                        select(
                            func.coalesce(
                                func.sum(
                                    Lote
                                    .cantidad_disponible
                                ),
                                0,
                            )
                        )
                        .where(
                            Lote.almacen_id
                            == almacen.id
                        )
                        .where(
                            Lote.producto_id
                            == producto.id
                        )
                    )
                    or Decimal("0")
                )

                stock = stocks.get(
                    producto.id
                )

                if stock is None:

                    stock = StockAlmacen(
                        almacen_id=(
                            almacen.id
                        ),
                        producto_id=(
                            producto.id
                        ),
                        cantidad=(
                            cantidad
                        ),
                        reservado=(
                            Decimal("0")
                        ),
                    )

                    db.add(
                        stock
                    )

                    stocks[
                        producto.id
                    ] = stock

                else:

                    if (
                        stock.reservado
                        > cantidad
                    ):

                        raise RuntimeError(
                            "Stock reservado "
                            "supera el nuevo "
                            "saldo para producto "
                            f"{producto.codigo}"
                        )

                    stock.cantidad = (
                        cantidad
                    )

            db.flush()

            # =================================================
            # RECONCILIAR STOCK CON EXCEL
            # =================================================

            total_stock_excel = (
                Decimal("0")
            )

            total_stock_bd = (
                Decimal("0")
            )

            total_valor_excel = (
                Decimal("0")
            )

            total_valor_bd = (
                Decimal("0")
            )

            for (
                cod,
                stock_excel,
            ) in data[
                "stock"
            ].items():

                producto = (
                    productos_db.get(
                        cod
                    )
                )

                if producto is None:

                    raise RuntimeError(
                        "Producto de stock "
                        "no encontrado: "
                        f"{cod}"
                    )

                stock = stocks.get(
                    producto.id
                )

                cantidad_bd = (
                    stock.cantidad
                    if stock
                    else Decimal("0")
                )

                if (
                    abs(
                        cantidad_bd
                        - stock_excel[
                            "cantidad"
                        ]
                    )
                    > TOL
                ):

                    raise RuntimeError(
                        "Stock no coincide "
                        f"para {cod}: "
                        f"BD={cantidad_bd}; "
                        "Excel="
                        f"{stock_excel['cantidad']}"
                    )

                valor_bd = (
                    db.scalar(
                        select(
                            func.coalesce(
                                func.sum(
                                    Lote
                                    .cantidad_disponible
                                    *
                                    Lote
                                    .costo_unitario
                                ),
                                0,
                            )
                        )
                        .where(
                            Lote.almacen_id
                            == almacen.id
                        )
                        .where(
                            Lote.producto_id
                            == producto.id
                        )
                    )
                    or Decimal("0")
                )

                if (
                    abs(
                        valor_bd
                        - stock_excel[
                            "valor"
                        ]
                    )
                    > TOL_VALOR
                ):

                    raise RuntimeError(
                        "Valor stock no "
                        "coincide para "
                        f"{cod}: "
                        f"BD={valor_bd}; "
                        "Excel="
                        f"{stock_excel['valor']}"
                    )

                total_stock_excel += (
                    stock_excel[
                        "cantidad"
                    ]
                )

                total_stock_bd += (
                    cantidad_bd
                )

                total_valor_excel += (
                    stock_excel[
                        "valor"
                    ]
                )

                total_valor_bd += (
                    valor_bd
                )

            # =================================================
            # REFERENCIAS - CABECERAS
            # =================================================

            for (
                key,
                filas,
            ) in grupos_excel.items():

                movimiento = (
                    cabecera_por_key[
                        key
                    ]
                )

                registrar_referencia(
                    db,
                    importacion_id=(
                        importacion.id
                    ),
                    entidad="MOVIMIENTO",
                    legacy_id=(
                        legacy_cabecera(
                            key
                        )
                    ),
                    tabla_destino=(
                        "movimientos"
                    ),
                    destino_id=(
                        movimiento.id
                    ),
                    datos=list(
                        key
                    ),
                )

            # =================================================
            # REFERENCIAS - DETALLES
            # =================================================

            for fila in data[
                "movimientos"
            ]:

                detalle = detalles_db[
                    fila[
                        "legacy_id"
                    ]
                ]

                registrar_referencia(
                    db,
                    importacion_id=(
                        importacion.id
                    ),
                    entidad=(
                        "MOVIMIENTO_DETALLE"
                    ),
                    legacy_id=(
                        fila[
                            "legacy_id"
                        ]
                    ),
                    tabla_destino=(
                        "movimiento_detalles"
                    ),
                    destino_id=(
                        detalle.id
                    ),
                    datos=fila,
                )

            # =================================================
            # REFERENCIAS - LOTES
            # =================================================

            for fila in data[
                "lotes"
            ]:

                lote = lotes_db[
                    fila[
                        "legacy_id"
                    ]
                ]

                registrar_referencia(
                    db,
                    importacion_id=(
                        importacion.id
                    ),
                    entidad="LOTE",
                    legacy_id=(
                        fila[
                            "legacy_id"
                        ]
                    ),
                    tabla_destino=(
                        "lotes"
                    ),
                    destino_id=(
                        lote.id
                    ),
                    datos=fila,
                )

            # =================================================
            # REFERENCIAS - FIFO
            # =================================================

            for fila in data[
                "fifo"
            ]:

                consumo = fifo_db[
                    fila[
                        "legacy_id"
                    ]
                ]

                registrar_referencia(
                    db,
                    importacion_id=(
                        importacion.id
                    ),
                    entidad="CONSUMO_FIFO",
                    legacy_id=(
                        fila[
                            "legacy_id"
                        ]
                    ),
                    tabla_destino=(
                        "consumos_fifo"
                    ),
                    destino_id=(
                        consumo.id
                    ),
                    datos=fila,
                )

            db.flush()

            # =================================================
            # INTEGRIDAD FINAL
            # =================================================

            resultado = (
                validar_integridad_kardex(
                    db
                )
            )

            if (
                resultado.total_problemas
                != 0
            ):

                raise RuntimeError(
                    "Integridad final "
                    "incorrecta: "
                    f"{resultado.total_problemas}"
                )

            # =================================================
            # CONTEOS LEGACY FINALES
            # =================================================

            detalles_final = (
                db.scalar(
                    select(
                        func.count()
                    )
                    .select_from(
                        MovimientoDetalle
                    )
                    .where(
                        MovimientoDetalle
                        .legacy_id
                        .is_not(None)
                    )
                )
                or 0
            )

            lotes_final = (
                db.scalar(
                    select(
                        func.count()
                    )
                    .select_from(
                        Lote
                    )
                    .where(
                        Lote.legacy_id
                        .is_not(None)
                    )
                )
                or 0
            )

            fifo_final = (
                db.scalar(
                    select(
                        func.count()
                    )
                    .select_from(
                        ConsumoFIFO
                    )
                    .where(
                        ConsumoFIFO.legacy_id
                        .is_not(None)
                    )
                )
                or 0
            )

            assert (
                detalles_final
                == len(
                    data[
                        "movimientos"
                    ]
                )
            )

            assert (
                lotes_final
                == len(
                    data[
                        "lotes"
                    ]
                )
            )

            assert (
                fifo_final
                == len(
                    data[
                        "fifo"
                    ]
                )
            )

            # =================================================
            # CERRAR IMPORTACION
            # =================================================

            registros_leidos = (
                len(
                    data[
                        "proyectos"
                    ]
                )
                + len(
                    data[
                        "proveedores"
                    ]
                )
                + len(
                    data[
                        "productos"
                    ]
                )
                + len(
                    data[
                        "movimientos"
                    ]
                )
                + len(
                    data[
                        "lotes"
                    ]
                )
                + len(
                    data[
                        "fifo"
                    ]
                )
            )

            registros_nuevos = (
                proyectos_nuevos
                + proveedores_nuevos
                + productos_nuevos
                + detalles_nuevos
                + lotes_nuevos
                + fifo_nuevos
            )

            importacion.registros_leidos = (
                registros_leidos
            )

            importacion.registros_nuevos = (
                registros_nuevos
            )

            importacion.registros_existentes = (
                registros_leidos
                - registros_nuevos
            )

            importacion.registros_actualizados = (
                0
            )

            importacion.total_incidencias = (
                0
            )

            importacion.estado = (
                "COMPLETADA"
            )

            importacion.finalizado_en = (
                datetime.now()
            )

            importacion.detalle = (
                json.dumps(
                    {
                        "proyectos_nuevos":
                            proyectos_nuevos,
                        "proveedores_nuevos":
                            proveedores_nuevos,
                        "productos_nuevos":
                            productos_nuevos,
                        "cabeceras_nuevas":
                            cabeceras_nuevas,
                        "detalles_nuevos":
                            detalles_nuevos,
                        "lotes_nuevos":
                            lotes_nuevos,
                        "fifo_nuevos":
                            fifo_nuevos,
                        "stock_final":
                            str(
                                total_stock_bd
                            ),
                        "valor_final":
                            str(
                                total_valor_bd
                            ),
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )

            db.flush()

            # =================================================
            # MOSTRAR ANTES DEL COMMIT
            # =================================================

            print()
            print("=" * 78)
            print(
                "RESULTADO ANTES DEL COMMIT"
            )
            print("=" * 78)

            print(
                "Importacion ID:",
                importacion.id,
            )

            print(
                "Modo:",
                modo,
            )

            print(
                "Proyectos nuevos:",
                proyectos_nuevos,
            )

            print(
                "Proveedores nuevos:",
                proveedores_nuevos,
            )

            print(
                "Productos nuevos:",
                productos_nuevos,
            )

            print(
                "Cabeceras nuevas:",
                cabeceras_nuevas,
            )

            print(
                "Detalles nuevos:",
                detalles_nuevos,
            )

            print(
                "Lotes nuevos:",
                lotes_nuevos,
            )

            print(
                "FIFO nuevos:",
                fifo_nuevos,
            )

            print(
                "Detalles legacy:",
                detalles_final,
            )

            print(
                "Lotes legacy:",
                lotes_final,
            )

            print(
                "FIFO legacy:",
                fifo_final,
            )

            print(
                "Stock BD:",
                total_stock_bd,
            )

            print(
                "Stock Excel:",
                total_stock_excel,
            )

            print(
                "Valor BD:",
                total_valor_bd.quantize(
                    Decimal("0.01")
                ),
            )

            print(
                "Valor Excel:",
                total_valor_excel.quantize(
                    Decimal("0.01")
                ),
            )

            print(
                "Integridad:",
                resultado.estado,
            )

            print(
                "Problemas:",
                resultado.total_problemas,
            )

            # =================================================
            # COMMIT
            # =================================================

            db.commit()

            print()
            print("=" * 78)
            print(
                "IMPORTACION KARDEX: OK"
            )
            print(
                "COMMIT REALIZADO"
            )
            print("=" * 78)

            return 0

        except Exception as exc:

            db.rollback()

            print()
            print("=" * 78)
            print(
                "IMPORTACION KARDEX: ERROR"
            )
            print(
                "ROLLBACK REALIZADO"
            )
            print("=" * 78)

            print(
                type(exc).__name__
                + ":",
                exc,
            )

            raise


if __name__ == "__main__":

    raise SystemExit(
        main()
    )