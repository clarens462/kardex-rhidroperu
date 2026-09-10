from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent

for ruta in (ROOT, SCRIPTS):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))

from preflight_epp import (  # noqa: E402
    EXPECTED_SHA256,
    XLSMReader,
    decimal,
    matriz_requisitos,
    normalizar_texto,
    texto,
)


EXPECTED = {
    "productos": 104,
    "trabajadores_master": 66,
    "proyectos_master": 26,
    "proveedores_master": 2,
    "base": 6024,
    "fifo": 61,
    "lotes": 68,
    "stock": 104,
    "anulaciones": 1,
    "matriz_fuente": 57,
}

ALMACEN_GENERAL = "HSE-GEN"
ALMACEN_EPP = "HSE-EPP"
ALMACEN_BOT = "HSE-BOT"

CATEGORIAS_GENERALES = {
    "AGUA",
    "CARTEL",
    "BLOQUEADOR",
}

PSEUDO_DESTINATARIOS = (
    "OFICINA ",
    "ALMACEN ",
    "ALMACÉN ",
)


@dataclass(frozen=True)
class RefPlan:
    entidad: str
    legacy_id: str
    tabla_destino: str
    hash_datos: str


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def hash_payload(payload: Any) -> str:
    bruto = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")

    return hashlib.sha256(bruto).hexdigest()


def slug(valor: str) -> str:
    t = unicodedata.normalize("NFKD", valor or "")
    t = "".join(
        c for c in t
        if not unicodedata.combining(c)
    )
    t = t.upper()
    t = "".join(
        c if c.isalnum() else " "
        for c in t
    )
    return " ".join(t.split())


def canon(valor: str) -> str:
    return slug(valor)


def es_pseudo_destinatario(nombre: str) -> bool:
    n = normalizar_texto(nombre)
    if not n:
        return True

    return any(
        patron in n
        for patron in PSEUDO_DESTINATARIOS
    )


def almacen_para_categoria(categoria: str) -> str:
    cat = normalizar_texto(categoria)

    if cat == "BOTIQUIN":
        return ALMACEN_BOT

    if cat in CATEGORIAS_GENERALES:
        return ALMACEN_GENERAL

    return ALMACEN_EPP


def es_producto_epp(categoria: str) -> bool:
    return (
        almacen_para_categoria(categoria)
        == ALMACEN_EPP
    )


def tipo_epp_producto(row: dict) -> str:
    """
    Mapeo explícito y determinístico del catálogo legado a TipoEPP.

    No usa similitud difusa.
    """
    categoria = normalizar_texto(
        row.get("CATEGORIA")
    )
    descripcion = normalizar_texto(
        row.get("DESCRIPCION")
    )

    directos = {
        "BARBIQUEJO": "BARBIQUEJO",
        "BOTAS": "BOTIN",
        "BOTAS DE JEBE": "BOTAS DE JEBE",
        "CAMISA": "CAMISA/BLUSA",
        "CARETA FACIAL": "CARETA",
        "CASCO": "CASCO",
        "CHALECO": "CHALECO",
        "CINTURON PORTA HERRAMIENTAS": (
            "CINTURON PORTA HERRAMIENTAS"
        ),
        "CLIP PARA CARETA": "CLIP PARA CARETA",
        "CORTAVIENTO": "CORTAVIENTO",
        "CUBRE BOTAS": "CUBRE BOTAS",
        "ESCARPINES": "ESCARPIN DE CUERO",
        "FILTRO": "FILTRO",
        "LENTES": "LENTES",
        "MANDIL DE CUERO": "MANDIL DE CUERO",
        "MANGA DE CUERO": "MANGA DE CUERO",
        "OREJERA": "OREJERAS",
        "PANTALON": "PANTALON",
        "POLO": "POLO",
        "RESPIRADOR": "RESPIRADOR",
        "RODILLERAS": "RODILLERAS",
        "TAFILETE": "TAFILETE",
        "TAPONES": "TAPONES AUDITIVOS",
        "TRAJE TIBET": "TRAJE TIBET",
    }

    if categoria in directos:
        return directos[categoria]

    if categoria == "EQUIPO ALTURA":
        if "ARNES" in descripcion:
            return "ARNES"
        if "BLOQUE" in descripcion:
            return "BLOQUE RETRACTIL"
        return "EQUIPO ALTURA"

    if categoria == "GUANTES":
        if "BADANA" in descripcion:
            return "GUANTES DE BADANA"
        if "HILO" in descripcion:
            return "GUANTES DE HILO"
        if "CUT5" in descripcion:
            return "GUANTES CUT5"
        if "JEBE" in descripcion:
            return "GUANTES DE JEBE"
        if "CUERO" in descripcion:
            # No asumimos que "cuero rojo" sea necesariamente
            # "para soldar"; se conserva como tipo separado.
            return "GUANTES DE CUERO"
        return "GUANTES"

    raise ValueError(
        "Categoria EPP sin mapeo explícito: "
        f"{categoria!r} / {descripcion!r}"
    )


def codigo_tipo_epp(nombre: str) -> str:
    """
    Código estable <= 30 caracteres.
    """
    base = "".join(
        c for c in canon(nombre)
        if c.isalnum()
    )

    digest = hashlib.sha1(
        canon(nombre).encode("utf-8")
    ).hexdigest()[:6].upper()

    prefijo = base[:18] or "TIPO"

    return f"EPP-{prefijo}-{digest}"[:30]


def parse_vida(row: dict):
    valor = row.get("vida_valor")
    unidad = row.get("vida_unidad")

    if valor is None or unidad is None:
        return None, None

    return int(valor), str(unidad)


def vida_general_por_tipo(
    matriz: list[dict],
):
    valores = defaultdict(set)

    for row in matriz:
        tipo = canon(
            texto(row.get("epp"))
        )
        valor, unidad = parse_vida(row)

        if valor is not None and unidad:
            valores[tipo].add(
                (valor, unidad)
            )

    resultado = {}

    for tipo, opciones in valores.items():
        if len(opciones) == 1:
            resultado[tipo] = next(
                iter(opciones)
            )
        else:
            resultado[tipo] = (
                None,
                None,
            )

    return resultado


def observacion_matriz(rows: list[dict]) -> str:
    partes = []

    for r in rows:
        campos = [
            f"fila={r['fila']}",
            f"factor={texto(r.get('factor')) or '-'}",
            f"riesgo={texto(r.get('riesgo')) or '-'}",
            f"uso={texto(r.get('uso')) or '-'}",
            (
                "especificaciones="
                f"{texto(r.get('especificaciones')) or '-'}"
            ),
            f"norma={texto(r.get('norma')) or '-'}",
            f"vida={texto(r.get('vida')) or '-'}",
        ]

        partes.append(
            "[" + "; ".join(campos) + "]"
        )

    return "\n".join(partes)


