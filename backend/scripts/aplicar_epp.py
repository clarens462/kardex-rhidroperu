from __future__ import annotations

import argparse
import json
import sys
import traceback

from collections import defaultdict
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent

for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from preflight_epp import (  # noqa: E402
    EXPECTED_SHA256,
    XLSMReader,
    decimal,
    matriz_requisitos,
    normalizar_texto,
    texto,
)
from importar_epp import (  # noqa: E402
    EXPECTED,
    almacen_para_categoria,
    canon,
    codigo_tipo_epp,
    es_producto_epp,
    es_pseudo_destinatario,
    hash_payload,
    observacion_matriz,
    parse_vida,
    sha256_archivo,
    tipo_epp_producto,
    vida_general_por_tipo,
)


FUENTE = "EPP"
ALMACENES_HSE = ("HSE-EPP", "HSE-BOT", "HSE-GEN")


def q4(v):
    return Decimal(v).quantize(Decimal("0.0001"))


def q6(v):
    return Decimal(v).quantize(Decimal("0.000001"))


def crear_registro_importacion(engine, archivo, sha):
    from sqlalchemy import text as sql

    with engine.begin() as conn:
        return int(
            conn.execute(
                sql(
                    """
                    INSERT INTO importaciones_archivo (
                        fuente, nombre_archivo, sha256, tamano_bytes,
                        modo, estado, registros_leidos,
                        registros_nuevos, registros_existentes,
                        registros_actualizados, total_incidencias, detalle
                    )
                    VALUES (
                        'EPP', :nombre, :sha, :tamano,
                        'INICIAL', 'INICIADA', 0, 0, 0, 0, 0,
                        '15.8.5.5 - Importacion EPP transaccional'
                    )
                    RETURNING id
                    """
                ),
                {
                    "nombre": archivo.name,
                    "sha": sha,
                    "tamano": archivo.stat().st_size,
                },
            ).scalar_one()
        )


def marcar_fallida(engine, importacion_id, exc):
    from sqlalchemy import text as sql

    detalle = (
        f"{type(exc).__name__}: {exc}\n"
        + traceback.format_exc(limit=8)
    )[:10000]

    with engine.begin() as conn:
        conn.execute(
            sql(
                """
                UPDATE importaciones_archivo
                SET estado='FALLIDA',
                    finalizado_en=now(),
                    detalle=:detalle
                WHERE id=:id
                """
            ),
            {
                "id": importacion_id,
                "detalle": detalle,
            },
        )


