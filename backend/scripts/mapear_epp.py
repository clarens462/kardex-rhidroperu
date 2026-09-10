from __future__ import annotations

import argparse
import difflib
import hashlib
import sys
import unicodedata

from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path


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


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def slug(valor: str) -> str:
    t = unicodedata.normalize("NFKD", valor or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.upper()
    t = "".join(c if c.isalnum() else " " for c in t)
    return " ".join(t.split())


def warehouse_for_category(categoria: str) -> str:
    cat = normalizar_texto(categoria)

    if cat == "BOTIQUIN":
        return "HSE-BOT"

    if cat in {
        "AGUA",
        "CARTEL",
        "BLOQUEADOR",
    }:
        return "HSE-GEN"

    return "HSE-EPP"


def is_personal_epp(categoria: str) -> bool:
    return warehouse_for_category(categoria) == "HSE-EPP"


def is_pseudo_recipient(nombre: str) -> bool:
    n = normalizar_texto(nombre)

    if not n:
        return True

    patrones = (
        "OFICINA ",
        "ALMACEN ",
        "ALMACÉN ",
    )

    return any(p in n for p in patrones)


def candidate_score(a: str, b: str) -> float:
    aa = slug(a)
    bb = slug(b)

    if not aa or not bb:
        return 0.0

    if aa == bb:
        return 1.0

    ta = set(aa.split())
    tb = set(bb.split())

    jaccard = (
        len(ta & tb) / len(ta | tb)
        if (ta | tb)
        else 0.0
    )

    seq = difflib.SequenceMatcher(
        None,
        aa,
        bb,
    ).ratio()

    return (
        0.55 * seq
        + 0.45 * jaccard
    )


def top_candidates(
    source: str,
    targets: list[str],
    limit: int = 3,
):
    scored = [
        (
            candidate_score(source, target),
            target,
        )
        for target in targets
    ]

    scored.sort(
        key=lambda x: (
            -x[0],
            x[1],
        )
    )

    return scored[:limit]


def main():
    parser = argparse.ArgumentParser(
        description=(
            "15.8.5.5B - Mapeo deterministico "
            "de fuente EPP. Solo lectura."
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
        "--report",
        default="mapeo_epp_resultado.txt",
    )

    args = parser.parse_args()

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
            "ABORTADO: SHA256 distinto.\n"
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
            "ABORTADO: esta lectura se realiza "
            "contra kardex_rhidroperu_test.\n"
            f"BASE: {engine.url.database}"
        )

    reader = XLSMReader(
        archivo
    )

    lines = []

    def out(msg=""):
        lines.append(
            str(msg)
        )

    try:
        base = reader.table_rows(
            "base_de_datos"
        )
        maestros = reader.table_rows(
            "maestro_epp"
        )
        trabajadores_master = (
            reader.table_rows(
                "maestro_trabajadores"
            )
        )
        proyectos_master = (
            reader.table_rows(
                "maestro_proyectos"
            )
        )
        proveedores_master = (
            reader.table_rows(
                "maestro_proveedores"
            )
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

        master_by_code = {
            normalizar_texto(
                r.get("CÓDIGO")
            ): r
            for r in maestros
            if texto(r.get("CÓDIGO"))
        }

        # =================================================
        # HEADER
        # =================================================

        out("=" * 100)
        out(
            "15.8.5.5B - MAPEO EPP PARA IMPORTACION"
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

        # =================================================
        # CATALOGO COMPLETO
        # =================================================

        out()
        out("=" * 100)
        out(
            "CATALOGO COMPLETO Y DESTINO PROPUESTO"
        )
        out("=" * 100)

        route_counts = Counter()

        for r in sorted(
            maestros,
            key=lambda x: (
                normalizar_texto(
                    x.get("CATEGORIA")
                ),
                normalizar_texto(
                    x.get("DESCRIPCION")
                ),
                normalizar_texto(
                    x.get("CÓDIGO")
                ),
            ),
        ):
            codigo = texto(
                r.get("CÓDIGO")
            )
            descripcion = texto(
                r.get("DESCRIPCION")
            )
            categoria = texto(
                r.get("CATEGORIA")
            )
            talla = texto(
                r.get("TALLA")
            )
            unidad = texto(
                r.get("UNIDAD")
            )
            almacen = warehouse_for_category(
                categoria
            )
            epp = is_personal_epp(
                categoria
            )

            route_counts[
                almacen
            ] += 1

            out(
                f"{codigo:22} | "
                f"{categoria:28} | "
                f"{descripcion:42} | "
                f"talla={talla or '-':6} | "
                f"unidad={unidad or '-':5} | "
                f"destino={almacen:7} | "
                f"producto_epp={'SI' if epp else 'NO'}"
            )

        out()
        out(
            "RESUMEN PRODUCTOS POR DESTINO"
        )
        for almacen in sorted(
            route_counts
        ):
            out(
                f"  {almacen}: "
                f"{route_counts[almacen]}"
            )

        # =================================================
        # STOCK Y LOTES POR DESTINO
        # =================================================

        stock_by_code = {
            normalizar_texto(
                r.get("CODIGO")
            ): r
            for r in stock
            if texto(
                r.get("CODIGO")
            )
        }

        resumen_stock = defaultdict(
            lambda: {
                "productos": 0,
                "cantidad": Decimal("0"),
                "valor": Decimal("0"),
            }
        )

        for r in stock:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )
            master = master_by_code.get(
                codigo
            )

            if master is None:
                almacen = "SIN_MAPEO"
            else:
                almacen = (
                    warehouse_for_category(
                        texto(
                            master.get(
                                "CATEGORIA"
                            )
                        )
                    )
                )

            resumen_stock[
                almacen
            ]["productos"] += 1

            resumen_stock[
                almacen
            ]["cantidad"] += (
                decimal(
                    r.get("STOCK_ACTUAL"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

            resumen_stock[
                almacen
            ]["valor"] += (
                decimal(
                    r.get("VALOR_STOCK"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

        lotes_destino = Counter()
        lotes_saldo = defaultdict(
            lambda: Decimal("0")
        )
        lotes_valor = defaultdict(
            lambda: Decimal("0")
        )

        for r in lotes:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )
            master = master_by_code.get(
                codigo
            )

            almacen = (
                warehouse_for_category(
                    texto(
                        master.get(
                            "CATEGORIA"
                        )
                    )
                )
                if master
                else "SIN_MAPEO"
            )

            lotes_destino[
                almacen
            ] += 1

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

            lotes_saldo[
                almacen
            ] += saldo

            lotes_valor[
                almacen
            ] += (
                saldo * costo
            )

        out()
        out("=" * 100)
        out(
            "STOCK / LOTES POR ALMACEN PROPUESTO"
        )
        out("=" * 100)

        for almacen in sorted(
            set(resumen_stock)
            | set(lotes_destino)
        ):
            info = resumen_stock[
                almacen
            ]

            out(
                f"{almacen:10} | "
                f"productos={info['productos']:3d} | "
                f"stock={info['cantidad']} | "
                f"valor={info['valor'].quantize(Decimal('0.01'))} | "
                f"lotes={lotes_destino[almacen]:3d} | "
                f"saldo_lotes={lotes_saldo[almacen]} | "
                f"valor_lotes={lotes_valor[almacen].quantize(Decimal('0.01'))}"
            )

        # =================================================
        # FIFO ACTUAL POR DESTINO
        # =================================================

        fifo_destino = defaultdict(
            lambda: {
                "filas": 0,
                "cantidad": Decimal("0"),
                "costo": Decimal("0"),
            }
        )

        for r in fifo:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )
            master = master_by_code.get(
                codigo
            )

            almacen = (
                warehouse_for_category(
                    texto(
                        master.get(
                            "CATEGORIA"
                        )
                    )
                )
                if master
                else "SIN_MAPEO"
            )

            info = fifo_destino[
                almacen
            ]

            info["filas"] += 1
            info["cantidad"] += (
                decimal(
                    r.get("CANTIDAD"),
                    Decimal("0"),
                )
                or Decimal("0")
            )
            info["costo"] += (
                decimal(
                    r.get("COSTO_TOTAL"),
                    Decimal("0"),
                )
                or Decimal("0")
            )

        out()
        out("=" * 100)
        out(
            "FIFO VIGENTE POR ALMACEN PROPUESTO"
        )
        out("=" * 100)

        for almacen in sorted(
            fifo_destino
        ):
            info = fifo_destino[
                almacen
            ]
            out(
                f"{almacen:10} | "
                f"filas={info['filas']:3d} | "
                f"cantidad={info['cantidad']} | "
                f"costo={info['costo'].quantize(Decimal('0.01'))}"
            )

        # =================================================
        # TRABAJADORES / DESTINATARIOS
        # =================================================

        current_workers_raw = {
            texto(r.get("NOMBRE"))
            for r in trabajadores_master
            if texto(r.get("NOMBRE"))
        }

        historical_workers_raw = {
            texto(r.get("NOMBRE"))
            for r in base
            if texto(r.get("NOMBRE"))
        }

        union_workers = (
            current_workers_raw
            | historical_workers_raw
        )

        pseudo = sorted(
            n for n in union_workers
            if is_pseudo_recipient(n)
        )

        people = sorted(
            n for n in union_workers
            if not is_pseudo_recipient(n)
        )

        current_people = {
            n for n in current_workers_raw
            if not is_pseudo_recipient(n)
        }

        historical_only_people = {
            n for n in historical_workers_raw
            if (
                not is_pseudo_recipient(n)
                and normalizar_texto(n)
                not in {
                    normalizar_texto(x)
                    for x in current_people
                }
            )
        }

        out()
        out("=" * 100)
        out(
            "TRABAJADORES / DESTINATARIOS"
        )
        out("=" * 100)
        out(
            f"Destinatarios union: {len(union_workers)}"
        )
        out(
            f"Personas propuestas como trabajador: {len(people)}"
        )
        out(
            f"Personas actuales activas: {len(current_people)}"
        )
        out(
            f"Personas historicas-only propuestas inactivas: "
            f"{len(historical_only_people)}"
        )
        out(
            f"No-persona excluidos de trabajadores: {len(pseudo)}"
        )

        for nombre in pseudo:
            out(
                f"  EXCLUIR_TRABAJADOR: {nombre}"
            )

        # =================================================
        # IDs DE ENTREGA
        # =================================================

        ids_base = [
            normalizar_texto(
                r.get("ID_ENTREGA")
            )
            for r in base
            if texto(r.get("ID_ENTREGA"))
        ]

        dup_ids = {
            k: v
            for k, v in Counter(
                ids_base
            ).items()
            if v > 1
        }

        out()
        out("=" * 100)
        out(
            "IDENTIFICADORES DE ENTREGA"
        )
        out("=" * 100)
        out(
            f"Filas base: {len(base)}"
        )
        out(
            f"IDs no vacios: {len(ids_base)}"
        )
        out(
            f"IDs unicos: {len(set(ids_base))}"
        )
        out(
            f"IDs repetidos: {len(dup_ids)}"
        )

        if dup_ids:
            for eid, count in sorted(
                dup_ids.items()
            )[:100]:
                out(
                    f"  {eid}: {count} filas"
                )

        # =================================================
        # MATRIZ DETALLADA Y DUPLICADOS
        # =================================================

        out()
        out("=" * 100)
        out(
            "MATRIZ DETALLADA"
        )
        out("=" * 100)

        matrix_by_cargo = defaultdict(
            list
        )

        for r in matriz:
            if r.get("cargo"):
                matrix_by_cargo[
                    texto(r["cargo"])
                ].append(r)

        all_matrix_types = set()

        for cargo in sorted(
            matrix_by_cargo
        ):
            rows = matrix_by_cargo[
                cargo
            ]

            by_type = defaultdict(
                list
            )

            for r in rows:
                key = normalizar_texto(
                    r.get("epp")
                )
                by_type[key].append(r)
                all_matrix_types.add(
                    texto(r.get("epp"))
                )

            out()
            out(
                f"CARGO: {cargo}"
            )
            out(
                f"  filas fuente={len(rows)} | "
                f"tipos unicos={len(by_type)}"
            )

            for tipo_key in sorted(
                by_type
            ):
                group = by_type[
                    tipo_key
                ]

                vidas = sorted({
                    texto(
                        x.get("vida")
                    )
                    for x in group
                    if texto(
                        x.get("vida")
                    )
                })

                filas = ",".join(
                    str(x["fila"])
                    for x in group
                )

                out(
                    f"  {texto(group[0].get('epp')):30} | "
                    f"ocurrencias={len(group):2d} | "
                    f"filas={filas:18} | "
                    f"vidas={'; '.join(vidas) or '-'}"
                )

        # =================================================
        # CANDIDATOS PRODUCTO PARA CADA TIPO MATRIZ
        # =================================================

        out()
        out("=" * 100)
        out(
            "CANDIDATOS DE PRODUCTOS PARA TIPOS DE MATRIZ"
        )
        out("=" * 100)
        out(
            "Solo sugerencias de revisión. NO constituyen mapeo automático."
        )

        epp_products = [
            r for r in maestros
            if is_personal_epp(
                texto(
                    r.get("CATEGORIA")
                )
            )
        ]

        for tipo in sorted(
            all_matrix_types,
            key=normalizar_texto,
        ):
            candidates = []

            for r in epp_products:
                codigo = texto(
                    r.get("CÓDIGO")
                )
                desc = texto(
                    r.get("DESCRIPCION")
                )
                cat = texto(
                    r.get("CATEGORIA")
                )

                score = max(
                    candidate_score(
                        tipo,
                        desc,
                    ),
                    candidate_score(
                        tipo,
                        cat,
                    ),
                )

                candidates.append(
                    (
                        score,
                        codigo,
                        desc,
                        cat,
                    )
                )

            candidates.sort(
                key=lambda x: (
                    -x[0],
                    x[1],
                )
            )

            out()
            out(
                f"TIPO MATRIZ: {tipo}"
            )

            for (
                score,
                codigo,
                desc,
                cat,
            ) in candidates[:8]:
                out(
                    f"  {score:0.3f} | "
                    f"{codigo:22} | "
                    f"{cat:24} | "
                    f"{desc}"
                )

        # =================================================
        # POSTGRESQL - PRODUCTOS / PROYECTOS / PROVEEDORES
        # =================================================

        with engine.connect() as conn:
            productos_bd = conn.execute(
                sql_text(
                    """
                    SELECT id, codigo, descripcion
                    FROM productos
                    ORDER BY id
                    """
                )
            ).mappings().all()

            proyectos_bd = conn.execute(
                sql_text(
                    """
                    SELECT id, nombre
                    FROM proyectos
                    ORDER BY id
                    """
                )
            ).mappings().all()

            # El nombre de la columna del proveedor puede variar
            # seg?n la versi?n del esquema. Lo detectamos sin asumirlo.
            inspector = inspect(engine)

            columnas_proveedor = {
                c["name"]
                for c in inspector.get_columns(
                    "proveedores"
                )
            }

            candidatos_nombre = (
                "nombre",
                "razon_social",
                "nombre_proveedor",
                "nombre_comercial",
                "proveedor",
            )

            columna_nombre = next(
                (
                    c
                    for c in candidatos_nombre
                    if c in columnas_proveedor
                ),
                None,
            )

            if columna_nombre is None:
                raise RuntimeError(
                    "No pude identificar la columna de nombre "
                    "en proveedores. Columnas reales: "
                    + ", ".join(
                        sorted(columnas_proveedor)
                    )
                )

            columna_ruc = (
                "ruc"
                if "ruc" in columnas_proveedor
                else None
            )

            ruc_sql = (
                '"ruc" AS ruc'
                if columna_ruc
                else 'NULL::text AS ruc'
            )

            consulta_proveedores = f"""
                SELECT
                    id,
                    "{columna_nombre}" AS nombre,
                    {ruc_sql}
                FROM proveedores
                ORDER BY id
            """

            proveedores_bd = conn.execute(
                sql_text(
                    consulta_proveedores
                )
            ).mappings().all()

            out()
            out(
                "ESQUEMA PROVEEDORES DETECTADO"
            )
            out(
                f"  columna nombre: {columna_nombre}"
            )
            out(
                "  columna ruc: "
                + (
                    columna_ruc
                    if columna_ruc
                    else "<NO EXISTE>"
                )
            )

            almacenes_bd = conn.execute(
                sql_text(
                    """
                    SELECT id, codigo, nombre, activo
                    FROM almacenes
                    ORDER BY id
                    """
                )
            ).mappings().all()

        db_codes = {
            normalizar_texto(
                p["codigo"]
            ): p
            for p in productos_bd
        }

        epp_code_collisions = []

        for r in maestros:
            code = normalizar_texto(
                r.get("CÓDIGO")
            )
            if code in db_codes:
                epp_code_collisions.append(
                    (
                        r,
                        db_codes[code],
                    )
                )

        out()
        out("=" * 100)
        out(
            "COLISIONES DE CODIGO EPP VS CATALOGO GENERAL POSTGRESQL"
        )
        out("=" * 100)
        out(
            f"Coincidencias de codigo: {len(epp_code_collisions)}"
        )

        for excel_r, db_r in epp_code_collisions:
            out(
                f"{texto(excel_r.get('CÓDIGO')):22} | "
                f"Excel={texto(excel_r.get('DESCRIPCION'))} | "
                f"BD={db_r['descripcion']}"
            )

        # Projects
        db_project_names = [
            p["nombre"]
            for p in proyectos_bd
        ]

        db_project_norm = {
            normalizar_texto(
                p["nombre"]
            ): p
            for p in proyectos_bd
        }

        current_project_names = sorted({
            texto(r.get("PROYECTO"))
            for r in proyectos_master
            if texto(r.get("PROYECTO"))
        })

        historical_project_names = sorted({
            texto(r.get("PROYECTO"))
            for r in base
            if texto(r.get("PROYECTO"))
        })

        out()
        out("=" * 100)
        out(
            "PROYECTOS EPP SIN MATCH EXACTO NORMALIZADO"
        )
        out("=" * 100)

        out()
        out(
            "MAESTRO ACTUAL:"
        )

        for name in current_project_names:
            if normalizar_texto(
                name
            ) in db_project_norm:
                continue

            out(
                f"  {name}"
            )

            for score, target in top_candidates(
                name,
                db_project_names,
                3,
            ):
                out(
                    f"      candidato {score:0.3f}: {target}"
                )

        out()
        out(
            "HISTORICOS:"
        )

        for name in historical_project_names:
            if normalizar_texto(
                name
            ) in db_project_norm:
                continue

            out(
                f"  {name}"
            )

            for score, target in top_candidates(
                name,
                db_project_names,
                2,
            ):
                if score >= 0.45:
                    out(
                        f"      candidato {score:0.3f}: {target}"
                    )

        # Suppliers
        db_supplier_norm = {
            normalizar_texto(
                p["nombre"]
            ): p
            for p in proveedores_bd
        }

        out()
        out("=" * 100)
        out(
            "PROVEEDORES"
        )
        out("=" * 100)

        for r in proveedores_master:
            name = texto(
                r.get("PROVEEDOR")
            )

            if not name:
                continue

            n = normalizar_texto(
                name
            )

            if n == "DEVOLUCION":
                out(
                    f"{name}: ORIGEN DEVOLUCION, NO CREAR PROVEEDOR"
                )
            elif n in db_supplier_norm:
                out(
                    f"{name}: EXISTE EN BD -> "
                    f"id={db_supplier_norm[n]['id']}"
                )
            else:
                out(
                    f"{name}: NUEVO PROVEEDOR PROPUESTO"
                )

        # Warehouses
        out()
        out("=" * 100)
        out(
            "ALMACENES REQUERIDOS"
        )
        out("=" * 100)

        existing_warehouses = {
            normalizar_texto(
                a["codigo"]
            )
            for a in almacenes_bd
        }

        for codigo in (
            "HSE-EPP",
            "HSE-BOT",
            "HSE-KIT",
            "HSE-GEN",
        ):
            estado = (
                "EXISTE"
                if normalizar_texto(
                    codigo
                ) in existing_warehouses
                else "FALTA"
            )

            out(
                f"{codigo:10} -> {estado}"
            )

        # =================================================
        # HISTORICAL INVALID ROWS
        # =================================================

        invalid_history = []

        for r in base:
            codigo = normalizar_texto(
                r.get("CODIGO")
            )

            if (
                not codigo
                or codigo not in master_by_code
            ):
                invalid_history.append(
                    r
                )

        out()
        out("=" * 100)
        out(
            "HISTORICO NO ENLAZABLE SIN INVENTAR DATOS"
        )
        out("=" * 100)
        out(
            f"Filas: {len(invalid_history)}"
        )

        for r in invalid_history:
            out(
                f"fila={r['_excel_row']} | "
                f"id={texto(r.get('ID_ENTREGA'))} | "
                f"nombre={texto(r.get('NOMBRE'))} | "
                f"proyecto={texto(r.get('PROYECTO')) or '-'} | "
                f"codigo={texto(r.get('CODIGO')) or '<VACIO>'} | "
                f"epp={texto(r.get('EPP'))} | "
                f"fecha={r.get('FECHA')} | "
                f"cantidad={r.get('CANTIDAD')} | "
                f"costo={r.get('COSTO_TOTAL')}"
            )

        # =================================================
        # SUMMARY
        # =================================================

        out()
        out("=" * 100)
        out(
            "RESUMEN DE DECISIONES TECNICAS PROPUESTAS"
        )
        out("=" * 100)
        out(
            "1. BOTIQUIN -> HSE-BOT y NO productos_epp."
        )
        out(
            "2. AGUA/CARTEL/BLOQUEADOR -> HSE-GEN y NO productos_epp."
        )
        out(
            "3. Resto del catalogo -> HSE-EPP; el mapeo a TipoEPP "
            "se cerrara con la matriz y las variantes."
        )
        out(
            "4. HSE-KIT queda reservado a kits/insumos antiderrame; "
            "esta fuente no debe llenarlo si no contiene productos de ese dominio."
        )
        out(
            "5. Destinatarios OFICINA/ALMACEN no se crean como trabajadores."
        )
        out(
            "6. Trabajadores historicos fuera del maestro actual se conservan "
            "como inactivos."
        )
        out(
            "7. Historial sin codigo o con codigo fuera del maestro queda como "
            "incidencia de importacion; no se inventa producto."
        )
        out(
            "8. No se realizan merges difusos de proyectos; los candidatos "
            "solo sirven para revision."
        )
        out(
            "9. La anulacion E000032 se preserva como referencia/incidencia "
            "historica y no genera stock ni entrega activa."
        )

        report = Path(
            args.report
        )

        report.write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8",
        )

        print("=" * 78)
        print(
            "15.8.5.5B - MAPEO EPP GENERADO"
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
            f"REPORTE: {report.resolve()}"
        )
        print(
            f"TAMANO: {report.stat().st_size} bytes"
        )
        print("=" * 78)

    finally:
        reader.close()


if __name__ == "__main__":
    main()