def main():
    parser = argparse.ArgumentParser(
        description=(
            "15.8.5.5C - Importador EPP. "
            "Esta versión ejecuta el plan completo en DRY-RUN."
        )
    )

    parser.add_argument(
        "--file",
        required=True,
    )
    parser.add_argument(
        "--expected-sha256",
        default=EXPECTED_SHA256,
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
    )
    parser.add_argument(
        "--report",
        default="importar_epp_dry_run.txt",
    )

    args = parser.parse_args()

    if args.apply:
        raise SystemExit(
            "APPLY TODAVIA BLOQUEADO: primero debe aprobarse "
            "este dry-run del importador. No se modificó PostgreSQL."
        )

    if not args.dry_run:
        raise SystemExit(
            "Use --dry-run. La escritura todavía está bloqueada."
        )

    archivo = Path(
        args.file
    ).resolve()

    if not archivo.exists():
        raise SystemExit(
            f"NO EXISTE: {archivo}"
        )

    sha = sha256_archivo(
        archivo
    )

    if (
        args.expected_sha256
        and sha.lower()
        != args.expected_sha256.lower()
    ):
        raise SystemExit(
            "ABORTADO: SHA256 distinto al archivo aprobado.\n"
            f"Esperado: {args.expected_sha256}\n"
            f"Actual:   {sha}"
        )

    from sqlalchemy import inspect, text as sql_text
    from app.database.connection import engine

    if (
        engine.url.database
        != "kardex_rhidroperu_test"
    ):
        raise SystemExit(
            "ABORTADO: el dry-run solo puede ejecutarse "
            "contra kardex_rhidroperu_test.\n"
            f"BASE ACTUAL: {engine.url.database}"
        )

    inspector = inspect(
        engine
    )

    tablas_requeridas = {
        "proyectos",
        "proveedores",
        "productos",
        "almacenes",
        "movimientos",
        "movimiento_detalles",
        "lotes",
        "consumos_fifo",
        "stock_almacen",
        "cargos",
        "trabajadores",
        "tipos_epp",
        "productos_epp",
        "matrices_epp",
        "matriz_epp_detalles",
        "entregas_epp",
        "entregas_epp_detalles",
        "importaciones_archivo",
        "importacion_referencias",
        "importacion_incidencias",
    }

    existentes = set(
        inspector.get_table_names()
    )

    faltantes = sorted(
        tablas_requeridas
        - existentes
    )

    if faltantes:
        raise SystemExit(
            "ABORTADO: faltan tablas destino: "
            + ", ".join(faltantes)
        )

    reader = XLSMReader(
        archivo
    )

    out_lines = []
    bloqueantes = []
    advertencias = []

    def out(msg=""):
        out_lines.append(
            str(msg)
        )

    try:
        # =====================================================
        # CARGA FUENTE
        # =====================================================
        maestros = reader.table_rows(
            "maestro_epp"
        )
        trabajadores_master = reader.table_rows(
            "maestro_trabajadores"
        )
        proyectos_master = reader.table_rows(
            "maestro_proyectos"
        )
        proveedores_master = reader.table_rows(
            "maestro_proveedores"
        )
        base = reader.table_rows(
            "base_de_datos"
        )
        fifo = reader.table_rows(
            "movimientos_fifo"
        )
        lotes = reader.table_rows(
            "compras_epp"
        )
        stock = reader.table_rows(
            "tblStockActual"
        )
        anulaciones = reader.table_rows(
            "tblAnulaciones"
        )
        matriz = matriz_requisitos(
            reader
        )

        fuente_counts = {
            "productos": len(maestros),
            "trabajadores_master": len(
                trabajadores_master
            ),
            "proyectos_master": len(
                proyectos_master
            ),
            "proveedores_master": len(
                proveedores_master
            ),
            "base": len(base),
            "fifo": len(fifo),
            "lotes": len(lotes),
            "stock": len(stock),
            "anulaciones": len(anulaciones),
            "matriz_fuente": len(matriz),
        }

        for clave, esperado in EXPECTED.items():
            actual = fuente_counts[
                clave
            ]

            if actual != esperado:
                bloqueantes.append(
                    f"Conteo fuente {clave}: "
                    f"esperado={esperado}, actual={actual}"
                )

        master_by_code = {
            normalizar_texto(
                r.get("CÓDIGO")
            ): r
            for r in maestros
            if texto(
                r.get("CÓDIGO")
            )
        }

        if len(master_by_code) != len(
            maestros
        ):
            bloqueantes.append(
                "El maestro EPP contiene códigos vacíos "
                "o duplicados."
            )

        # =====================================================
        # CLASIFICACIÓN DE PRODUCTOS
        # =====================================================
        productos_por_almacen = Counter()
        product_type_by_code = {}
        errores_tipo = []

        for row in maestros:
            codigo = normalizar_texto(
                row.get("CÓDIGO")
            )

            almacen = almacen_para_categoria(
                texto(
                    row.get("CATEGORIA")
                )
            )

            productos_por_almacen[
                almacen
            ] += 1

            if almacen == ALMACEN_EPP:
                try:
                    product_type_by_code[
                        codigo
                    ] = tipo_epp_producto(
                        row
                    )
                except ValueError as exc:
                    errores_tipo.append(
                        str(exc)
                    )

        if errores_tipo:
            bloqueantes.extend(
                errores_tipo
            )

        # =====================================================
        # FIFO / ACTUAL VS HISTORICO
        # =====================================================
        fifo_ids = {
            normalizar_texto(
                r.get("ID_ENTREGA")
            )
            for r in fifo
            if texto(
                r.get("ID_ENTREGA")
            )
        }

        anulados_ids = {
            normalizar_texto(
                r.get("ID_ENTREGA")
            )
            for r in anulaciones
            if texto(
                r.get("ID_ENTREGA")
            )
        }

        base_actual = [
            r for r in base
            if normalizar_texto(
                r.get("ID_ENTREGA")
            ) in fifo_ids
        ]

        base_historica = [
            r for r in base
            if (
                normalizar_texto(
                    r.get("ID_ENTREGA")
                ) not in fifo_ids
                and normalizar_texto(
                    r.get("ID_ENTREGA")
                ) not in anulados_ids
            )
        ]

        invalidas_historicas = [
            r for r in base_historica
            if (
                not texto(
                    r.get("CODIGO")
                )
                or normalizar_texto(
                    r.get("CODIGO")
                ) not in master_by_code
            )
        ]

        invalid_ids = {
            int(r["_excel_row"])
            for r in invalidas_historicas
        }

        historicas_validas = [
            r for r in base_historica
            if int(
                r["_excel_row"]
            ) not in invalid_ids
        ]

        actuales_invalidas = [
            r for r in base_actual
            if (
                not texto(
                    r.get("CODIGO")
                )
                or normalizar_texto(
                    r.get("CODIGO")
                ) not in master_by_code
            )
        ]

        if actuales_invalidas:
            bloqueantes.append(
                f"{len(actuales_invalidas)} filas actuales FIFO "
                "no tienen producto válido."
            )

        # =====================================================
        # RECONCILIAR FIFO OTRA VEZ
        # =====================================================
        base_qty = defaultdict(
            lambda: Decimal("0")
        )
        fifo_qty = defaultdict(
            lambda: Decimal("0")
        )
        fifo_cost = defaultdict(
            lambda: Decimal("0")
        )
        fifo_rows_by_delivery = defaultdict(
            list
        )

        for r in base_actual:
            key = (
                normalizar_texto(
                    r.get("ID_ENTREGA")
                ),
                normalizar_texto(
                    r.get("CODIGO")
                ),
            )

            base_qty[key] += (
                decimal(
                    r.get("CANTIDAD"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

        for r in fifo:
            key = (
                normalizar_texto(
                    r.get("ID_ENTREGA")
                ),
                normalizar_texto(
                    r.get("CODIGO")
                ),
            )

            qty = (
                decimal(
                    r.get("CANTIDAD"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

            cost = (
                decimal(
                    r.get("COSTO_TOTAL"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

            fifo_qty[
                key
            ] += qty

            fifo_cost[
                key
            ] += cost

            fifo_rows_by_delivery[
                key
            ].append(
                r
            )

        fifo_diff = [
            (
                key,
                base_qty.get(
                    key,
                    Decimal("0"),
                ),
                qty,
            )
            for key, qty in fifo_qty.items()
            if base_qty.get(
                key,
                Decimal("0"),
            ) != qty
        ]

        if fifo_diff:
            bloqueantes.append(
                f"{len(fifo_diff)} diferencias base/FIFO."
            )

        # =====================================================
        # LOTES / STOCK
        # =====================================================
        lote_by_raw_id = {
            normalizar_texto(
                r.get("ID_LOTE")
            ): r
            for r in lotes
            if texto(
                r.get("ID_LOTE")
            )
        }

        if len(
            lote_by_raw_id
        ) != len(
            lotes
        ):
            bloqueantes.append(
                "Hay IDs de lote vacíos o duplicados."
            )

        fifo_por_lote = defaultdict(
            lambda: Decimal("0")
        )

        for r in fifo:
            lid = normalizar_texto(
                r.get("ID_LOTE")
            )
            fifo_por_lote[
                lid
            ] += (
                decimal(
                    r.get("CANTIDAD"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

            if lid not in lote_by_raw_id:
                bloqueantes.append(
                    f"FIFO referencia lote inexistente: {lid}"
                )

        lote_diff = []

        for r in lotes:
            lid = normalizar_texto(
                r.get("ID_LOTE")
            )

            ingreso = (
                decimal(
                    r.get("CANTIDAD_INGRESO"),
                    Decimal("0"),
                )
                or Decimal("0")
            )
            salida = (
                decimal(
                    r.get("CANTIDAD_SALIDA"),
                    Decimal("0"),
                )
                or Decimal("0")
            )
            saldo = (
                decimal(
                    r.get("SALDO_LOTE"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

            if ingreso != salida + saldo:
                lote_diff.append(
                    f"{lid}: ingreso != salida + saldo"
                )

            if salida != fifo_por_lote.get(
                lid,
                Decimal("0"),
            ):
                lote_diff.append(
                    f"{lid}: salida != FIFO"
                )

        if lote_diff:
            bloqueantes.append(
                f"{len(lote_diff)} diferencias de lotes/FIFO."
            )

        stock_qty = defaultdict(
            lambda: Decimal("0")
        )
        stock_val = defaultdict(
            lambda: Decimal("0")
        )

        for r in stock:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )

            stock_qty[
                codigo
            ] += (
                decimal(
                    r.get("STOCK_ACTUAL"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

            stock_val[
                codigo
            ] += (
                decimal(
                    r.get("VALOR_STOCK"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

        lote_qty = defaultdict(
            lambda: Decimal("0")
        )
        lote_val = defaultdict(
            lambda: Decimal("0")
        )

        for r in lotes:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )

            saldo = (
                decimal(
                    r.get("SALDO_LOTE"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

            costo = (
                decimal(
                    r.get("COSTO_UNITARIO"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

            lote_qty[
                codigo
            ] += saldo

            lote_val[
                codigo
            ] += saldo * costo

        diferencias_stock = [
            codigo
            for codigo in set(
                stock_qty
            ) | set(
                lote_qty
            )
            if (
                stock_qty.get(
                    codigo,
                    Decimal("0"),
                )
                != lote_qty.get(
                    codigo,
                    Decimal("0"),
                )
                or stock_val.get(
                    codigo,
                    Decimal("0"),
                ).quantize(
                    Decimal("0.01")
                )
                != lote_val.get(
                    codigo,
                    Decimal("0"),
                ).quantize(
                    Decimal("0.01")
                )
            )
        ]

        if diferencias_stock:
            bloqueantes.append(
                f"{len(diferencias_stock)} productos "
                "no cuadran stock/lotes."
            )

        # =====================================================
        # TRABAJADORES
        # =====================================================
        current_worker_by_norm = {}

        for r in trabajadores_master:
            nombre = texto(
                r.get("NOMBRE")
            )

            if (
                not nombre
                or es_pseudo_destinatario(
                    nombre
                )
            ):
                continue

            current_worker_by_norm[
                normalizar_texto(
                    nombre
                )
            ] = nombre

        hist_worker_by_norm = {}

        for r in base:
            nombre = texto(
                r.get("NOMBRE")
            )

            if (
                not nombre
                or es_pseudo_destinatario(
                    nombre
                )
            ):
                continue

            hist_worker_by_norm.setdefault(
                normalizar_texto(
                    nombre
                ),
                nombre,
            )

        all_worker_norms = (
            set(
                current_worker_by_norm
            )
            | set(
                hist_worker_by_norm
            )
        )

        # =====================================================
        # PROYECTOS
        # =====================================================
        current_project_by_norm = {}

        for r in proyectos_master:
            nombre = texto(
                r.get("PROYECTO")
            )

            if not nombre:
                continue

            current_project_by_norm[
                normalizar_texto(
                    nombre
                )
            ] = nombre

        current_fifo_project_norms = {
            normalizar_texto(
                r.get("PROYECTO")
            )
            for r in base_actual
            if texto(
                r.get("PROYECTO")
            )
        }

        historical_project_by_norm = {}

        for r in base:
            nombre = texto(
                r.get("PROYECTO")
            )

            if not nombre:
                continue

            historical_project_by_norm.setdefault(
                normalizar_texto(
                    nombre
                ),
                nombre,
            )

        all_source_project_norms = (
            set(
                current_project_by_norm
            )
            | set(
                historical_project_by_norm
            )
        )

        # =====================================================
        # MATRIZ
        # =====================================================
        matrix_groups = defaultdict(
            list
        )

        for r in matriz:
            cargo = texto(
                r.get("cargo")
            )
            epp = texto(
                r.get("epp")
            )

            if not cargo or not epp:
                bloqueantes.append(
                    "Fila de matriz sin cargo o EPP: "
                    f"{r.get('fila')}"
                )
                continue

            key = (
                normalizar_texto(
                    cargo
                ),
                canon(
                    epp
                ),
            )

            matrix_groups[
                key
            ].append(
                r
            )

        matrix_conflicts = []

        for key, rows in matrix_groups.items():
            vidas = {
                parse_vida(
                    r
                )
                for r in rows
                if parse_vida(
                    r
                ) != (
                    None,
                    None,
                )
            }

            if len(
                vidas
            ) > 1:
                matrix_conflicts.append(
                    (
                        key,
                        vidas,
                    )
                )

        if matrix_conflicts:
            bloqueantes.append(
                f"{len(matrix_conflicts)} grupos cargo/tipo "
                "tienen vidas útiles incompatibles."
            )

        cargos_by_norm = {}

        for r in matriz:
            cargo = texto(
                r.get("cargo")
            )

            if cargo:
                cargos_by_norm[
                    normalizar_texto(
                        cargo
                    )
                ] = cargo

        matrix_type_names = {}

        for r in matriz:
            nombre = texto(
                r.get("epp")
            )

            if nombre:
                matrix_type_names[
                    canon(
                        nombre
                    )
                ] = nombre.strip()

        product_type_names = {
            canon(
                type_name
            ): type_name
            for type_name
            in product_type_by_code.values()
        }

        all_type_keys = (
            set(
                matrix_type_names
            )
            | set(
                product_type_names
            )
        )

        type_display = {}

        for key in all_type_keys:
            type_display[
                key
            ] = (
                matrix_type_names.get(
                    key
                )
                or product_type_names[
                    key
                ]
            )

        general_life = vida_general_por_tipo(
            matriz
        )

        matrix_types_without_product = sorted(
            (
                matrix_type_names[
                    key
                ]
                for key
                in set(
                    matrix_type_names
                )
                - set(
                    product_type_names
                )
            ),
            key=canon,
        )

        product_types_without_matrix = sorted(
            (
                product_type_names[
                    key
                ]
                for key
                in set(
                    product_type_names
                )
                - set(
                    matrix_type_names
                )
            ),
            key=canon,
        )

        # =====================================================
        # BD ACTUAL
        # =====================================================
        with engine.connect() as conn:
            almacenes_bd = conn.execute(
                sql_text(
                    """
                    SELECT id, codigo, nombre, activo
                    FROM almacenes
                    ORDER BY id
                    """
                )
            ).mappings().all()

            proyectos_bd = conn.execute(
                sql_text(
                    """
                    SELECT id, nombre, estado
                    FROM proyectos
                    ORDER BY id
                    """
                )
            ).mappings().all()

            proveedores_bd = conn.execute(
                sql_text(
                    """
                    SELECT id, razon_social, ruc, estado
                    FROM proveedores
                    ORDER BY id
                    """
                )
            ).mappings().all()

            productos_bd = conn.execute(
                sql_text(
                    """
                    SELECT
                        id,
                        codigo,
                        descripcion,
                        marca,
                        unidad,
                        activo
                    FROM productos
                    ORDER BY id
                    """
                )
            ).mappings().all()

            trabajadores_bd = conn.execute(
                sql_text(
                    """
                    SELECT
                        id,
                        nombre_completo,
                        cargo_id,
                        activo
                    FROM trabajadores
                    ORDER BY id
                    """
                )
            ).mappings().all()

            cargos_bd = conn.execute(
                sql_text(
                    """
                    SELECT id, nombre, activo
                    FROM cargos
                    ORDER BY id
                    """
                )
            ).mappings().all()

            tipos_bd = conn.execute(
                sql_text(
                    """
                    SELECT
                        id,
                        codigo,
                        nombre,
                        vida_util_valor,
                        vida_util_unidad,
                        activo
                    FROM tipos_epp
                    ORDER BY id
                    """
                )
            ).mappings().all()

            productos_epp_bd = conn.execute(
                sql_text(
                    """
                    SELECT
                        pe.id,
                        pe.producto_id,
                        pe.tipo_epp_id,
                        pe.talla,
                        pe.stock_minimo,
                        pe.activo
                    FROM productos_epp pe
                    ORDER BY pe.id
                    """
                )
            ).mappings().all()

            matrices_bd = conn.execute(
                sql_text(
                    """
                    SELECT
                        id,
                        cargo_id,
                        nombre,
                        activo
                    FROM matrices_epp
                    ORDER BY id
                    """
                )
            ).mappings().all()

            refs_bd = conn.execute(
                sql_text(
                    """
                    SELECT
                        entidad,
                        legacy_id,
                        tabla_destino,
                        destino_id,
                        hash_datos
                    FROM importacion_referencias
                    WHERE fuente = 'EPP'
                    ORDER BY entidad, legacy_id
                    """
                )
            ).mappings().all()

            counts_bd = {}

            for tabla in (
                "movimientos",
                "movimiento_detalles",
                "lotes",
                "consumos_fifo",
                "stock_almacen",
                "entregas_epp",
                "entregas_epp_detalles",
                "importaciones_archivo",
                "importacion_referencias",
                "importacion_incidencias",
            ):
                counts_bd[
                    tabla
                ] = conn.execute(
                    sql_text(
                        f'SELECT COUNT(*) FROM "{tabla}"'
                    )
                ).scalar_one()

        almacen_by_code = {
            normalizar_texto(
                a["codigo"]
            ): a
            for a in almacenes_bd
        }

        for requerido in (
            ALMACEN_EPP,
            ALMACEN_BOT,
            ALMACEN_GENERAL,
        ):
            row = almacen_by_code.get(
                normalizar_texto(
                    requerido
                )
            )

            if row is None:
                bloqueantes.append(
                    f"Falta almacén {requerido}."
                )
            elif not row["activo"]:
                bloqueantes.append(
                    f"Almacén {requerido} está inactivo."
                )

        db_project_by_norm = {
            normalizar_texto(
                p["nombre"]
            ): p
            for p in proyectos_bd
        }

        db_supplier_by_norm = {
            normalizar_texto(
                p["razon_social"]
            ): p
            for p in proveedores_bd
        }

        db_product_by_code = {
            normalizar_texto(
                p["codigo"]
            ): p
            for p in productos_bd
        }

        db_worker_by_norm = defaultdict(
            list
        )

        for w in trabajadores_bd:
            db_worker_by_norm[
                normalizar_texto(
                    w["nombre_completo"]
                )
            ].append(
                w
            )

        ambiguous_workers = {
            name: rows
            for name, rows in db_worker_by_norm.items()
            if len(
                rows
            ) > 1
            and name in all_worker_norms
        }

        if ambiguous_workers:
            bloqueantes.append(
                f"{len(ambiguous_workers)} nombres de trabajador "
                "son ambiguos en PostgreSQL."
            )

        db_cargo_by_norm = {
            normalizar_texto(
                c["nombre"]
            ): c
            for c in cargos_bd
        }

        db_tipo_by_norm = {
            canon(
                t["nombre"]
            ): t
            for t in tipos_bd
        }

        db_product_epp_by_product = {
            int(
                pe["producto_id"]
            ): pe
            for pe in productos_epp_bd
        }

        refs_by_key = {
            (
                r["entidad"],
                r["legacy_id"],
            ): r
            for r in refs_bd
        }

        # =====================================================
        # PLAN DE PROYECTOS
        # =====================================================
        proyectos_nuevos = []
        proyectos_reusados = []

        for norm in sorted(
            all_source_project_norms
        ):
            if norm in db_project_by_norm:
                proyectos_reusados.append(
                    db_project_by_norm[
                        norm
                    ]["nombre"]
                )
                continue

            nombre = (
                current_project_by_norm.get(
                    norm
                )
                or historical_project_by_norm[
                    norm
                ]
            )

            activo = (
                norm in current_project_by_norm
                or norm in current_fifo_project_norms
            )

            proyectos_nuevos.append(
                {
                    "nombre": nombre,
                    "estado": (
                        "ACTIVO"
                        if activo
                        else "INACTIVO"
                    ),
                }
            )

        # =====================================================
        # PLAN DE PROVEEDORES
        # =====================================================
        proveedores_nuevos = []

        for r in proveedores_master:
            nombre = texto(
                r.get("PROVEEDOR")
            )

            if not nombre:
                continue

            norm = normalizar_texto(
                nombre
            )

            if norm == "DEVOLUCION":
                continue

            if norm not in db_supplier_by_norm:
                proveedores_nuevos.append(
                    {
                        "razon_social": nombre,
                        "ruc": None,
                        "estado": "ACTIVO",
                    }
                )

        # =====================================================
        # PLAN DE PRODUCTOS
        # =====================================================
        productos_nuevos = []
        productos_reusados = []
        productos_conflicto = []

        for r in maestros:
            codigo = texto(
                r.get("CÓDIGO")
            )
            norm = normalizar_texto(
                codigo
            )

            esperado = {
                "codigo": codigo,
                "descripcion": texto(
                    r.get("DESCRIPCION")
                ),
                "unidad": texto(
                    r.get("UNIDAD")
                ),
                "activo": (
                    normalizar_texto(
                        r.get("ACTIVO")
                    )
                    in {
                        "SI",
                        "ACTIVO",
                        "TRUE",
                        "1",
                    }
                ),
            }

            existente = db_product_by_code.get(
                norm
            )

            if existente is None:
                productos_nuevos.append(
                    esperado
                )
            else:
                if (
                    normalizar_texto(
                        existente["descripcion"]
                    )
                    != normalizar_texto(
                        esperado["descripcion"]
                    )
                    or normalizar_texto(
                        existente["unidad"]
                    )
                    != normalizar_texto(
                        esperado["unidad"]
                    )
                ):
                    productos_conflicto.append(
                        {
                            "codigo": codigo,
                            "excel": esperado,
                            "bd": dict(
                                existente
                            ),
                        }
                    )
                else:
                    productos_reusados.append(
                        codigo
                    )

        if productos_conflicto:
            bloqueantes.append(
                f"{len(productos_conflicto)} códigos de producto "
                "ya existen con datos incompatibles."
            )

        # =====================================================
        # PLAN TRABAJADORES
        # =====================================================
        trabajadores_nuevos = []
        trabajadores_reusados = []

        for norm in sorted(
            all_worker_norms
        ):
            existente = db_worker_by_norm.get(
                norm,
                [],
            )

            if existente:
                trabajadores_reusados.append(
                    existente[0][
                        "nombre_completo"
                    ]
                )
                continue

            nombre = (
                current_worker_by_norm.get(
                    norm
                )
                or hist_worker_by_norm[
                    norm
                ]
            )

            trabajadores_nuevos.append(
                {
                    "nombre_completo": nombre,
                    "activo": (
                        norm
                        in current_worker_by_norm
                    ),
                    "cargo_id": None,
                    "observacion": (
                        "Importado desde maestro EPP actual."
                        if norm
                        in current_worker_by_norm
                        else (
                            "Trabajador histórico importado desde "
                            "ENTREGA DE EPPS; no figura en maestro actual."
                        )
                    ),
                }
            )

        # =====================================================
        # PLAN CARGOS / TIPOS / MATRICES
        # =====================================================
        cargos_nuevos = [
            nombre
            for norm, nombre
            in sorted(
                cargos_by_norm.items()
            )
            if norm
            not in db_cargo_by_norm
        ]

        tipos_nuevos = []
        tipos_reusados = []

        for key in sorted(
            all_type_keys
        ):
            nombre = type_display[
                key
            ]

            vida_valor, vida_unidad = (
                general_life.get(
                    key,
                    (
                        None,
                        None,
                    ),
                )
            )

            if key in db_tipo_by_norm:
                tipos_reusados.append(
                    nombre
                )
                continue

            linked_categories = sorted({
                normalizar_texto(
                    master_by_code[
                        code
                    ].get("CATEGORIA")
                )
                for code, type_name
                in product_type_by_code.items()
                if canon(
                    type_name
                ) == key
            })

            tipos_nuevos.append(
                {
                    "codigo": codigo_tipo_epp(
                        nombre
                    ),
                    "nombre": nombre,
                    "categoria": (
                        " / ".join(
                            linked_categories
                        )
                        if linked_categories
                        else "MATRIZ"
                    ),
                    "vida_util_valor": (
                        vida_valor
                    ),
                    "vida_util_unidad": (
                        vida_unidad
                    ),
                }
            )

        matrices_nuevas = []
        matrix_details_plan = []

        cargo_id_by_norm = {
            k: v["id"]
            for k, v
            in db_cargo_by_norm.items()
        }

        existing_matrix_by_cargo = defaultdict(
            list
        )

        for m in matrices_bd:
            existing_matrix_by_cargo[
                int(
                    m["cargo_id"]
                )
            ].append(
                m
            )

        # En dry-run no conocemos aún los IDs de cargos nuevos.
        # Igual podemos decidir cuántas matrices nuevas se requieren.
        for cargo_norm, cargo_name in sorted(
            cargos_by_norm.items()
        ):
            cargo_existente = db_cargo_by_norm.get(
                cargo_norm
            )

            if cargo_existente:
                matrices = existing_matrix_by_cargo.get(
                    int(
                        cargo_existente["id"]
                    ),
                    [],
                )

                if matrices:
                    # Reutilización determinista: si ya existe una matriz
                    # del cargo, el APPLY la resolverá por referencia o cargo.
                    pass
                else:
                    matrices_nuevas.append(
                        cargo_name
                    )
            else:
                matrices_nuevas.append(
                    cargo_name
                )

        for (
            cargo_norm,
            type_key,
        ), rows in sorted(
            matrix_groups.items()
        ):
            vidas = {
                parse_vida(
                    r
                )
                for r in rows
                if parse_vida(
                    r
                ) != (
                    None,
                    None,
                )
            }

            vida_valor = None
            vida_unidad = None

            if len(
                vidas
            ) == 1:
                (
                    vida_valor,
                    vida_unidad,
                ) = next(
                    iter(
                        vidas
                    )
                )

            matrix_details_plan.append(
                {
                    "cargo": cargos_by_norm[
                        cargo_norm
                    ],
                    "tipo": type_display.get(
                        type_key,
                        matrix_type_names.get(
                            type_key,
                            type_key,
                        ),
                    ),
                    "cantidad": 1,
                    "vida_util_valor": (
                        vida_valor
                    ),
                    "vida_util_unidad": (
                        vida_unidad
                    ),
                    "filas_fuente": [
                        r["fila"]
                        for r in rows
                    ],
                    "observacion": (
                        observacion_matriz(
                            rows
                        )
                    ),
                }
            )

        # =====================================================
        # PLAN PRODUCTOS_EPP
        # =====================================================
        # Los 104 códigos son nuevos en el primer run actual,
        # pero soportamos la lectura si algún código ya existe.
        productos_epp_nuevos = []
        productos_epp_reusados = []

        for r in maestros:
            if not es_producto_epp(
                texto(
                    r.get("CATEGORIA")
                )
            ):
                continue

            codigo = texto(
                r.get("CÓDIGO")
            )
            norm = normalizar_texto(
                codigo
            )

            existing_product = (
                db_product_by_code.get(
                    norm
                )
            )

            if (
                existing_product
                and int(
                    existing_product["id"]
                )
                in db_product_epp_by_product
            ):
                productos_epp_reusados.append(
                    codigo
                )
            else:
                productos_epp_nuevos.append(
                    {
                        "codigo": codigo,
                        "tipo": (
                            product_type_by_code[
                                norm
                            ]
                        ),
                        "talla": (
                            texto(
                                r.get("TALLA")
                            )
                            or None
                        ),
                        "stock_minimo": (
                            decimal(
                                r.get(
                                    "STOCK_MINIMO"
                                ),
                                Decimal("0"),
                            )
                            or Decimal("0")
                        ),
                    }
                )

        # =====================================================
        # DISTRIBUCION HISTORICA / ACTUAL
        # =====================================================
        historico_por_almacen = Counter()
        historico_epp_entregas = 0
        historico_hse_movimientos = 0

        for r in historicas_validas:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )
            master = master_by_code[
                codigo
            ]

            almacen = almacen_para_categoria(
                texto(
                    master.get("CATEGORIA")
                )
            )

            historico_por_almacen[
                almacen
            ] += 1

            if almacen == ALMACEN_EPP:
                nombre = texto(
                    r.get("NOMBRE")
                )

                if es_pseudo_destinatario(
                    nombre
                ):
                    historico_hse_movimientos += 1
                else:
                    historico_epp_entregas += 1
            else:
                historico_hse_movimientos += 1

        actual_por_almacen = Counter()
        actual_epp_entregas = 0
        actual_hse_movimientos = 0
        epp_actual_pseudo = []

        for r in base_actual:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )
            master = master_by_code[
                codigo
            ]

            almacen = almacen_para_categoria(
                texto(
                    master.get("CATEGORIA")
                )
            )

            actual_por_almacen[
                almacen
            ] += 1

            if almacen == ALMACEN_EPP:
                nombre = texto(
                    r.get("NOMBRE")
                )

                if es_pseudo_destinatario(
                    nombre
                ):
                    epp_actual_pseudo.append(
                        r
                    )
                else:
                    actual_epp_entregas += 1
            else:
                actual_hse_movimientos += 1

        if epp_actual_pseudo:
            bloqueantes.append(
                f"{len(epp_actual_pseudo)} entregas EPP actuales "
                "tienen destinatario no-persona."
            )

        # =====================================================
        # SNAPSHOT VIDA UTIL PARA ENTREGAS ACTUALES EPP
        # =====================================================
        current_life_snapshot = 0
        current_life_null = 0

        for r in base_actual:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )
            master = master_by_code[
                codigo
            ]

            if not es_producto_epp(
                texto(
                    master.get("CATEGORIA")
                )
            ):
                continue

            type_name = product_type_by_code[
                codigo
            ]
            type_key = canon(
                type_name
            )

            vida = general_life.get(
                type_key,
                (
                    None,
                    None,
                ),
            )

            if (
                vida[0] is not None
                and vida[1] is not None
            ):
                current_life_snapshot += 1
            else:
                current_life_null += 1

        # =====================================================
        # PLAN DE REFERENCIAS IDEMPOTENTES
        # =====================================================
        refs_plan: list[
            RefPlan
        ] = []

        def add_ref(
            entidad: str,
            legacy_id: str,
            tabla_destino: str,
            payload: Any,
        ):
            refs_plan.append(
                RefPlan(
                    entidad=entidad,
                    legacy_id=legacy_id,
                    tabla_destino=tabla_destino,
                    hash_datos=hash_payload(
                        payload
                    ),
                )
            )

        # Proyectos fuente
        for norm in sorted(
            all_source_project_norms
        ):
            nombre = (
                current_project_by_norm.get(
                    norm
                )
                or historical_project_by_norm[
                    norm
                ]
            )
            activo = (
                norm in current_project_by_norm
                or norm in current_fifo_project_norms
            )
            add_ref(
                "PROYECTO",
                norm,
                "proyectos",
                {
                    "nombre": nombre,
                    "estado": (
                        "ACTIVO"
                        if activo
                        else "INACTIVO"
                    ),
                },
            )

        # Proveedor real
        for r in proveedores_master:
            nombre = texto(
                r.get("PROVEEDOR")
            )
            norm = normalizar_texto(
                nombre
            )
            if (
                not norm
                or norm == "DEVOLUCION"
            ):
                continue
            add_ref(
                "PROVEEDOR",
                norm,
                "proveedores",
                {
                    "razon_social": nombre,
                },
            )

        # Productos
        for r in maestros:
            codigo = texto(
                r.get("CÓDIGO")
            )
            add_ref(
                "PRODUCTO",
                codigo,
                "productos",
                {
                    "codigo": codigo,
                    "descripcion": texto(
                        r.get("DESCRIPCION")
                    ),
                    "categoria": texto(
                        r.get("CATEGORIA")
                    ),
                    "talla": texto(
                        r.get("TALLA")
                    ),
                    "unidad": texto(
                        r.get("UNIDAD")
                    ),
                    "activo": texto(
                        r.get("ACTIVO")
                    ),
                    "stock_minimo": str(
                        decimal(
                            r.get(
                                "STOCK_MINIMO"
                            ),
                            Decimal("0"),
                        )
                    ),
                    "almacen": (
                        almacen_para_categoria(
                            texto(
                                r.get("CATEGORIA")
                            )
                        )
                    ),
                },
            )

        # Trabajadores
        for norm in sorted(
            all_worker_norms
        ):
            nombre = (
                current_worker_by_norm.get(
                    norm
                )
                or hist_worker_by_norm[
                    norm
                ]
            )
            add_ref(
                "TRABAJADOR",
                norm,
                "trabajadores",
                {
                    "nombre": nombre,
                    "activo": (
                        norm
                        in current_worker_by_norm
                    ),
                },
            )

        # Cargos
        for norm, nombre in sorted(
            cargos_by_norm.items()
        ):
            add_ref(
                "CARGO",
                norm,
                "cargos",
                {
                    "nombre": nombre,
                },
            )

        # Tipos EPP
        for key in sorted(
            all_type_keys
        ):
            nombre = type_display[
                key
            ]
            vida = general_life.get(
                key,
                (
                    None,
                    None,
                ),
            )
            add_ref(
                "TIPO_EPP",
                key,
                "tipos_epp",
                {
                    "codigo": (
                        codigo_tipo_epp(
                            nombre
                        )
                    ),
                    "nombre": nombre,
                    "vida": vida,
                },
            )

        # Producto EPP
        for code, type_name in sorted(
            product_type_by_code.items()
        ):
            r = master_by_code[
                code
            ]
            add_ref(
                "PRODUCTO_EPP",
                texto(
                    r.get("CÓDIGO")
                ),
                "productos_epp",
                {
                    "producto_codigo": texto(
                        r.get("CÓDIGO")
                    ),
                    "tipo": type_name,
                    "talla": texto(
                        r.get("TALLA")
                    ),
                    "stock_minimo": str(
                        decimal(
                            r.get(
                                "STOCK_MINIMO"
                            ),
                            Decimal("0"),
                        )
                    ),
                },
            )

        # Matrices
        for norm, nombre in sorted(
            cargos_by_norm.items()
        ):
            add_ref(
                "MATRIZ_EPP",
                norm,
                "matrices_epp",
                {
                    "cargo": nombre,
                    "nombre": (
                        f"Matriz EPP - {nombre}"
                    ),
                },
            )

        # Matriz detalle
        for plan in matrix_details_plan:
            legacy = (
                normalizar_texto(
                    plan["cargo"]
                )
                + "|"
                + canon(
                    plan["tipo"]
                )
            )
            add_ref(
                "MATRIZ_EPP_DETALLE",
                legacy,
                "matriz_epp_detalles",
                plan,
            )

        # Lotes
        for r in lotes:
            lid = texto(
                r.get("ID_LOTE")
            )
            add_ref(
                "LOTE",
                lid,
                "lotes",
                {
                    k: str(
                        r.get(k)
                    )
                    for k in (
                        "ID_LOTE",
                        "FECHA",
                        "CODIGO",
                        "CANTIDAD_INGRESO",
                        "COSTO_UNITARIO",
                        "CANTIDAD_SALIDA",
                        "SALDO_LOTE",
                        "PROVEEDOR",
                    )
                },
            )
            add_ref(
                "MOVIMIENTO_LOTE",
                lid,
                "movimientos",
                {
                    "lote": lid,
                    "codigo": texto(
                        r.get("CODIGO")
                    ),
                    "origen": texto(
                        r.get("PROVEEDOR")
                    ),
                    "fecha": str(
                        r.get("FECHA")
                    ),
                },
            )
            add_ref(
                "DETALLE_LOTE",
                lid,
                "movimiento_detalles",
                {
                    "lote": lid,
                    "codigo": texto(
                        r.get("CODIGO")
                    ),
                    "cantidad": str(
                        r.get(
                            "CANTIDAD_INGRESO"
                        )
                    ),
                    "costo": str(
                        r.get(
                            "COSTO_UNITARIO"
                        )
                    ),
                },
            )

        # Stock final por código
        for r in stock:
            codigo = texto(
                r.get("CODIGO")
            )
            add_ref(
                "STOCK",
                codigo,
                "stock_almacen",
                {
                    "codigo": codigo,
                    "cantidad": str(
                        r.get(
                            "STOCK_ACTUAL"
                        )
                    ),
                    "valor": str(
                        r.get(
                            "VALOR_STOCK"
                        )
                    ),
                },
            )

        # Entregas/movimientos válidos
        for r in historicas_validas + base_actual:
            eid = texto(
                r.get("ID_ENTREGA")
            )
            codigo = normalizar_texto(
                r.get("CODIGO")
            )
            master = master_by_code[
                codigo
            ]
            almacen = almacen_para_categoria(
                texto(
                    master.get("CATEGORIA")
                )
            )
            actual = normalizar_texto(
                eid
            ) in fifo_ids

            add_ref(
                "MOVIMIENTO_SALIDA",
                eid,
                "movimientos",
                {
                    "id_entrega": eid,
                    "codigo": texto(
                        r.get("CODIGO")
                    ),
                    "fecha": str(
                        r.get("FECHA")
                    ),
                    "cantidad": str(
                        r.get("CANTIDAD")
                    ),
                    "costo_total": str(
                        r.get("COSTO_TOTAL")
                    ),
                    "trabajador": texto(
                        r.get("NOMBRE")
                    ),
                    "proyecto": texto(
                        r.get("PROYECTO")
                    ),
                    "almacen": almacen,
                    "actual_fifo": actual,
                },
            )

            add_ref(
                "DETALLE_SALIDA",
                eid,
                "movimiento_detalles",
                {
                    "id_entrega": eid,
                    "codigo": texto(
                        r.get("CODIGO")
                    ),
                    "cantidad": str(
                        r.get("CANTIDAD")
                    ),
                    "actual_fifo": actual,
                },
            )

            if (
                almacen == ALMACEN_EPP
                and not es_pseudo_destinatario(
                    texto(
                        r.get("NOMBRE")
                    )
                )
            ):
                add_ref(
                    "ENTREGA_EPP",
                    eid,
                    "entregas_epp",
                    {
                        "id_entrega": eid,
                        "trabajador": (
                            texto(
                                r.get("NOMBRE")
                            )
                        ),
                        "actual_fifo": actual,
                    },
                )
                add_ref(
                    "ENTREGA_EPP_DETALLE",
                    eid,
                    "entregas_epp_detalles",
                    {
                        "id_entrega": eid,
                        "codigo": texto(
                            r.get("CODIGO")
                        ),
                        "motivo": "OTRO",
                        "actual_fifo": actual,
                    },
                )

        # FIFO
        for r in fifo:
            legacy = (
                f"{texto(r.get('ID_ENTREGA'))}|"
                f"{texto(r.get('ID_LOTE'))}|"
                f"{r['_excel_row']}"
            )
            add_ref(
                "CONSUMO_FIFO",
                legacy,
                "consumos_fifo",
                {
                    k: str(
                        r.get(k)
                    )
                    for k in (
                        "ID_ENTREGA",
                        "ID_LOTE",
                        "FECHA",
                        "CODIGO",
                        "CANTIDAD",
                        "COSTO_UNITARIO",
                        "COSTO_TOTAL",
                    )
                },
            )

        # Incidencias históricas no enlazables
        for r in invalidas_historicas:
            legacy = texto(
                r.get("ID_ENTREGA")
            ) or (
                f"FILA-{r['_excel_row']}"
            )

            add_ref(
                "INCIDENCIA_HISTORICA",
                legacy,
                "importacion_incidencias",
                {
                    "fila": r["_excel_row"],
                    "id_entrega": texto(
                        r.get("ID_ENTREGA")
                    ),
                    "nombre": texto(
                        r.get("NOMBRE")
                    ),
                    "proyecto": texto(
                        r.get("PROYECTO")
                    ),
                    "codigo": texto(
                        r.get("CODIGO")
                    ),
                    "epp": texto(
                        r.get("EPP")
                    ),
                    "fecha": str(
                        r.get("FECHA")
                    ),
                },
            )

        # Anulaciones
        for r in anulaciones:
            legacy = texto(
                r.get("ID_ENTREGA")
            ) or (
                f"ANULACION-FILA-{r['_excel_row']}"
            )
            add_ref(
                "ANULACION_LEGACY",
                legacy,
                "importacion_incidencias",
                {
                    k: str(
                        r.get(k)
                    )
                    for k in (
                        "FECHA_ANULACION",
                        "ID_ENTREGA",
                        "TRABAJADOR",
                        "PROYECTO",
                        "CODIGO",
                        "FECHA_ENTREGA",
                        "CANTIDAD_ORIGINAL",
                        "CANTIDAD_DEVUELTA",
                        "COSTO_ORIGINAL",
                        "MOTIVO",
                    )
                },
            )

        # =====================================================
        # VALIDAR UNICIDAD DEL PLAN DE REFERENCIAS
        # =====================================================
        plan_keys = [
            (
                r.entidad,
                r.legacy_id,
            )
            for r in refs_plan
        ]

        duplicates = [
            key
            for key, count
            in Counter(
                plan_keys
            ).items()
            if count > 1
        ]

        if duplicates:
            bloqueantes.append(
                f"{len(duplicates)} claves de referencia "
                "se repiten dentro del plan."
            )

        ref_nuevas = 0
        ref_existentes = 0
        ref_cambiadas = []

        for r in refs_plan:
            old = refs_by_key.get(
                (
                    r.entidad,
                    r.legacy_id,
                )
            )

            if old is None:
                ref_nuevas += 1
            else:
                ref_existentes += 1

                old_hash = (
                    old["hash_datos"]
                    or ""
                )

                if (
                    old_hash
                    and old_hash
                    != r.hash_datos
                ):
                    ref_cambiadas.append(
                        (
                            r,
                            old,
                        )
                    )

        if ref_cambiadas:
            bloqueantes.append(
                f"{len(ref_cambiadas)} referencias EPP existentes "
                "tienen hash distinto; no se permite sobrescribir "
                "silenciosamente."
            )

        # =====================================================
        # SALIDA
        # =====================================================
        out("=" * 100)
        out(
            "15.8.5.5C - IMPORTAR EPP --DRY-RUN"
        )
        out("=" * 100)
        out(
            f"BASE: {engine.url.database}"
        )
        out(
            f"ARCHIVO: {archivo.name}"
        )
        out(
            f"SHA256: {sha}"
        )
        out(
            "MODO: DRY-RUN / CERO ESCRITURAS"
        )

        out()
        out("=" * 100)
        out("FUENTE VALIDADA")
        out("=" * 100)

        for key in EXPECTED:
            out(
                f"{key:24} "
                f"{fuente_counts[key]}"
            )

        out()
        out("=" * 100)
        out("CATALOGO / ALMACENES")
        out("=" * 100)

        for almacen in (
            ALMACEN_EPP,
            ALMACEN_BOT,
            ALMACEN_GENERAL,
        ):
            out(
                f"{almacen:10} "
                f"productos={productos_por_almacen[almacen]}"
            )

        out(
            f"Productos generales a crear/reusar: "
            f"{len(maestros)}"
        )
        out(
            f"Productos EPP a vincular a TipoEPP: "
            f"{len(product_type_by_code)}"
        )

        out()
        out("=" * 100)
        out("MAESTROS - PLAN")
        out("=" * 100)
        out(
            f"Proyectos fuente únicos: "
            f"{len(all_source_project_norms)}"
        )
        out(
            f"Proyectos reusados BD: "
            f"{len(proyectos_reusados)}"
        )
        out(
            f"Proyectos nuevos propuestos: "
            f"{len(proyectos_nuevos)}"
        )
        out(
            "  nuevos ACTIVO: "
            f"{sum(1 for p in proyectos_nuevos if p['estado'] == 'ACTIVO')}"
        )
        out(
            "  nuevos INACTIVO: "
            f"{sum(1 for p in proyectos_nuevos if p['estado'] == 'INACTIVO')}"
        )

        out(
            f"Proveedores nuevos: "
            f"{len(proveedores_nuevos)}"
        )
        for p in proveedores_nuevos:
            out(
                f"  + {p['razon_social']}"
            )

        out(
            f"Productos nuevos: "
            f"{len(productos_nuevos)}"
        )
        out(
            f"Productos reusados: "
            f"{len(productos_reusados)}"
        )

        out(
            f"Trabajadores fuente persona: "
            f"{len(all_worker_norms)}"
        )
        out(
            f"Trabajadores nuevos: "
            f"{len(trabajadores_nuevos)}"
        )
        out(
            f"Trabajadores reusados: "
            f"{len(trabajadores_reusados)}"
        )
        out(
            "  activos nuevos: "
            f"{sum(1 for w in trabajadores_nuevos if w['activo'])}"
        )
        out(
            "  históricos/inactivos nuevos: "
            f"{sum(1 for w in trabajadores_nuevos if not w['activo'])}"
        )

        out(
            f"Cargos fuente: {len(cargos_by_norm)}"
        )
        out(
            f"Cargos nuevos: {len(cargos_nuevos)}"
        )

        out()
        out("=" * 100)
        out("TIPOS / MATRIZ EPP")
        out("=" * 100)

        out(
            f"Tipos EPP totales planificados: "
            f"{len(all_type_keys)}"
        )
        out(
            f"Tipos nuevos: {len(tipos_nuevos)}"
        )
        out(
            f"Tipos reusados: {len(tipos_reusados)}"
        )
        out(
            f"ProductosEPP nuevos planificados: "
            f"{len(productos_epp_nuevos)}"
        )
        out(
            f"ProductosEPP reusados: "
            f"{len(productos_epp_reusados)}"
        )
        out(
            f"Matrices: {len(cargos_by_norm)}"
        )
        out(
            f"Matrices nuevas estimadas: "
            f"{len(matrices_nuevas)}"
        )
        out(
            f"Filas fuente matriz: {len(matriz)}"
        )
        out(
            f"Detalles matriz después de consolidar "
            f"cargo/tipo: {len(matrix_details_plan)}"
        )
        out(
            f"Filas fuente consolidadas como duplicado "
            f"contextual: {len(matriz) - len(matrix_details_plan)}"
        )

        out()
        out(
            "Tipos de matriz sin producto físico actual:"
        )
        if matrix_types_without_product:
            for name in matrix_types_without_product:
                out(
                    f"  - {name}"
                )
        else:
            out(
                "  ninguno"
            )

        out()
        out(
            "Tipos de producto EPP sin requisito en matriz:"
        )
        if product_types_without_matrix:
            for name in product_types_without_matrix:
                out(
                    f"  - {name}"
                )
        else:
            out(
                "  ninguno"
            )

        out()
        out("=" * 100)
        out("HISTORIAL")
        out("=" * 100)

        out(
            f"Filas base totales: {len(base)}"
        )
        out(
            f"Históricas sin FIFO: {len(base_historica)}"
        )
        out(
            f"Históricas válidas importables: "
            f"{len(historicas_validas)}"
        )
        out(
            f"Históricas no enlazables -> incidencia: "
            f"{len(invalidas_historicas)}"
        )
        out(
            f"EntregasEPP históricas a conservar: "
            f"{historico_epp_entregas}"
        )
        out(
            f"Movimientos HSE históricos sin EntregaEPP: "
            f"{historico_hse_movimientos}"
        )

        for almacen in (
            ALMACEN_EPP,
            ALMACEN_BOT,
            ALMACEN_GENERAL,
        ):
            out(
                f"  {almacen}: "
                f"{historico_por_almacen[almacen]}"
            )

        out(
            "Regla: movimientos históricos NO consumen "
            "stock ni FIFO."
        )

        out()
        out("=" * 100)
        out("PERIODO VIGENTE / FIFO")
        out("=" * 100)

        out(
            f"Entregas actuales FIFO: {len(base_actual)}"
        )
        out(
            f"Filas consumo FIFO: {len(fifo)}"
        )
        out(
            "Cantidad consumida FIFO: "
            f"{sum(fifo_qty.values(), Decimal('0'))}"
        )
        out(
            f"EntregasEPP actuales: "
            f"{actual_epp_entregas}"
        )
        out(
            f"Salidas HSE actuales sin EntregaEPP: "
            f"{actual_hse_movimientos}"
        )

        for almacen in (
            ALMACEN_EPP,
            ALMACEN_BOT,
            ALMACEN_GENERAL,
        ):
            out(
                f"  {almacen}: "
                f"{actual_por_almacen[almacen]} salidas"
            )

        out(
            f"Snapshots de vida útil aplicables en "
            f"entregas EPP actuales: {current_life_snapshot}"
        )
        out(
            f"Entregas EPP actuales sin vida útil "
            f"general inferible: {current_life_null}"
        )

        out()
        out("=" * 100)
        out("LOTES / STOCK FINAL")
        out("=" * 100)

        origen_lotes = Counter(
            normalizar_texto(
                r.get("PROVEEDOR")
            )
            for r in lotes
        )

        out(
            f"Lotes totales: {len(lotes)}"
        )

        for origen, cantidad_ in sorted(
            origen_lotes.items()
        ):
            out(
                f"  {origen}: {cantidad_}"
            )

        stock_por_almacen = defaultdict(
            lambda: {
                "cantidad": Decimal("0"),
                "valor": Decimal("0"),
            }
        )

        for r in stock:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )
            master = master_by_code[
                codigo
            ]
            almacen = almacen_para_categoria(
                texto(
                    master.get("CATEGORIA")
                )
            )
            stock_por_almacen[
                almacen
            ]["cantidad"] += (
                decimal(
                    r.get("STOCK_ACTUAL"),
                    Decimal("0"),
                )
                or Decimal("0")
            )
            stock_por_almacen[
                almacen
            ]["valor"] += (
                decimal(
                    r.get("VALOR_STOCK"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

        for almacen in (
            ALMACEN_EPP,
            ALMACEN_BOT,
            ALMACEN_GENERAL,
        ):
            info = stock_por_almacen[
                almacen
            ]
            out(
                f"{almacen}: "
                f"stock={info['cantidad']} "
                f"valor={info['valor'].quantize(Decimal('0.01'))}"
            )

        out(
            "TOTAL: stock="
            f"{sum(v['cantidad'] for v in stock_por_almacen.values())} "
            "valor="
            f"{sum(v['valor'] for v in stock_por_almacen.values()).quantize(Decimal('0.01'))}"
        )

        out()
        out("=" * 100)
        out("ANULACIONES / INCIDENCIAS")
        out("=" * 100)
        out(
            f"Anulaciones legacy: {len(anulaciones)}"
        )
        for r in anulaciones:
            out(
                f"  {texto(r.get('ID_ENTREGA'))}: "
                f"{texto(r.get('MOTIVO'))}"
            )

        out(
            f"Incidencias históricas sin producto válido: "
            f"{len(invalidas_historicas)}"
        )
        for r in invalidas_historicas:
            out(
                f"  fila={r['_excel_row']} "
                f"id={texto(r.get('ID_ENTREGA'))} "
                f"codigo={texto(r.get('CODIGO')) or '<VACIO>'} "
                f"epp={texto(r.get('EPP'))}"
            )

        out()
        out("=" * 100)
        out("IDEMPOTENCIA")
        out("=" * 100)

        out(
            f"Referencias EPP ya existentes BD: "
            f"{len(refs_bd)}"
        )
        out(
            f"Referencias calculadas por este archivo: "
            f"{len(refs_plan)}"
        )
        out(
            f"Referencias nuevas: {ref_nuevas}"
        )
        out(
            f"Referencias existentes: {ref_existentes}"
        )
        out(
            f"Referencias con hash cambiado: "
            f"{len(ref_cambiadas)}"
        )

        if ref_cambiadas:
            for ref, old in ref_cambiadas[:50]:
                out(
                    f"  CAMBIO {ref.entidad} "
                    f"{ref.legacy_id}: "
                    f"old={old['hash_datos']} "
                    f"new={ref.hash_datos}"
                )

        out()
        out("=" * 100)
        out("ESTADO BD ANTES DEL IMPORT")
        out("=" * 100)

        out(
            f"proyectos={len(proyectos_bd)}"
        )
        out(
            f"proveedores={len(proveedores_bd)}"
        )
        out(
            f"productos={len(productos_bd)}"
        )
        out(
            f"trabajadores={len(trabajadores_bd)}"
        )
        out(
            f"cargos={len(cargos_bd)}"
        )
        out(
            f"tipos_epp={len(tipos_bd)}"
        )
        out(
            f"productos_epp={len(productos_epp_bd)}"
        )
        out(
            f"matrices_epp={len(matrices_bd)}"
        )

        for tabla, count in counts_bd.items():
            out(
                f"{tabla}={count}"
            )

        # =====================================================
        # ESTIMACIÓN DE FILAS DE NEGOCIO NUEVAS EN PRIMER APPLY
        # =====================================================
        valid_outbound = (
            len(historicas_validas)
            + len(base_actual)
        )

        epp_delivery_total = (
            historico_epp_entregas
            + actual_epp_entregas
        )

        out()
        out("=" * 100)
        out("ESTIMACION PRIMER APPLY")
        out("=" * 100)

        out(
            f"+ proyectos: {len(proyectos_nuevos)}"
        )
        out(
            f"+ proveedores: {len(proveedores_nuevos)}"
        )
        out(
            f"+ productos: {len(productos_nuevos)}"
        )
        out(
            f"+ trabajadores: {len(trabajadores_nuevos)}"
        )
        out(
            f"+ cargos: {len(cargos_nuevos)}"
        )
        out(
            f"+ tipos_epp: {len(tipos_nuevos)}"
        )
        out(
            f"+ productos_epp: {len(productos_epp_nuevos)}"
        )
        out(
            f"+ matrices_epp aprox: {len(matrices_nuevas)}"
        )
        out(
            f"+ matriz_epp_detalles plan: "
            f"{len(matrix_details_plan)}"
        )
        out(
            f"+ movimientos de entrada por lote: {len(lotes)}"
        )
        out(
            f"+ detalles de entrada por lote: {len(lotes)}"
        )
        out(
            f"+ lotes: {len(lotes)}"
        )
        out(
            f"+ stock_almacen: {len(stock)}"
        )
        out(
            f"+ movimientos de salida válidos: "
            f"{valid_outbound}"
        )
        out(
            f"+ detalles de salida válidos: "
            f"{valid_outbound}"
        )
        out(
            f"+ consumos_fifo: {len(fifo)}"
        )
        out(
            f"+ entregas_epp: {epp_delivery_total}"
        )
        out(
            f"+ entregas_epp_detalles: "
            f"{epp_delivery_total}"
        )
        out(
            f"+ incidencias: "
            f"{len(invalidas_historicas) + len(anulaciones)}"
        )

        out()
        out("=" * 100)
        out("BLOQUEANTES PARA --apply")
        out("=" * 100)

        if bloqueantes:
            for i, item in enumerate(
                bloqueantes,
                1,
            ):
                out(
                    f"{i}. {item}"
                )
        else:
            out("0")

        out()
        out("=" * 100)
        out("ADVERTENCIAS CONTROLADAS")
        out("=" * 100)

        advertencias.extend([
            (
                "Los proyectos sin match exacto normalizado se "
                "crearían con el nombre fuente; no se hace fuzzy merge."
            ),
            (
                "Los trabajadores no tienen cargo confiable en la fuente; "
                "se importarían con cargo_id=NULL."
            ),
            (
                "Las entregas EPP importadas usarían motivo_entrega='OTRO' "
                "con justificación de migración porque el Excel no trae motivo."
            ),
            (
                "Las 5963 filas históricas no alteran stock ni FIFO; "
                "solo el periodo respaldado por movimientos_fifo genera consumos."
            ),
            (
                "Los metadatos contextuales repetidos de la matriz se "
                "conservarán concatenados en matriz_epp_detalles.observacion."
            ),
        ])

        for i, item in enumerate(
            advertencias,
            1,
        ):
            out(
                f"{i}. {item}"
            )

        out()
        out("=" * 100)

        if bloqueantes:
            out(
                "DRY-RUN EPP: NO APROBADO PARA APPLY"
            )
        else:
            out(
                "DRY-RUN EPP: PLAN CONSISTENTE"
            )
            out(
                "POSTGRESQL NO FUE MODIFICADO"
            )
            out(
                "APPLY SIGUE BLOQUEADO HASTA VALIDAR ESTE REPORTE"
            )

        out("=" * 100)

        reporte = Path(
            args.report
        )

        reporte.write_text(
            "\n".join(
                out_lines
            ) + "\n",
            encoding="utf-8",
        )

        # Consola: resumen final.
        print("=" * 78)
        print(
            "15.8.5.5C - IMPORTAR EPP --DRY-RUN"
        )
        print("=" * 78)
        print(
            f"BASE: {engine.url.database}"
        )
        print(
            f"ARCHIVO: {archivo.name}"
        )
        print(
            f"SHA256: {sha}"
        )
        print(
            f"BLOQUEANTES: {len(bloqueantes)}"
        )
        print(
            f"REFERENCIAS PLAN: {len(refs_plan)}"
        )
        print(
            f"NUEVAS: {ref_nuevas}"
        )
        print(
            f"EXISTENTES: {ref_existentes}"
        )
        print(
            f"HASH CAMBIADO: {len(ref_cambiadas)}"
        )
        print(
            "STOCK PLAN: "
            f"{sum(v['cantidad'] for v in stock_por_almacen.values())}"
        )
        print(
            "VALOR PLAN: "
            f"{sum(v['valor'] for v in stock_por_almacen.values()).quantize(Decimal('0.01'))}"
        )
        print(
            f"REPORTE: {reporte.resolve()}"
        )
        print(
            f"TAMANO: {reporte.stat().st_size} bytes"
        )
        print("=" * 78)

        if bloqueantes:
            raise SystemExit(
                2
            )

    finally:
        reader.close()


if __name__ == "__main__":
    main()