class Ctx:
    def __init__(self, conn, importacion_id):
        from sqlalchemy import text as sql

        self.conn = conn
        self.sql = sql
        self.importacion_id = importacion_id
        self.nuevas = 0
        self.existentes = 0
        self.tocadas = set()

        rows = conn.execute(
            sql(
                """
                SELECT id, entidad, legacy_id, tabla_destino,
                       destino_id, hash_datos
                FROM importacion_referencias
                WHERE fuente='EPP'
                """
            )
        ).mappings().all()

        self.refs = {
            (r["entidad"], r["legacy_id"]): dict(r)
            for r in rows
        }

    def ensure(
        self,
        entidad,
        legacy_id,
        tabla_destino,
        payload,
        create_fn,
    ):
        key = (entidad, legacy_id)
        h = hash_payload(payload)
        old = self.refs.get(key)

        if old is not None:
            if old["tabla_destino"] != tabla_destino:
                raise RuntimeError(
                    f"Referencia incompatible {entidad}/{legacy_id}"
                )

            if old.get("hash_datos") and old["hash_datos"] != h:
                raise RuntimeError(
                    f"HASH CAMBIADO {entidad}/{legacy_id}"
                )

            if key not in self.tocadas:
                self.conn.execute(
                    self.sql(
                        """
                        UPDATE importacion_referencias
                        SET ultima_importacion_id=:imp,
                            actualizado_en=now()
                        WHERE id=:id
                        """
                    ),
                    {"imp": self.importacion_id, "id": old["id"]},
                )
                self.existentes += 1
                self.tocadas.add(key)

            return int(old["destino_id"]), False

        destino_id = int(create_fn())

        ref_id = int(
            self.conn.execute(
                self.sql(
                    """
                    INSERT INTO importacion_referencias (
                        fuente, entidad, legacy_id, tabla_destino,
                        destino_id, hash_datos,
                        importacion_origen_id, ultima_importacion_id
                    )
                    VALUES (
                        'EPP', :entidad, :legacy_id, :tabla,
                        :destino_id, :hash,
                        :imp, :imp
                    )
                    RETURNING id
                    """
                ),
                {
                    "entidad": entidad,
                    "legacy_id": legacy_id,
                    "tabla": tabla_destino,
                    "destino_id": destino_id,
                    "hash": h,
                    "imp": self.importacion_id,
                },
            ).scalar_one()
        )

        self.refs[key] = {
            "id": ref_id,
            "entidad": entidad,
            "legacy_id": legacy_id,
            "tabla_destino": tabla_destino,
            "destino_id": destino_id,
            "hash_datos": h,
        }
        self.nuevas += 1
        self.tocadas.add(key)

        return destino_id, True

    def validar_ref_incidencia(
        self,
        entidad,
        legacy_id,
        payload,
    ):
        key = (entidad, legacy_id)
        h = hash_payload(payload)
        old = self.refs.get(key)

        if old is None:
            return None, h

        if old["tabla_destino"] != "importacion_incidencias":
            raise RuntimeError(
                f"Referencia de incidencia incompatible {entidad}/{legacy_id}"
            )

        if old.get("hash_datos") and old["hash_datos"] != h:
            raise RuntimeError(
                f"HASH CAMBIADO {entidad}/{legacy_id}"
            )

        if key not in self.tocadas:
            self.existentes += 1
            self.tocadas.add(key)

        return old, h

    def registrar_o_actualizar_ref_incidencia(
        self,
        entidad,
        legacy_id,
        destino_id,
        h,
        old,
    ):
        key = (entidad, legacy_id)

        if old is None:
            ref_id = int(
                self.conn.execute(
                    self.sql(
                        """
                        INSERT INTO importacion_referencias (
                            fuente, entidad, legacy_id, tabla_destino,
                            destino_id, hash_datos,
                            importacion_origen_id, ultima_importacion_id
                        )
                        VALUES (
                            'EPP', :entidad, :legacy_id,
                            'importacion_incidencias',
                            :destino_id, :hash, :imp, :imp
                        )
                        RETURNING id
                        """
                    ),
                    {
                        "entidad": entidad,
                        "legacy_id": legacy_id,
                        "destino_id": destino_id,
                        "hash": h,
                        "imp": self.importacion_id,
                    },
                ).scalar_one()
            )
            self.refs[key] = {
                "id": ref_id,
                "entidad": entidad,
                "legacy_id": legacy_id,
                "tabla_destino": "importacion_incidencias",
                "destino_id": destino_id,
                "hash_datos": h,
            }
            self.nuevas += 1
            self.tocadas.add(key)
        else:
            self.conn.execute(
                self.sql(
                    """
                    UPDATE importacion_referencias
                    SET destino_id=:destino_id,
                        ultima_importacion_id=:imp,
                        actualizado_en=now()
                    WHERE id=:id
                    """
                ),
                {
                    "destino_id": destino_id,
                    "imp": self.importacion_id,
                    "id": old["id"],
                },
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument(
        "--expected-sha256",
        default=EXPECTED_SHA256,
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if not args.apply:
        raise SystemExit(
            "ABORTADO: este script requiere --apply."
        )

    archivo = Path(args.file).resolve()

    if not archivo.exists():
        raise SystemExit(f"NO EXISTE: {archivo}")

    sha = sha256_archivo(archivo)

    if sha.lower() != args.expected_sha256.lower():
        raise SystemExit(
            "ABORTADO: SHA256 distinto.\n"
            f"Esperado: {args.expected_sha256}\n"
            f"Actual:   {sha}"
        )

    from sqlalchemy import text as sql
    from app.database.connection import engine

    if engine.url.database != "kardex_rhidroperu_test":
        raise SystemExit(
            "ABORTADO: APPLY habilitado SOLO para "
            "kardex_rhidroperu_test.\n"
            f"BASE: {engine.url.database}"
        )

    # =========================================================
    # LEER Y VALIDAR FUENTE ANTES DE ESCRIBIR
    # =========================================================
    reader = XLSMReader(archivo)

    try:
        maestros = reader.table_rows("maestro_epp")
        trabajadores_master = reader.table_rows("maestro_trabajadores")
        proyectos_master = reader.table_rows("maestro_proyectos")
        proveedores_master = reader.table_rows("maestro_proveedores")
        base = reader.table_rows("base_de_datos")
        fifo = reader.table_rows("movimientos_fifo")
        lotes = reader.table_rows("compras_epp")
        stock = reader.table_rows("tblStockActual")
        anulaciones = reader.table_rows("tblAnulaciones")
        matriz = matriz_requisitos(reader)
    finally:
        reader.close()

    counts = {
        "productos": len(maestros),
        "trabajadores_master": len(trabajadores_master),
        "proyectos_master": len(proyectos_master),
        "proveedores_master": len(proveedores_master),
        "base": len(base),
        "fifo": len(fifo),
        "lotes": len(lotes),
        "stock": len(stock),
        "anulaciones": len(anulaciones),
        "matriz_fuente": len(matriz),
    }

    for k, expected in EXPECTED.items():
        if counts[k] != expected:
            raise SystemExit(
                f"ABORTADO: cambió la fuente {k}: "
                f"{counts[k]} != {expected}"
            )

    master_by_code = {
        normalizar_texto(r.get("CÓDIGO")): r
        for r in maestros
        if texto(r.get("CÓDIGO"))
    }

    if len(master_by_code) != 104:
        raise SystemExit(
            "ABORTADO: catálogo EPP con códigos duplicados/vacíos."
        )

    product_type_by_code = {}

    for r in maestros:
        code = normalizar_texto(r.get("CÓDIGO"))
        if es_producto_epp(texto(r.get("CATEGORIA"))):
            product_type_by_code[code] = tipo_epp_producto(r)

    if len(product_type_by_code) != 72:
        raise SystemExit(
            f"ABORTADO: productos EPP={len(product_type_by_code)} != 72"
        )

    fifo_ids = {
        normalizar_texto(r.get("ID_ENTREGA"))
        for r in fifo
        if texto(r.get("ID_ENTREGA"))
    }

    anulados_ids = {
        normalizar_texto(r.get("ID_ENTREGA"))
        for r in anulaciones
        if texto(r.get("ID_ENTREGA"))
    }

    base_actual = [
        r for r in base
        if normalizar_texto(r.get("ID_ENTREGA")) in fifo_ids
    ]

    base_historica = [
        r for r in base
        if normalizar_texto(r.get("ID_ENTREGA")) not in fifo_ids
        and normalizar_texto(r.get("ID_ENTREGA")) not in anulados_ids
    ]

    invalidas_historicas = [
        r for r in base_historica
        if not texto(r.get("CODIGO"))
        or normalizar_texto(r.get("CODIGO")) not in master_by_code
    ]

    invalid_rows = {
        int(r["_excel_row"])
        for r in invalidas_historicas
    }

    historicas_validas = [
        r for r in base_historica
        if int(r["_excel_row"]) not in invalid_rows
    ]

    if not (
        len(base_actual) == 61
        and len(historicas_validas) == 5954
        and len(invalidas_historicas) == 9
    ):
        raise SystemExit(
            "ABORTADO: distribución histórica/actual inesperada."
        )

    # FIFO exacto
    base_qty = defaultdict(lambda: Decimal("0"))
    fifo_qty = defaultdict(lambda: Decimal("0"))
    fifo_by_key = defaultdict(list)

    for r in base_actual:
        key = (
            normalizar_texto(r.get("ID_ENTREGA")),
            normalizar_texto(r.get("CODIGO")),
        )
        qty = decimal(r.get("CANTIDAD"), Decimal("0")) or Decimal("0")
        if qty <= 0:
            raise SystemExit(f"ABORTADO: cantidad <=0 {key}")
        base_qty[key] += qty

    for r in fifo:
        key = (
            normalizar_texto(r.get("ID_ENTREGA")),
            normalizar_texto(r.get("CODIGO")),
        )
        qty = decimal(r.get("CANTIDAD"), Decimal("0")) or Decimal("0")
        if qty <= 0:
            raise SystemExit(f"ABORTADO: FIFO <=0 {key}")
        fifo_qty[key] += qty
        fifo_by_key[key].append(r)

    if base_qty != fifo_qty:
        raise SystemExit("ABORTADO: base actual != FIFO")

    if sum(fifo_qty.values(), Decimal("0")) != Decimal("74"):
        raise SystemExit("ABORTADO: FIFO total != 74")

    # Lotes exactos
    lotes_by_id = {
        normalizar_texto(r.get("ID_LOTE")): r
        for r in lotes
        if texto(r.get("ID_LOTE"))
    }

    if len(lotes_by_id) != 68:
        raise SystemExit("ABORTADO: lotes != 68")

    fifo_por_lote = defaultdict(lambda: Decimal("0"))

    for r in fifo:
        lid = normalizar_texto(r.get("ID_LOTE"))
        if lid not in lotes_by_id:
            raise SystemExit(f"ABORTADO: FIFO lote inexistente {lid}")
        fifo_por_lote[lid] += (
            decimal(r.get("CANTIDAD"), Decimal("0")) or Decimal("0")
        )

    lote_qty = defaultdict(lambda: Decimal("0"))
    lote_val = defaultdict(lambda: Decimal("0"))

    for r in lotes:
        lid = normalizar_texto(r.get("ID_LOTE"))
        codigo = normalizar_texto(r.get("CODIGO"))
        ingreso = decimal(r.get("CANTIDAD_INGRESO"), Decimal("0")) or Decimal("0")
        salida = decimal(r.get("CANTIDAD_SALIDA"), Decimal("0")) or Decimal("0")
        saldo = decimal(r.get("SALDO_LOTE"), Decimal("0")) or Decimal("0")
        costo = decimal(r.get("COSTO_UNITARIO"), Decimal("0")) or Decimal("0")

        if codigo not in master_by_code:
            raise SystemExit(f"ABORTADO: producto lote desconocido {codigo}")

        if ingreso != salida + saldo:
            raise SystemExit(f"ABORTADO: lote no reconcilia {lid}")

        if salida != fifo_por_lote.get(lid, Decimal("0")):
            raise SystemExit(f"ABORTADO: salida lote != FIFO {lid}")

        lote_qty[codigo] += saldo
        lote_val[codigo] += saldo * costo

    stock_qty = defaultdict(lambda: Decimal("0"))
    stock_val = defaultdict(lambda: Decimal("0"))

    for r in stock:
        code = normalizar_texto(r.get("CODIGO"))
        stock_qty[code] += (
            decimal(r.get("STOCK_ACTUAL"), Decimal("0")) or Decimal("0")
        )
        stock_val[code] += (
            decimal(r.get("VALOR_STOCK"), Decimal("0")) or Decimal("0")
        )

    diferencias_stock = []

    for codigo in sorted(
        set(stock_qty) | set(lote_qty)
    ):
        cantidad_stock = stock_qty.get(
            codigo,
            Decimal("0"),
        )
        cantidad_lotes = lote_qty.get(
            codigo,
            Decimal("0"),
        )

        if cantidad_stock != cantidad_lotes:
            diferencias_stock.append(
                (
                    codigo,
                    cantidad_stock,
                    cantidad_lotes,
                )
            )

    if diferencias_stock:
        detalle = "; ".join(
            f"{codigo}: stock={cantidad_stock}, lotes={cantidad_lotes}"
            for codigo, cantidad_stock, cantidad_lotes
            in diferencias_stock[:20]
        )

        raise SystemExit(
            "ABORTADO: stock != saldo de lotes. "
            + detalle
        )

    for code in set(stock_val) | set(lote_val):
        a = stock_val.get(code, Decimal("0")).quantize(Decimal("0.01"))
        b = lote_val.get(code, Decimal("0")).quantize(Decimal("0.01"))
        if a != b:
            raise SystemExit(f"ABORTADO: valor stock != lotes {code}")

    if sum(stock_qty.values(), Decimal("0")) != Decimal("1175"):
        raise SystemExit("ABORTADO: stock total != 1175")

    if (
        sum(stock_val.values(), Decimal("0")).quantize(Decimal("0.01"))
        != Decimal("3729.39")
    ):
        raise SystemExit("ABORTADO: valor total != 3729.39")

    # Trabajadores
    current_worker_by_norm = {}

    for r in trabajadores_master:
        nombre = texto(r.get("NOMBRE"))
        if nombre and not es_pseudo_destinatario(nombre):
            current_worker_by_norm[normalizar_texto(nombre)] = nombre

    hist_worker_by_norm = {}

    for r in base:
        nombre = texto(r.get("NOMBRE"))
        if nombre and not es_pseudo_destinatario(nombre):
            hist_worker_by_norm.setdefault(normalizar_texto(nombre), nombre)

    all_worker_norms = set(current_worker_by_norm) | set(hist_worker_by_norm)

    if len(all_worker_norms) != 216:
        raise SystemExit(
            f"ABORTADO: trabajadores normalizados={len(all_worker_norms)}"
        )

    # Proyectos
    current_project_by_norm = {}

    for r in proyectos_master:
        nombre = texto(r.get("PROYECTO"))
        if nombre:
            current_project_by_norm[normalizar_texto(nombre)] = nombre

    historical_project_by_norm = {}

    for r in base:
        nombre = texto(r.get("PROYECTO"))
        if nombre:
            historical_project_by_norm.setdefault(
                normalizar_texto(nombre),
                nombre,
            )

    current_fifo_projects = {
        normalizar_texto(r.get("PROYECTO"))
        for r in base_actual
        if texto(r.get("PROYECTO"))
    }

    all_project_norms = (
        set(current_project_by_norm)
        | set(historical_project_by_norm)
    )

    if len(all_project_norms) != 104:
        raise SystemExit(
            f"ABORTADO: proyectos fuente={len(all_project_norms)}"
        )

    # Matriz
    matrix_groups = defaultdict(list)
    cargos_by_norm = {}
    matrix_type_names = {}

    for r in matriz:
        cargo = texto(r.get("cargo"))
        epp = texto(r.get("epp"))

        if not cargo or not epp:
            raise SystemExit(
                f"ABORTADO: matriz incompleta fila={r.get('fila')}"
            )

        cargo_norm = normalizar_texto(cargo)
        type_key = canon(epp)

        cargos_by_norm[cargo_norm] = cargo
        matrix_type_names[type_key] = epp.strip()
        matrix_groups[(cargo_norm, type_key)].append(r)

    if len(cargos_by_norm) != 4 or len(matrix_groups) != 41:
        raise SystemExit(
            "ABORTADO: matriz no coincide con 4 cargos / 41 detalles."
        )

    product_type_names = {
        canon(name): name
        for name in product_type_by_code.values()
    }

    all_type_keys = set(matrix_type_names) | set(product_type_names)

    if len(all_type_keys) != 34:
        raise SystemExit(
            f"ABORTADO: tipos EPP={len(all_type_keys)} != 34"
        )

    type_display = {
        k: matrix_type_names.get(k) or product_type_names[k]
        for k in all_type_keys
    }

    type_codes = {
        k: codigo_tipo_epp(type_display[k])
        for k in all_type_keys
    }

    if len(set(type_codes.values())) != 34:
        raise SystemExit("ABORTADO: colision de códigos TipoEPP")

    general_life = vida_general_por_tipo(matriz)

    # =========================================================
    # REGISTRO DE IMPORTACION + TRANSACCION
    # =========================================================
    importacion_id = crear_registro_importacion(engine, archivo, sha)

    print(f"Importacion EPP ID: {importacion_id}")
    print(f"BASE: {engine.url.database}")
    print("Iniciando transaccion...")

    try:
        with engine.begin() as conn:
            ctx = Ctx(conn, importacion_id)

            # Almacenes
            almacenes = conn.execute(
                sql(
                    """
                    SELECT id, codigo, activo
                    FROM almacenes
                    WHERE codigo IN ('HSE-EPP','HSE-BOT','HSE-GEN')
                    """
                )
            ).mappings().all()

            almacen_by_code = {
                normalizar_texto(r["codigo"]): dict(r)
                for r in almacenes
            }

            for code in ALMACENES_HSE:
                row = almacen_by_code.get(normalizar_texto(code))
                if row is None or not row["activo"]:
                    raise RuntimeError(f"Almacen no disponible: {code}")

            # ---------- PROYECTOS ----------
            project_rows = conn.execute(
                sql("SELECT id,nombre,estado FROM proyectos")
            ).mappings().all()

            project_by_norm = {}

            for p in project_rows:
                key = normalizar_texto(p["nombre"])
                if key in project_by_norm:
                    raise RuntimeError(
                        f"Proyecto ambiguo por normalizacion: {p['nombre']}"
                    )
                project_by_norm[key] = dict(p)

            project_id_by_norm = {}

            for norm in sorted(all_project_norms):
                nombre = (
                    current_project_by_norm.get(norm)
                    or historical_project_by_norm[norm]
                )
                estado = (
                    "ACTIVO"
                    if norm in current_project_by_norm
                    or norm in current_fifo_projects
                    else "INACTIVO"
                )
                payload = {"nombre": nombre, "estado": estado}

                def create_project(
                    norm=norm,
                    nombre=nombre,
                    estado=estado,
                ):
                    existing = project_by_norm.get(norm)

                    if existing:
                        return existing["id"]

                    pid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO proyectos(nombre,estado)
                                VALUES(:nombre,:estado)
                                RETURNING id
                                """
                            ),
                            {"nombre": nombre, "estado": estado},
                        ).scalar_one()
                    )
                    project_by_norm[norm] = {
                        "id": pid,
                        "nombre": nombre,
                        "estado": estado,
                    }
                    return pid

                pid, _ = ctx.ensure(
                    "PROYECTO",
                    norm,
                    "proyectos",
                    payload,
                    create_project,
                )
                project_id_by_norm[norm] = pid

            # ---------- PROVEEDORES ----------
            supplier_rows = conn.execute(
                sql("SELECT id,razon_social,ruc,estado FROM proveedores")
            ).mappings().all()

            supplier_by_norm = {
                normalizar_texto(r["razon_social"]): dict(r)
                for r in supplier_rows
            }

            supplier_id_by_norm = {}

            for r in proveedores_master:
                nombre = texto(r.get("PROVEEDOR"))
                norm = normalizar_texto(nombre)

                if not norm or norm == "DEVOLUCION":
                    continue

                payload = {"razon_social": nombre}

                def create_supplier(norm=norm, nombre=nombre):
                    if norm in supplier_by_norm:
                        return supplier_by_norm[norm]["id"]

                    sid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO proveedores(
                                    razon_social,ruc,estado
                                )
                                VALUES(:nombre,NULL,'ACTIVO')
                                RETURNING id
                                """
                            ),
                            {"nombre": nombre},
                        ).scalar_one()
                    )
                    supplier_by_norm[norm] = {
                        "id": sid,
                        "razon_social": nombre,
                        "ruc": None,
                        "estado": "ACTIVO",
                    }
                    return sid

                sid, _ = ctx.ensure(
                    "PROVEEDOR",
                    norm,
                    "proveedores",
                    payload,
                    create_supplier,
                )
                supplier_id_by_norm[norm] = sid

            # ---------- PRODUCTOS ----------
            product_rows = conn.execute(
                sql(
                    """
                    SELECT id,codigo,descripcion,marca,unidad,activo
                    FROM productos
                    """
                )
            ).mappings().all()

            product_by_code = {
                normalizar_texto(r["codigo"]): dict(r)
                for r in product_rows
            }

            product_id_by_code = {}

            for r in maestros:
                codigo = texto(r.get("CÓDIGO"))
                code = normalizar_texto(codigo)
                descripcion = texto(r.get("DESCRIPCION"))
                categoria = texto(r.get("CATEGORIA"))
                talla = texto(r.get("TALLA"))
                unidad = texto(r.get("UNIDAD"))
                activo_raw = texto(r.get("ACTIVO"))
                activo = normalizar_texto(activo_raw) in {
                    "SI", "ACTIVO", "TRUE", "1"
                }
                stock_min = (
                    decimal(r.get("STOCK_MINIMO"), Decimal("0"))
                    or Decimal("0")
                )
                almacen = almacen_para_categoria(categoria)

                payload = {
                    "codigo": codigo,
                    "descripcion": descripcion,
                    "categoria": categoria,
                    "talla": talla,
                    "unidad": unidad,
                    "activo": activo_raw,
                    "stock_minimo": str(stock_min),
                    "almacen": almacen,
                }

                def create_product(
                    code=code,
                    codigo=codigo,
                    descripcion=descripcion,
                    unidad=unidad,
                    activo=activo,
                ):
                    old = product_by_code.get(code)

                    if old:
                        if (
                            normalizar_texto(old["descripcion"])
                            != normalizar_texto(descripcion)
                            or normalizar_texto(old["unidad"])
                            != normalizar_texto(unidad)
                        ):
                            raise RuntimeError(
                                f"Producto incompatible existente: {codigo}"
                            )
                        return old["id"]

                    pid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO productos(
                                    codigo,descripcion,marca,unidad,activo
                                )
                                VALUES(
                                    :codigo,:descripcion,NULL,:unidad,:activo
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "codigo": codigo,
                                "descripcion": descripcion,
                                "unidad": unidad,
                                "activo": activo,
                            },
                        ).scalar_one()
                    )
                    product_by_code[code] = {
                        "id": pid,
                        "codigo": codigo,
                        "descripcion": descripcion,
                        "marca": None,
                        "unidad": unidad,
                        "activo": activo,
                    }
                    return pid

                pid, _ = ctx.ensure(
                    "PRODUCTO",
                    codigo,
                    "productos",
                    payload,
                    create_product,
                )
                product_id_by_code[code] = pid

            # ---------- TRABAJADORES ----------
            worker_rows = conn.execute(
                sql(
                    """
                    SELECT id,nombre_completo,cargo_id,activo
                    FROM trabajadores
                    """
                )
            ).mappings().all()

            workers_by_norm = defaultdict(list)

            for w in worker_rows:
                workers_by_norm[
                    normalizar_texto(w["nombre_completo"])
                ].append(dict(w))

            worker_id_by_norm = {}

            for norm in sorted(all_worker_norms):
                if len(workers_by_norm.get(norm, [])) > 1:
                    raise RuntimeError(f"Trabajador ambiguo: {norm}")

                nombre = (
                    current_worker_by_norm.get(norm)
                    or hist_worker_by_norm[norm]
                )
                activo = norm in current_worker_by_norm
                payload = {"nombre": nombre, "activo": activo}

                def create_worker(
                    norm=norm,
                    nombre=nombre,
                    activo=activo,
                ):
                    old = workers_by_norm.get(norm, [])

                    if old:
                        return old[0]["id"]

                    obs = (
                        "Importado desde maestro EPP actual."
                        if activo
                        else (
                            "Trabajador historico importado desde "
                            "ENTREGA DE EPPS; no figura en maestro actual."
                        )
                    )

                    wid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO trabajadores(
                                    documento,nombre_completo,cargo_id,
                                    area,telefono,fecha_ingreso,
                                    observacion,activo
                                )
                                VALUES(
                                    NULL,:nombre,NULL,NULL,NULL,NULL,
                                    :obs,:activo
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "nombre": nombre,
                                "obs": obs,
                                "activo": activo,
                            },
                        ).scalar_one()
                    )
                    workers_by_norm[norm] = [{
                        "id": wid,
                        "nombre_completo": nombre,
                        "cargo_id": None,
                        "activo": activo,
                    }]
                    return wid

                wid, _ = ctx.ensure(
                    "TRABAJADOR",
                    norm,
                    "trabajadores",
                    payload,
                    create_worker,
                )
                worker_id_by_norm[norm] = wid

            # ---------- CARGOS ----------
            cargo_rows = conn.execute(
                sql("SELECT id,nombre,activo FROM cargos")
            ).mappings().all()

            cargo_by_norm = {
                normalizar_texto(c["nombre"]): dict(c)
                for c in cargo_rows
            }

            cargo_id_by_norm = {}

            for norm, nombre in sorted(cargos_by_norm.items()):
                payload = {"nombre": nombre}

                def create_cargo(norm=norm, nombre=nombre):
                    if norm in cargo_by_norm:
                        return cargo_by_norm[norm]["id"]

                    cid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO cargos(nombre,descripcion,activo)
                                VALUES(
                                    :nombre,
                                    'Cargo importado desde MATRIZ DE EPPS.',
                                    TRUE
                                )
                                RETURNING id
                                """
                            ),
                            {"nombre": nombre},
                        ).scalar_one()
                    )
                    cargo_by_norm[norm] = {
                        "id": cid,
                        "nombre": nombre,
                        "activo": True,
                    }
                    return cid

                cid, _ = ctx.ensure(
                    "CARGO",
                    norm,
                    "cargos",
                    payload,
                    create_cargo,
                )
                cargo_id_by_norm[norm] = cid

            # ---------- TIPOS EPP ----------
            tipo_rows = conn.execute(
                sql(
                    """
                    SELECT id,codigo,nombre,categoria,
                           vida_util_valor,vida_util_unidad,activo
                    FROM tipos_epp
                    """
                )
            ).mappings().all()

            tipo_by_key = {
                canon(t["nombre"]): dict(t)
                for t in tipo_rows
            }

            type_id_by_key = {}

            for key in sorted(all_type_keys):
                nombre = type_display[key]
                vida_valor, vida_unidad = general_life.get(
                    key,
                    (None, None),
                )

                linked_categories = sorted({
                    normalizar_texto(
                        master_by_code[code].get("CATEGORIA")
                    )
                    for code, type_name in product_type_by_code.items()
                    if canon(type_name) == key
                })

                categoria = (
                    " / ".join(linked_categories)
                    if linked_categories
                    else "MATRIZ"
                )

                codigo_tipo = type_codes[key]

                payload = {
                    "codigo": codigo_tipo,
                    "nombre": nombre,
                    "vida": (vida_valor, vida_unidad),
                }

                def create_tipo(
                    key=key,
                    nombre=nombre,
                    categoria=categoria,
                    codigo_tipo=codigo_tipo,
                    vida_valor=vida_valor,
                    vida_unidad=vida_unidad,
                ):
                    if key in tipo_by_key:
                        return tipo_by_key[key]["id"]

                    tid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO tipos_epp(
                                    codigo,nombre,categoria,
                                    vida_util_valor,factor_riesgo,
                                    descripcion_riesgo,uso,
                                    especificaciones,norma,activo,
                                    vida_util_unidad
                                )
                                VALUES(
                                    :codigo,:nombre,:categoria,
                                    :valor,NULL,NULL,NULL,NULL,NULL,
                                    TRUE,:unidad
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "codigo": codigo_tipo,
                                "nombre": nombre,
                                "categoria": categoria,
                                "valor": vida_valor,
                                "unidad": vida_unidad,
                            },
                        ).scalar_one()
                    )
                    tipo_by_key[key] = {
                        "id": tid,
                        "codigo": codigo_tipo,
                        "nombre": nombre,
                    }
                    return tid

                tid, _ = ctx.ensure(
                    "TIPO_EPP",
                    key,
                    "tipos_epp",
                    payload,
                    create_tipo,
                )
                type_id_by_key[key] = tid

            # ---------- PRODUCTOS EPP ----------
            pe_rows = conn.execute(
                sql(
                    """
                    SELECT id,producto_id,tipo_epp_id,talla,stock_minimo,activo
                    FROM productos_epp
                    """
                )
            ).mappings().all()

            pe_by_product = {
                int(r["producto_id"]): dict(r)
                for r in pe_rows
            }

            product_epp_id_by_code = {}

            for code, type_name in sorted(product_type_by_code.items()):
                source = master_by_code[code]
                codigo = texto(source.get("CÓDIGO"))
                product_id = product_id_by_code[code]
                type_id = type_id_by_key[canon(type_name)]
                talla = texto(source.get("TALLA")) or None
                stock_min = (
                    decimal(source.get("STOCK_MINIMO"), Decimal("0"))
                    or Decimal("0")
                )

                payload = {
                    "producto_codigo": codigo,
                    "tipo": type_name,
                    "talla": texto(source.get("TALLA")),
                    "stock_minimo": str(stock_min),
                }

                def create_pe(
                    product_id=product_id,
                    type_id=type_id,
                    talla=talla,
                    stock_min=stock_min,
                    codigo=codigo,
                ):
                    old = pe_by_product.get(int(product_id))

                    if old:
                        if int(old["tipo_epp_id"]) != int(type_id):
                            raise RuntimeError(
                                f"ProductoEPP incompatible: {codigo}"
                            )
                        return old["id"]

                    peid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO productos_epp(
                                    producto_id,tipo_epp_id,talla,
                                    stock_minimo,activo
                                )
                                VALUES(
                                    :producto_id,:tipo_id,:talla,
                                    :stock_minimo,TRUE
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "producto_id": product_id,
                                "tipo_id": type_id,
                                "talla": talla,
                                "stock_minimo": stock_min,
                            },
                        ).scalar_one()
                    )
                    pe_by_product[int(product_id)] = {
                        "id": peid,
                        "producto_id": product_id,
                        "tipo_epp_id": type_id,
                    }
                    return peid

                peid, _ = ctx.ensure(
                    "PRODUCTO_EPP",
                    codigo,
                    "productos_epp",
                    payload,
                    create_pe,
                )
                product_epp_id_by_code[code] = peid

            # ---------- MATRICES ----------
            matrix_rows = conn.execute(
                sql("SELECT id,cargo_id,nombre,activo FROM matrices_epp")
            ).mappings().all()

            matrices_by_cargo = defaultdict(list)

            for m in matrix_rows:
                matrices_by_cargo[int(m["cargo_id"])].append(dict(m))

            matrix_id_by_cargo = {}

            for cargo_norm, cargo_name in sorted(cargos_by_norm.items()):
                cargo_id = cargo_id_by_norm[cargo_norm]
                matrix_name = f"Matriz EPP - {cargo_name}"
                payload = {
                    "cargo": cargo_name,
                    "nombre": matrix_name,
                }

                def create_matrix(
                    cargo_id=cargo_id,
                    matrix_name=matrix_name,
                ):
                    olds = matrices_by_cargo.get(int(cargo_id), [])

                    if len(olds) > 1:
                        raise RuntimeError(
                            f"Mas de una matriz para cargo_id={cargo_id}"
                        )

                    if olds:
                        return olds[0]["id"]

                    mid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO matrices_epp(
                                    cargo_id,nombre,vigencia_desde,
                                    vigencia_hasta,observacion,activo
                                )
                                VALUES(
                                    :cargo_id,:nombre,NULL,NULL,
                                    'Matriz importada desde MATRIZ DE EPPS.',
                                    TRUE
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "cargo_id": cargo_id,
                                "nombre": matrix_name,
                            },
                        ).scalar_one()
                    )
                    matrices_by_cargo[int(cargo_id)] = [{
                        "id": mid,
                        "cargo_id": cargo_id,
                        "nombre": matrix_name,
                        "activo": True,
                    }]
                    return mid

                mid, _ = ctx.ensure(
                    "MATRIZ_EPP",
                    cargo_norm,
                    "matrices_epp",
                    payload,
                    create_matrix,
                )
                matrix_id_by_cargo[cargo_norm] = mid

            md_rows = conn.execute(
                sql(
                    """
                    SELECT id,matriz_epp_id,tipo_epp_id
                    FROM matriz_epp_detalles
                    """
                )
            ).mappings().all()

            md_by_pair = {
                (int(r["matriz_epp_id"]), int(r["tipo_epp_id"])): dict(r)
                for r in md_rows
            }

            for (cargo_norm, type_key), rows in sorted(matrix_groups.items()):
                vidas = {
                    parse_vida(r)
                    for r in rows
                    if parse_vida(r) != (None, None)
                }

                if len(vidas) > 1:
                    raise RuntimeError(
                        f"Vidas incompatibles en {cargo_norm}/{type_key}"
                    )

                vida_valor = None
                vida_unidad = None

                if len(vidas) == 1:
                    vida_valor, vida_unidad = next(iter(vidas))

                cargo_name = cargos_by_norm[cargo_norm]
                tipo_name = type_display[type_key]
                matrix_id = matrix_id_by_cargo[cargo_norm]
                type_id = type_id_by_key[type_key]

                plan = {
                    "cargo": cargo_name,
                    "tipo": tipo_name,
                    "cantidad": 1,
                    "vida_util_valor": vida_valor,
                    "vida_util_unidad": vida_unidad,
                    "filas_fuente": [r["fila"] for r in rows],
                    "observacion": observacion_matriz(rows),
                }

                legacy = (
                    normalizar_texto(cargo_name)
                    + "|"
                    + canon(tipo_name)
                )

                def create_md(
                    matrix_id=matrix_id,
                    type_id=type_id,
                    vida_valor=vida_valor,
                    vida_unidad=vida_unidad,
                    observacion=plan["observacion"],
                ):
                    pair = (int(matrix_id), int(type_id))

                    if pair in md_by_pair:
                        return md_by_pair[pair]["id"]

                    mdid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO matriz_epp_detalles(
                                    matriz_epp_id,tipo_epp_id,
                                    cantidad_requerida,vida_util_valor,
                                    obligatorio,observacion,
                                    vida_util_unidad
                                )
                                VALUES(
                                    :matrix_id,:type_id,1,:valor,
                                    TRUE,:obs,:unidad
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "matrix_id": matrix_id,
                                "type_id": type_id,
                                "valor": vida_valor,
                                "unidad": vida_unidad,
                                "obs": observacion,
                            },
                        ).scalar_one()
                    )
                    md_by_pair[pair] = {"id": mdid}
                    return mdid

                ctx.ensure(
                    "MATRIZ_EPP_DETALLE",
                    legacy,
                    "matriz_epp_detalles",
                    plan,
                    create_md,
                )

            # ---------- LOTES + ENTRADAS ----------
            lote_rows = conn.execute(
                sql(
                    """
                    SELECT id,legacy_id,almacen_id,producto_id,
                           cantidad_inicial,cantidad_disponible,costo_unitario
                    FROM lotes
                    WHERE legacy_id IS NOT NULL
                    """
                )
            ).mappings().all()

            lote_by_legacy = {
                normalizar_texto(r["legacy_id"]): dict(r)
                for r in lote_rows
            }

            lote_id_by_legacy = {}

            for r in lotes:
                lid = texto(r.get("ID_LOTE"))
                lid_norm = normalizar_texto(lid)
                codigo = normalizar_texto(r.get("CODIGO"))
                source_product = master_by_code[codigo]
                almacen_code = almacen_para_categoria(
                    texto(source_product.get("CATEGORIA"))
                )
                almacen_id = int(
                    almacen_by_code[normalizar_texto(almacen_code)]["id"]
                )
                product_id = product_id_by_code[codigo]
                fecha = r.get("FECHA")
                ingreso = (
                    decimal(r.get("CANTIDAD_INGRESO"), Decimal("0"))
                    or Decimal("0")
                )
                saldo = (
                    decimal(r.get("SALDO_LOTE"), Decimal("0"))
                    or Decimal("0")
                )
                costo = (
                    decimal(r.get("COSTO_UNITARIO"), Decimal("0"))
                    or Decimal("0")
                )
                origen = normalizar_texto(r.get("PROVEEDOR"))

                if origen == "STOCK INICIAL":
                    tipo_mov = "APERTURA"
                    proveedor_id = None
                elif origen == "VALERO":
                    tipo_mov = "COMPRA"
                    proveedor_id = supplier_id_by_norm["VALERO"]
                elif origen == "DEVOLUCION":
                    tipo_mov = "DEVOLUCION"
                    proveedor_id = None
                else:
                    raise RuntimeError(f"Origen lote desconocido: {origen}")

                mov_payload = {
                    "lote": lid,
                    "codigo": texto(r.get("CODIGO")),
                    "origen": texto(r.get("PROVEEDOR")),
                    "fecha": str(fecha),
                }

                def create_mov_in(
                    tipo_mov=tipo_mov,
                    fecha=fecha,
                    almacen_id=almacen_id,
                    proveedor_id=proveedor_id,
                    lid=lid,
                    origen=origen,
                ):
                    return int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO movimientos(
                                    tipo,fecha,almacen_id,proyecto_id,
                                    proveedor_id,tipo_documento,
                                    numero_documento,observacion,
                                    estado,origen,usuario_legacy,
                                    fecha_registro_legacy,motivo,usuario_id
                                )
                                VALUES(
                                    :tipo,:fecha,:almacen,NULL,:proveedor,
                                    'LEGACY_EPP',:numero,:obs,
                                    'CONFIRMADO','LEGACY',
                                    NULL,NULL,NULL,NULL
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "tipo": tipo_mov,
                                "fecha": fecha,
                                "almacen": almacen_id,
                                "proveedor": proveedor_id,
                                "numero": lid,
                                "obs": f"Lote EPP importado. Origen: {origen}.",
                            },
                        ).scalar_one()
                    )

                mov_id, _ = ctx.ensure(
                    "MOVIMIENTO_LOTE",
                    lid,
                    "movimientos",
                    mov_payload,
                    create_mov_in,
                )

                det_payload = {
                    "lote": lid,
                    "codigo": texto(r.get("CODIGO")),
                    "cantidad": str(r.get("CANTIDAD_INGRESO")),
                    "costo": str(r.get("COSTO_UNITARIO")),
                }

                def create_det_in(
                    mov_id=mov_id,
                    product_id=product_id,
                    source_product=source_product,
                    ingreso=ingreso,
                    costo=costo,
                    lid=lid,
                ):
                    return int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO movimiento_detalles(
                                    movimiento_id,legacy_id,producto_id,
                                    cantidad,descripcion_snapshot,
                                    marca_snapshot,unidad_snapshot,
                                    costo_unitario,costo_total,
                                    metodo_valorizacion,id_lote_legacy,
                                    cantidad_neta_legacy,usuario_legacy,
                                    fecha_registro_legacy,observacion_legacy
                                )
                                VALUES(
                                    :mov,:legacy,:producto,:cantidad,
                                    :descripcion,NULL,:unidad,
                                    :cu,:ct,'LEGACY',:lote,:cantidad,
                                    NULL,NULL,
                                    'Entrada de lote importada desde EPP.'
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "mov": mov_id,
                                "legacy": f"EPP-LOTE:{lid}",
                                "producto": product_id,
                                "cantidad": q4(ingreso),
                                "descripcion": texto(
                                    source_product.get("DESCRIPCION")
                                ),
                                "unidad": texto(source_product.get("UNIDAD")),
                                "cu": q6(costo),
                                "ct": q4(ingreso * costo),
                                "lote": lid,
                            },
                        ).scalar_one()
                    )

                det_id, _ = ctx.ensure(
                    "DETALLE_LOTE",
                    lid,
                    "movimiento_detalles",
                    det_payload,
                    create_det_in,
                )

                lote_payload = {
                    k: str(r.get(k))
                    for k in (
                        "ID_LOTE", "FECHA", "CODIGO",
                        "CANTIDAD_INGRESO", "COSTO_UNITARIO",
                        "CANTIDAD_SALIDA", "SALDO_LOTE", "PROVEEDOR",
                    )
                }

                def create_lote(
                    lid=lid,
                    lid_norm=lid_norm,
                    almacen_id=almacen_id,
                    product_id=product_id,
                    det_id=det_id,
                    fecha=fecha,
                    tipo_mov=tipo_mov,
                    origen=origen,
                    ingreso=ingreso,
                    saldo=saldo,
                    costo=costo,
                ):
                    old = lote_by_legacy.get(lid_norm)

                    if old:
                        if (
                            int(old["almacen_id"]) != int(almacen_id)
                            or int(old["producto_id"]) != int(product_id)
                        ):
                            raise RuntimeError(
                                f"Colision de legacy_id de lote: {lid}"
                            )
                        return old["id"]

                    lote_id = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO lotes(
                                    legacy_id,almacen_id,producto_id,
                                    movimiento_detalle_origen_id,
                                    fecha_entrada,tipo_entrada,
                                    documento_legacy,referencia_legacy,
                                    cantidad_inicial,cantidad_disponible,
                                    costo_unitario
                                )
                                VALUES(
                                    :legacy,:almacen,:producto,:detalle,
                                    :fecha,:tipo,:documento,:referencia,
                                    :inicial,:disponible,:costo
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "legacy": lid,
                                "almacen": almacen_id,
                                "producto": product_id,
                                "detalle": det_id,
                                "fecha": fecha,
                                "tipo": tipo_mov,
                                "documento": lid,
                                "referencia": origen,
                                "inicial": q4(ingreso),
                                "disponible": q4(saldo),
                                "costo": q6(costo),
                            },
                        ).scalar_one()
                    )
                    lote_by_legacy[lid_norm] = {
                        "id": lote_id,
                        "legacy_id": lid,
                        "almacen_id": almacen_id,
                        "producto_id": product_id,
                    }
                    return lote_id

                lote_id, _ = ctx.ensure(
                    "LOTE",
                    lid,
                    "lotes",
                    lote_payload,
                    create_lote,
                )
                lote_id_by_legacy[lid_norm] = lote_id

            # ---------- STOCK FINAL ----------
            stock_rows = conn.execute(
                sql(
                    """
                    SELECT id,almacen_id,producto_id,cantidad,reservado
                    FROM stock_almacen
                    """
                )
            ).mappings().all()

            stock_by_pair = {
                (int(r["almacen_id"]), int(r["producto_id"])): dict(r)
                for r in stock_rows
            }

            for r in stock:
                codigo = normalizar_texto(r.get("CODIGO"))
                source_product = master_by_code[codigo]
                almacen_code = almacen_para_categoria(
                    texto(source_product.get("CATEGORIA"))
                )
                almacen_id = int(
                    almacen_by_code[normalizar_texto(almacen_code)]["id"]
                )
                product_id = product_id_by_code[codigo]
                cantidad = (
                    decimal(r.get("STOCK_ACTUAL"), Decimal("0"))
                    or Decimal("0")
                )

                payload = {
                    "codigo": texto(r.get("CODIGO")),
                    "cantidad": str(r.get("STOCK_ACTUAL")),
                    "valor": str(r.get("VALOR_STOCK")),
                }

                def create_stock(
                    almacen_id=almacen_id,
                    product_id=product_id,
                    cantidad=cantidad,
                ):
                    pair = (int(almacen_id), int(product_id))
                    old = stock_by_pair.get(pair)

                    if old:
                        old_qty = Decimal(str(old["cantidad"]))

                        if old_qty not in (Decimal("0"), cantidad):
                            raise RuntimeError(
                                "Stock preexistente incompatible "
                                f"almacen={almacen_id} producto={product_id}"
                            )

                        if old_qty == Decimal("0") and cantidad != 0:
                            conn.execute(
                                sql(
                                    """
                                    UPDATE stock_almacen
                                    SET cantidad=:cantidad,
                                        reservado=0,
                                        actualizado_en=now()
                                    WHERE id=:id
                                    """
                                ),
                                {
                                    "cantidad": q4(cantidad),
                                    "id": old["id"],
                                },
                            )

                        return old["id"]

                    sid = int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO stock_almacen(
                                    almacen_id,producto_id,cantidad,reservado
                                )
                                VALUES(:almacen,:producto,:cantidad,0)
                                RETURNING id
                                """
                            ),
                            {
                                "almacen": almacen_id,
                                "producto": product_id,
                                "cantidad": q4(cantidad),
                            },
                        ).scalar_one()
                    )
                    stock_by_pair[pair] = {"id": sid, "cantidad": cantidad}
                    return sid

                ctx.ensure(
                    "STOCK",
                    texto(r.get("CODIGO")),
                    "stock_almacen",
                    payload,
                    create_stock,
                )

            # ---------- SALIDAS ----------
            epp_entregas = 0

            for r in historicas_validas + base_actual:
                eid = texto(r.get("ID_ENTREGA"))
                eid_norm = normalizar_texto(eid)
                codigo = normalizar_texto(r.get("CODIGO"))
                source_product = master_by_code[codigo]
                product_id = product_id_by_code[codigo]
                almacen_code = almacen_para_categoria(
                    texto(source_product.get("CATEGORIA"))
                )
                almacen_id = int(
                    almacen_by_code[normalizar_texto(almacen_code)]["id"]
                )
                actual = eid_norm in fifo_ids
                fecha = r.get("FECHA")
                cantidad = (
                    decimal(r.get("CANTIDAD"), Decimal("0"))
                    or Decimal("0")
                )
                proyecto_norm = normalizar_texto(r.get("PROYECTO"))
                proyecto_id = (
                    project_id_by_norm.get(proyecto_norm)
                    if proyecto_norm
                    else None
                )

                if proyecto_norm and proyecto_id is None:
                    raise RuntimeError(
                        f"Proyecto no resuelto: {texto(r.get('PROYECTO'))}"
                    )

                fifo_rows = []

                if actual:
                    key = (eid_norm, codigo)
                    fifo_rows = fifo_by_key[key]

                    if len(fifo_rows) != 1:
                        raise RuntimeError(
                            f"FIFO no unitario para {eid}/{codigo}"
                        )

                    fifo_row = fifo_rows[0]
                    costo_unitario = (
                        decimal(
                            fifo_row.get("COSTO_UNITARIO"),
                            Decimal("0"),
                        )
                        or Decimal("0")
                    )
                    costo_total = (
                        decimal(
                            fifo_row.get("COSTO_TOTAL"),
                            Decimal("0"),
                        )
                        or Decimal("0")
                    )
                    tipo_mov = "ENTREGA"
                    metodo = "FIFO"
                    lote_legacy = texto(fifo_row.get("ID_LOTE"))
                else:
                    costo_total = decimal(r.get("COSTO_TOTAL"), None)
                    costo_unitario = (
                        costo_total / cantidad
                        if costo_total is not None and cantidad > 0
                        else None
                    )
                    tipo_mov = "HISTORICO_EPP"
                    metodo = "LEGACY"
                    lote_legacy = None

                mov_payload = {
                    "id_entrega": eid,
                    "codigo": texto(r.get("CODIGO")),
                    "fecha": str(fecha),
                    "cantidad": str(r.get("CANTIDAD")),
                    "costo_total": str(r.get("COSTO_TOTAL")),
                    "trabajador": texto(r.get("NOMBRE")),
                    "proyecto": texto(r.get("PROYECTO")),
                    "almacen": almacen_code,
                    "actual_fifo": actual,
                }

                def create_mov_out(
                    tipo_mov=tipo_mov,
                    fecha=fecha,
                    almacen_id=almacen_id,
                    proyecto_id=proyecto_id,
                    eid=eid,
                    actual=actual,
                ):
                    return int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO movimientos(
                                    tipo,fecha,almacen_id,proyecto_id,
                                    proveedor_id,tipo_documento,
                                    numero_documento,observacion,
                                    estado,origen,usuario_legacy,
                                    fecha_registro_legacy,motivo,usuario_id
                                )
                                VALUES(
                                    :tipo,:fecha,:almacen,:proyecto,
                                    NULL,'LEGACY_EPP',:numero,:obs,
                                    'CONFIRMADO','LEGACY',
                                    NULL,NULL,NULL,NULL
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "tipo": tipo_mov,
                                "fecha": fecha,
                                "almacen": almacen_id,
                                "proyecto": proyecto_id,
                                "numero": eid,
                                "obs": (
                                    "Salida vigente importada con FIFO."
                                    if actual
                                    else (
                                        "Registro historico EPP/HSE; "
                                        "sin impacto sobre stock actual."
                                    )
                                ),
                            },
                        ).scalar_one()
                    )

                mov_id, _ = ctx.ensure(
                    "MOVIMIENTO_SALIDA",
                    eid,
                    "movimientos",
                    mov_payload,
                    create_mov_out,
                )

                det_payload = {
                    "id_entrega": eid,
                    "codigo": texto(r.get("CODIGO")),
                    "cantidad": str(r.get("CANTIDAD")),
                    "actual_fifo": actual,
                }

                def create_det_out(
                    mov_id=mov_id,
                    product_id=product_id,
                    source_product=source_product,
                    cantidad=cantidad,
                    costo_unitario=costo_unitario,
                    costo_total=costo_total,
                    metodo=metodo,
                    eid=eid,
                    lote_legacy=lote_legacy,
                    actual=actual,
                ):
                    return int(
                        conn.execute(
                            sql(
                                """
                                INSERT INTO movimiento_detalles(
                                    movimiento_id,legacy_id,producto_id,
                                    cantidad,descripcion_snapshot,
                                    marca_snapshot,unidad_snapshot,
                                    costo_unitario,costo_total,
                                    metodo_valorizacion,id_lote_legacy,
                                    cantidad_neta_legacy,usuario_legacy,
                                    fecha_registro_legacy,observacion_legacy
                                )
                                VALUES(
                                    :mov,:legacy,:producto,:cantidad,
                                    :descripcion,NULL,:unidad,:cu,:ct,
                                    :metodo,:lote,:cantidad,
                                    NULL,NULL,:obs
                                )
                                RETURNING id
                                """
                            ),
                            {
                                "mov": mov_id,
                                "legacy": eid,
                                "producto": product_id,
                                "cantidad": q4(cantidad),
                                "descripcion": texto(
                                    source_product.get("DESCRIPCION")
                                ),
                                "unidad": texto(source_product.get("UNIDAD")),
                                "cu": (
                                    q6(costo_unitario)
                                    if costo_unitario is not None
                                    else None
                                ),
                                "ct": (
                                    q4(costo_total)
                                    if costo_total is not None
                                    else None
                                ),
                                "metodo": metodo,
                                "lote": lote_legacy,
                                "obs": (
                                    "Salida vigente con trazabilidad FIFO."
                                    if actual
                                    else "Historico informativo; no reconsume stock."
                                ),
                            },
                        ).scalar_one()
                    )

                det_id, _ = ctx.ensure(
                    "DETALLE_SALIDA",
                    eid,
                    "movimiento_detalles",
                    det_payload,
                    create_det_out,
                )

                if actual:
                    fr = fifo_rows[0]
                    fifo_legacy = (
                        f"{texto(fr.get('ID_ENTREGA'))}|"
                        f"{texto(fr.get('ID_LOTE'))}|"
                        f"{fr['_excel_row']}"
                    )
                    lote_id = lote_id_by_legacy[
                        normalizar_texto(fr.get("ID_LOTE"))
                    ]
                    fqty = decimal(fr.get("CANTIDAD"), Decimal("0")) or Decimal("0")
                    fcu = decimal(fr.get("COSTO_UNITARIO"), Decimal("0")) or Decimal("0")
                    fct = decimal(fr.get("COSTO_TOTAL"), Decimal("0")) or Decimal("0")

                    fifo_payload = {
                        k: str(fr.get(k))
                        for k in (
                            "ID_ENTREGA", "ID_LOTE", "FECHA",
                            "CODIGO", "CANTIDAD",
                            "COSTO_UNITARIO", "COSTO_TOTAL",
                        )
                    }

                    def create_fifo(
                        fifo_legacy=fifo_legacy,
                        det_id=det_id,
                        lote_id=lote_id,
                        fqty=fqty,
                        fcu=fcu,
                        fct=fct,
                    ):
                        return int(
                            conn.execute(
                                sql(
                                    """
                                    INSERT INTO consumos_fifo(
                                        legacy_id,movimiento_detalle_id,
                                        lote_id,cantidad_consumida,
                                        costo_unitario_real,
                                        costo_total_real,metodo
                                    )
                                    VALUES(
                                        :legacy,:detalle,:lote,
                                        :cantidad,:cu,:ct,'FIFO'
                                    )
                                    RETURNING id
                                    """
                                ),
                                {
                                    "legacy": fifo_legacy,
                                    "detalle": det_id,
                                    "lote": lote_id,
                                    "cantidad": q4(fqty),
                                    "cu": q6(fcu),
                                    "ct": q4(fct),
                                },
                            ).scalar_one()
                        )

                    ctx.ensure(
                        "CONSUMO_FIFO",
                        fifo_legacy,
                        "consumos_fifo",
                        fifo_payload,
                        create_fifo,
                    )

                if (
                    almacen_code == "HSE-EPP"
                    and not es_pseudo_destinatario(texto(r.get("NOMBRE")))
                ):
                    epp_entregas += 1
                    worker_norm = normalizar_texto(r.get("NOMBRE"))
                    worker_id = worker_id_by_norm.get(worker_norm)

                    if worker_id is None:
                        raise RuntimeError(
                            f"Trabajador no resuelto: {texto(r.get('NOMBRE'))}"
                        )

                    entrega_payload = {
                        "id_entrega": eid,
                        "trabajador": texto(r.get("NOMBRE")),
                        "actual_fifo": actual,
                    }

                    def create_entrega(
                        mov_id=mov_id,
                        worker_id=worker_id,
                        actual=actual,
                    ):
                        return int(
                            conn.execute(
                                sql(
                                    """
                                    INSERT INTO entregas_epp(
                                        movimiento_id,trabajador_id,
                                        cargo_id,matriz_epp_id,observacion
                                    )
                                    VALUES(
                                        :mov,:trabajador,NULL,NULL,:obs
                                    )
                                    RETURNING id
                                    """
                                ),
                                {
                                    "mov": mov_id,
                                    "trabajador": worker_id,
                                    "obs": (
                                        "Entrega EPP vigente migrada desde Excel."
                                        if actual
                                        else "Entrega EPP historica migrada desde Excel."
                                    ),
                                },
                            ).scalar_one()
                        )

                    entrega_id, _ = ctx.ensure(
                        "ENTREGA_EPP",
                        eid,
                        "entregas_epp",
                        entrega_payload,
                        create_entrega,
                    )

                    peid = product_epp_id_by_code[codigo]
                    vida_valor = None
                    vida_unidad = None

                    if actual:
                        vida_valor, vida_unidad = general_life.get(
                            canon(product_type_by_code[codigo]),
                            (None, None),
                        )

                    entrega_det_payload = {
                        "id_entrega": eid,
                        "codigo": texto(r.get("CODIGO")),
                        "motivo": "OTRO",
                        "actual_fifo": actual,
                    }

                    def create_entrega_det(
                        entrega_id=entrega_id,
                        det_id=det_id,
                        peid=peid,
                        vida_valor=vida_valor,
                        vida_unidad=vida_unidad,
                        actual=actual,
                    ):
                        return int(
                            conn.execute(
                                sql(
                                    """
                                    INSERT INTO entregas_epp_detalles(
                                        entrega_epp_id,movimiento_detalle_id,
                                        producto_epp_id,matriz_epp_detalle_id,
                                        motivo_entrega,justificacion,
                                        vida_util_valor_aplicada,
                                        vida_util_unidad_aplicada
                                    )
                                    VALUES(
                                        :entrega,:detalle,:producto_epp,
                                        NULL,'OTRO',:justificacion,
                                        :valor,:unidad
                                    )
                                    RETURNING id
                                    """
                                ),
                                {
                                    "entrega": entrega_id,
                                    "detalle": det_id,
                                    "producto_epp": peid,
                                    "justificacion": (
                                        "Migracion de entrega EPP vigente; "
                                        "la fuente no registra motivo."
                                        if actual
                                        else (
                                            "Migracion de entrega EPP historica; "
                                            "la fuente no registra motivo."
                                        )
                                    ),
                                    "valor": vida_valor,
                                    "unidad": vida_unidad,
                                },
                            ).scalar_one()
                        )

                    ctx.ensure(
                        "ENTREGA_EPP_DETALLE",
                        eid,
                        "entregas_epp_detalles",
                        entrega_det_payload,
                        create_entrega_det,
                    )

            if epp_entregas != 3797:
                raise RuntimeError(
                    f"Entregas EPP planificadas={epp_entregas} != 3797"
                )

            # ---------- INCIDENCIAS ----------
            incidencias_run = 0

            for r in invalidas_historicas:
                legacy = texto(r.get("ID_ENTREGA")) or f"FILA-{r['_excel_row']}"

                payload = {
                    "fila": r["_excel_row"],
                    "id_entrega": texto(r.get("ID_ENTREGA")),
                    "nombre": texto(r.get("NOMBRE")),
                    "proyecto": texto(r.get("PROYECTO")),
                    "codigo": texto(r.get("CODIGO")),
                    "epp": texto(r.get("EPP")),
                    "fecha": str(r.get("FECHA")),
                }

                old, h = ctx.validar_ref_incidencia(
                    "INCIDENCIA_HISTORICA",
                    legacy,
                    payload,
                )

                iid = int(
                    conn.execute(
                        sql(
                            """
                            INSERT INTO importacion_incidencias(
                                importacion_id,fuente,entidad,
                                legacy_id,tipo,detalle,resuelta,resolucion
                            )
                            VALUES(
                                :imp,'EPP','ENTREGA_HISTORICA',
                                :legacy,'PRODUCTO_NO_ENLAZABLE',
                                :detalle,FALSE,NULL
                            )
                            RETURNING id
                            """
                        ),
                        {
                            "imp": importacion_id,
                            "legacy": legacy,
                            "detalle": json.dumps(
                                payload,
                                ensure_ascii=False,
                                sort_keys=True,
                                default=str,
                            ),
                        },
                    ).scalar_one()
                )

                incidencias_run += 1

                ctx.registrar_o_actualizar_ref_incidencia(
                    "INCIDENCIA_HISTORICA",
                    legacy,
                    iid,
                    h,
                    old,
                )

            for r in anulaciones:
                legacy = texto(r.get("ID_ENTREGA")) or (
                    f"ANULACION-FILA-{r['_excel_row']}"
                )

                payload = {
                    k: str(r.get(k))
                    for k in (
                        "FECHA_ANULACION", "ID_ENTREGA",
                        "TRABAJADOR", "PROYECTO", "CODIGO",
                        "FECHA_ENTREGA", "CANTIDAD_ORIGINAL",
                        "CANTIDAD_DEVUELTA", "COSTO_ORIGINAL", "MOTIVO",
                    )
                }

                old, h = ctx.validar_ref_incidencia(
                    "ANULACION_LEGACY",
                    legacy,
                    payload,
                )

                iid = int(
                    conn.execute(
                        sql(
                            """
                            INSERT INTO importacion_incidencias(
                                importacion_id,fuente,entidad,
                                legacy_id,tipo,detalle,resuelta,resolucion
                            )
                            VALUES(
                                :imp,'EPP','ANULACION_LEGACY',
                                :legacy,'ANULACION_LEGACY',
                                :detalle,FALSE,NULL
                            )
                            RETURNING id
                            """
                        ),
                        {
                            "imp": importacion_id,
                            "legacy": legacy,
                            "detalle": json.dumps(
                                payload,
                                ensure_ascii=False,
                                sort_keys=True,
                                default=str,
                            ),
                        },
                    ).scalar_one()
                )

                incidencias_run += 1

                ctx.registrar_o_actualizar_ref_incidencia(
                    "ANULACION_LEGACY",
                    legacy,
                    iid,
                    h,
                    old,
                )

            if incidencias_run != 10:
                raise RuntimeError(
                    f"Incidencias run={incidencias_run} != 10"
                )

            # =================================================
            # VERIFICACION PRE-COMMIT
            # =================================================
            refs_epp = int(
                conn.execute(
                    sql(
                        """
                        SELECT COUNT(*)
                        FROM importacion_referencias
                        WHERE fuente='EPP'
                        """
                    )
                ).scalar_one()
            )

            if refs_epp != 20583:
                raise RuntimeError(
                    f"Referencias EPP={refs_epp} != 20583"
                )

            expected_counts = {
                "trabajadores": 216,
                "cargos": 4,
                "tipos_epp": 34,
                "productos_epp": 72,
                "matrices_epp": 4,
                "matriz_epp_detalles": 41,
                "entregas_epp": 3797,
                "entregas_epp_detalles": 3797,
            }

            for table, expected in expected_counts.items():
                actual = int(
                    conn.execute(
                        sql(f'SELECT COUNT(*) FROM "{table}"')
                    ).scalar_one()
                )
                if actual != expected:
                    raise RuntimeError(
                        f"{table}={actual} != {expected}"
                    )

            hse_ids = [
                int(
                    almacen_by_code[normalizar_texto(code)]["id"]
                )
                for code in ALMACENES_HSE
            ]

            lotes_hse = int(
                conn.execute(
                    sql(
                        """
                        SELECT COUNT(*)
                        FROM lotes
                        WHERE almacen_id = ANY(:ids)
                        """
                    ),
                    {"ids": hse_ids},
                ).scalar_one()
            )

            fifo_hse = int(
                conn.execute(
                    sql(
                        """
                        SELECT COUNT(*)
                        FROM consumos_fifo cf
                        JOIN lotes l ON l.id=cf.lote_id
                        WHERE l.almacen_id = ANY(:ids)
                        """
                    ),
                    {"ids": hse_ids},
                ).scalar_one()
            )

            stock_hse = Decimal(
                str(
                    conn.execute(
                        sql(
                            """
                            SELECT COALESCE(SUM(cantidad),0)
                            FROM stock_almacen
                            WHERE almacen_id = ANY(:ids)
                            """
                        ),
                        {"ids": hse_ids},
                    ).scalar_one()
                )
            )

            valor_hse = Decimal(
                str(
                    conn.execute(
                        sql(
                            """
                            SELECT COALESCE(
                                SUM(cantidad_disponible*costo_unitario),0
                            )
                            FROM lotes
                            WHERE almacen_id = ANY(:ids)
                            """
                        ),
                        {"ids": hse_ids},
                    ).scalar_one()
                )
            ).quantize(Decimal("0.01"))

            mov_hse = int(
                conn.execute(
                    sql(
                        """
                        SELECT COUNT(*)
                        FROM movimientos
                        WHERE almacen_id = ANY(:ids)
                          AND origen='LEGACY'
                        """
                    ),
                    {"ids": hse_ids},
                ).scalar_one()
            )

            det_hse = int(
                conn.execute(
                    sql(
                        """
                        SELECT COUNT(*)
                        FROM movimiento_detalles md
                        JOIN movimientos m ON m.id=md.movimiento_id
                        WHERE m.almacen_id = ANY(:ids)
                          AND m.origen='LEGACY'
                        """
                    ),
                    {"ids": hse_ids},
                ).scalar_one()
            )

            if lotes_hse != 68:
                raise RuntimeError(f"Lotes HSE={lotes_hse} != 68")
            if fifo_hse != 61:
                raise RuntimeError(f"FIFO HSE={fifo_hse} != 61")
            if stock_hse != Decimal("1175"):
                raise RuntimeError(f"Stock HSE={stock_hse} != 1175")
            if valor_hse != Decimal("3729.39"):
                raise RuntimeError(f"Valor HSE={valor_hse} != 3729.39")
            if mov_hse != 6083:
                raise RuntimeError(f"Movimientos HSE={mov_hse} != 6083")
            if det_hse != 6083:
                raise RuntimeError(f"Detalles HSE={det_hse} != 6083")

            if ctx.nuevas + ctx.existentes != 20583:
                raise RuntimeError(
                    "Conteo idempotencia inconsistente: "
                    f"{ctx.nuevas}+{ctx.existentes}"
                )

            detalle_final = json.dumps(
                {
                    "sha256": sha,
                    "referencias": 20583,
                    "nuevas": ctx.nuevas,
                    "existentes": ctx.existentes,
                    "incidencias": 10,
                    "stock": "1175",
                    "valor": "3729.39",
                    "trabajadores": 216,
                    "productos_epp": 72,
                    "tipos_epp": 34,
                    "matrices": 4,
                    "matriz_detalles": 41,
                    "entregas_epp": 3797,
                    "lotes_hse": 68,
                    "fifo_hse": 61,
                    "movimientos_hse": 6083,
                },
                ensure_ascii=False,
                sort_keys=True,
            )

            conn.execute(
                sql(
                    """
                    UPDATE importaciones_archivo
                    SET estado='CON_INCIDENCIAS',
                        registros_leidos=20583,
                        registros_nuevos=:nuevas,
                        registros_existentes=:existentes,
                        registros_actualizados=0,
                        total_incidencias=10,
                        finalizado_en=now(),
                        detalle=:detalle
                    WHERE id=:id
                    """
                ),
                {
                    "nuevas": ctx.nuevas,
                    "existentes": ctx.existentes,
                    "detalle": detalle_final,
                    "id": importacion_id,
                },
            )

            print()
            print("=" * 78)
            print("VERIFICACION PRE-COMMIT: OK")
            print("=" * 78)
            print("Referencias:", refs_epp)
            print("Nuevas:", ctx.nuevas)
            print("Existentes:", ctx.existentes)
            print("Incidencias:", incidencias_run)
            print("Trabajadores: 216")
            print("Productos EPP: 72")
            print("Tipos EPP: 34")
            print("Matrices: 4")
            print("Detalles matriz: 41")
            print("Entregas EPP: 3797")
            print("Lotes HSE:", lotes_hse)
            print("FIFO HSE:", fifo_hse)
            print("Movimientos HSE:", mov_hse)
            print("Stock HSE:", stock_hse)
            print("Valor HSE:", valor_hse)

        print()
        print("=" * 78)
        print("COMMIT REALIZADO EN TEST")
        print("=" * 78)
        print("Importacion EPP ID:", importacion_id)
        print("Estado: CON_INCIDENCIAS")
        print("=" * 78)

    except Exception as exc:
        marcar_fallida(engine, importacion_id, exc)

        print()
        print("=" * 78)
        print("ROLLBACK DE DATOS EPP")
        print("=" * 78)
        print("Importacion EPP ID:", importacion_id)
        print(f"ERROR: {type(exc).__name__}: {exc}")
        print("La transaccion de negocio fue revertida.")
        print("El registro de importacion quedo FALLIDA.")
        print("=" * 78)

        raise


if __name__ == "__main__":
    main()
