from __future__ import annotations

import argparse
import hashlib
import posixpath
import re
import sys
import unicodedata
import zipfile

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


NS_MAIN = (
    "http://schemas.openxmlformats.org/"
    "spreadsheetml/2006/main"
)
NS_REL = (
    "http://schemas.openxmlformats.org/"
    "officeDocument/2006/relationships"
)
NS_PKG = (
    "http://schemas.openxmlformats.org/"
    "package/2006/relationships"
)

EXPECTED_TABLES = {
    "base_de_datos",
    "maestro_epp",
    "maestro_trabajadores",
    "maestro_proyectos",
    "maestro_proveedores",
    "movimientos_fifo",
    "compras_epp",
    "tblStockActual",
    "tblCargaStockInicial",
    "tblAnulaciones",
}

EXPECTED_SHA256 = (
    "27f418eded5b00b0db7375c51c3560f8"
    "a16790362cb6ac0f763704a7d97854a9"
)


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def normalizar_texto(valor) -> str:
    if valor is None:
        return ""
    texto = str(valor).strip()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(
        c for c in texto
        if not unicodedata.combining(c)
    )
    texto = texto.upper()
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def texto(valor) -> str:
    if valor is None:
        return ""
    return str(valor).strip()


def decimal(valor, default: Decimal | None = None) -> Decimal | None:
    if valor is None or texto(valor) == "":
        return default
    if isinstance(valor, Decimal):
        return valor
    try:
        return Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return default


def entero(valor, default: int = 0) -> int:
    d = decimal(valor)
    if d is None:
        return default
    return int(d)


def col_num(ref: str) -> int:
    match = re.match(r"([A-Z]+)", ref.upper())
    if not match:
        return 0
    n = 0
    for c in match.group(1):
        n = n * 26 + ord(c) - 64
    return n


def row_num(ref: str) -> int:
    match = re.search(r"(\d+)$", ref)
    return int(match.group(1)) if match else 0


def split_ref(ref: str):
    inicio, fin = ref.split(":") if ":" in ref else (ref, ref)
    return (
        col_num(inicio),
        row_num(inicio),
        col_num(fin),
        row_num(fin),
    )


def destino_relativo(origen: str, destino: str) -> str:
    if destino.startswith("/"):
        return destino.lstrip("/")
    return posixpath.normpath(
        posixpath.join(
            posixpath.dirname(origen),
            destino,
        )
    )


def texto_si(si) -> str:
    if si is None:
        return ""
    return "".join(
        nodo.text or ""
        for nodo in si.iter(f"{{{NS_MAIN}}}t")
    )


def limpiar_formato_fecha(formato: str) -> str:
    formato = re.sub(r'"[^"]*"', "", formato)
    formato = re.sub(r"\[[^\]]*\]", "", formato)
    return formato.lower()


def parece_fecha(num_fmt_id: int, formatos: dict[int, str]) -> bool:
    if num_fmt_id in {
        14, 15, 16, 17, 18, 19, 20, 21, 22,
        27, 28, 29, 30, 31, 32, 33, 34, 35, 36,
        45, 46, 47, 50, 51, 52, 53, 54, 55, 56, 57, 58,
    }:
        return True
    formato = formatos.get(num_fmt_id)
    if not formato:
        return False
    f = limpiar_formato_fecha(formato)
    return any(token in f for token in ("yy", "yyyy", "dd", "mmm"))


class XLSMReader:
    def __init__(self, path: Path):
        self.path = path
        self.z = zipfile.ZipFile(path)
        self.shared = self._shared_strings()
        self.formatos, self.estilos = self._estilos()
        self.hojas = self._hojas()
        self._sheet_cache = {}
        self.tables = self._tables()

    def close(self):
        self.z.close()

    def _shared_strings(self):
        ruta = "xl/sharedStrings.xml"
        if ruta not in self.z.namelist():
            return []
        raiz = ET.fromstring(self.z.read(ruta))
        return [
            texto_si(si)
            for si in raiz.findall(f"{{{NS_MAIN}}}si")
        ]

    def _estilos(self):
        ruta = "xl/styles.xml"
        if ruta not in self.z.namelist():
            return {}, []
        raiz = ET.fromstring(self.z.read(ruta))
        formatos = {}
        num_fmts = raiz.find(f"{{{NS_MAIN}}}numFmts")
        if num_fmts is not None:
            for nodo in num_fmts:
                formatos[int(nodo.attrib["numFmtId"])] = (
                    nodo.attrib.get("formatCode", "")
                )
        estilos = []
        cell_xfs = raiz.find(f"{{{NS_MAIN}}}cellXfs")
        if cell_xfs is not None:
            for xf in cell_xfs:
                estilos.append(
                    int(xf.attrib.get("numFmtId", "0"))
                )
        return formatos, estilos

    def _hojas(self):
        workbook_path = "xl/workbook.xml"
        workbook = ET.fromstring(self.z.read(workbook_path))
        rels_path = "xl/_rels/workbook.xml.rels"
        rels = ET.fromstring(self.z.read(rels_path))
        destinos = {
            rel.attrib["Id"]: destino_relativo(
                workbook_path,
                rel.attrib["Target"],
            )
            for rel in rels.findall(f"{{{NS_PKG}}}Relationship")
        }
        resultado = {}
        sheets = workbook.find(f"{{{NS_MAIN}}}sheets")
        for hoja in sheets or []:
            rid = hoja.attrib[f"{{{NS_REL}}}id"]
            resultado[hoja.attrib["name"]] = destinos[rid]
        return resultado

    def _valor_celda(self, celda):
        tipo = celda.attrib.get("t")
        style = int(celda.attrib.get("s", "0"))
        v = celda.find(f"{{{NS_MAIN}}}v")

        if tipo == "inlineStr":
            return texto_si(
                celda.find(f"{{{NS_MAIN}}}is")
            )

        if tipo == "s":
            if v is None:
                return ""
            idx = int(v.text or "0")
            return self.shared[idx] if 0 <= idx < len(self.shared) else ""

        if tipo == "b":
            return bool(v is not None and v.text == "1")

        bruto = v.text if v is not None else ""
        if bruto == "":
            return ""

        if tipo in {"str", "e"}:
            return bruto

        try:
            numero = Decimal(bruto)
        except InvalidOperation:
            return bruto

        num_fmt_id = (
            self.estilos[style]
            if style < len(self.estilos)
            else 0
        )

        if parece_fecha(num_fmt_id, self.formatos):
            try:
                valor_float = float(numero)
                dt = datetime(1899, 12, 30) + timedelta(days=valor_float)
                if (
                    dt.hour == 0
                    and dt.minute == 0
                    and dt.second == 0
                    and dt.microsecond == 0
                ):
                    return dt.date()
                return dt
            except (ValueError, OverflowError):
                pass

        return numero

    def sheet_cells(self, sheet_name: str):
        if sheet_name in self._sheet_cache:
            return self._sheet_cache[sheet_name]

        ruta = self.hojas[sheet_name]
        raiz = ET.fromstring(self.z.read(ruta))
        datos = {}
        sheet_data = raiz.find(f"{{{NS_MAIN}}}sheetData")

        if sheet_data is not None:
            for row in sheet_data.findall(f"{{{NS_MAIN}}}row"):
                for celda in row.findall(f"{{{NS_MAIN}}}c"):
                    ref = celda.attrib.get("r", "")
                    if not ref:
                        continue
                    datos[
                        (row_num(ref), col_num(ref))
                    ] = self._valor_celda(celda)

        self._sheet_cache[sheet_name] = datos
        return datos

    def _tables(self):
        resultado = {}

        for hoja_nombre, hoja_path in self.hojas.items():
            raiz = ET.fromstring(self.z.read(hoja_path))

            rels_path = (
                posixpath.dirname(hoja_path)
                + "/_rels/"
                + posixpath.basename(hoja_path)
                + ".rels"
            )

            relaciones = {}
            if rels_path in self.z.namelist():
                rels = ET.fromstring(self.z.read(rels_path))
                relaciones = {
                    rel.attrib["Id"]: destino_relativo(
                        hoja_path,
                        rel.attrib["Target"],
                    )
                    for rel in rels.findall(
                        f"{{{NS_PKG}}}Relationship"
                    )
                }

            partes = raiz.find(f"{{{NS_MAIN}}}tableParts")
            if partes is None:
                continue

            for parte in partes.findall(f"{{{NS_MAIN}}}tablePart"):
                rid = parte.attrib[f"{{{NS_REL}}}id"]
                tabla_path = relaciones.get(rid)
                if not tabla_path or tabla_path not in self.z.namelist():
                    continue

                tabla_xml = ET.fromstring(self.z.read(tabla_path))
                nombre = (
                    tabla_xml.attrib.get("displayName")
                    or tabla_xml.attrib.get("name")
                )
                ref = tabla_xml.attrib["ref"]
                columnas_nodo = tabla_xml.find(
                    f"{{{NS_MAIN}}}tableColumns"
                )
                columnas = [
                    c.attrib.get("name", "")
                    for c in (columnas_nodo or [])
                ]

                resultado[nombre] = {
                    "sheet": hoja_nombre,
                    "ref": ref,
                    "columns": columnas,
                }

        return resultado

    def table_rows(self, table_name: str):
        info = self.tables[table_name]
        c1, r1, c2, r2 = split_ref(info["ref"])
        cols = info["columns"]
        cells = self.sheet_cells(info["sheet"])

        rows = []
        for r in range(r1 + 1, r2 + 1):
            row = {}
            nonempty = False
            for offset, col_name in enumerate(cols):
                value = cells.get((r, c1 + offset), "")
                row[col_name] = value
                if texto(value) != "":
                    nonempty = True
            if nonempty:
                row["_excel_row"] = r
                rows.append(row)

        return rows


def parse_vida_util(valor):
    bruto = texto(valor)
    if not bruto:
        return None, None

    norm = normalizar_texto(bruto)
    match = re.search(r"(\d+)\s*([A-Z]+)", norm)
    if not match:
        return None, None

    cantidad = int(match.group(1))
    unidad_raw = match.group(2)

    unidades = {
        "DIA": "DIAS",
        "DIAS": "DIAS",
        "SEMANA": "SEMANAS",
        "SEMANAS": "SEMANAS",
        "MES": "MESES",
        "MESES": "MESES",
        "ANO": "ANIOS",
        "ANOS": "ANIOS",
        "ANIO": "ANIOS",
        "ANIOS": "ANIOS",
    }

    return cantidad, unidades.get(unidad_raw)


def matriz_requisitos(reader: XLSMReader):
    cells = reader.sheet_cells("MATRIZ DE EPPS")
    filas = []
    cargo_actual = None

    for r in range(1, 92):
        cargo = texto(cells.get((r, 1)))
        factor = texto(cells.get((r, 3)))
        riesgo = texto(cells.get((r, 4)))
        epp = texto(cells.get((r, 5)))
        uso = texto(cells.get((r, 6)))
        vida = texto(cells.get((r, 9)))
        especificaciones = texto(cells.get((r, 10)))
        norma = texto(cells.get((r, 12)))

        if cargo and not epp:
            cargo_actual = None

        if epp:
            if normalizar_texto(epp) in {"EPP", "TIPO"}:
                continue

            if cargo:
                cargo_actual = cargo

            if not cargo_actual:
                filas.append({
                    "fila": r,
                    "cargo": None,
                    "epp": epp,
                    "vida": vida,
                    "factor": factor,
                    "riesgo": riesgo,
                    "uso": uso,
                    "especificaciones": especificaciones,
                    "norma": norma,
                })
                continue

            valor, unidad = parse_vida_util(vida)
            filas.append({
                "fila": r,
                "cargo": cargo_actual,
                "epp": epp,
                "vida": vida,
                "vida_valor": valor,
                "vida_unidad": unidad,
                "factor": factor,
                "riesgo": riesgo,
                "uso": uso,
                "especificaciones": especificaciones,
                "norma": norma,
            })

    return filas


def agrupar_suma(rows, key, amount):
    salida = defaultdict(lambda: Decimal("0"))
    for row in rows:
        salida[texto(row.get(key))] += (
            decimal(row.get(amount), Decimal("0")) or Decimal("0")
        )
    return salida


def main():
    parser = argparse.ArgumentParser(
        description="15.8.5.5A - Preflight EPP, solo lectura."
    )
    parser.add_argument("--file", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--expected-sha256",
        default=EXPECTED_SHA256,
    )
    parser.add_argument(
        "--report",
        default="preflight_epp_resultado.txt",
    )
    args = parser.parse_args()

    if not args.dry_run:
        raise SystemExit(
            "ABORTADO: este script solo funciona con --dry-run."
        )

    archivo = Path(args.file).resolve()
    if not archivo.exists():
        raise SystemExit(f"NO EXISTE: {archivo}")

    sha = sha256_archivo(archivo)
    if args.expected_sha256 and sha.lower() != args.expected_sha256.lower():
        raise SystemExit(
            "ABORTADO: SHA256 distinto al archivo EPP aprobado.\n"
            f"Esperado: {args.expected_sha256}\n"
            f"Actual:   {sha}"
        )

    # Importar la conexión recién aquí para que el parser de Excel
    # pueda seguir siendo independiente del ORM.
    from sqlalchemy import inspect, text as sql_text
    from app.database.connection import engine

    if engine.url.database != "kardex_rhidroperu_test":
        raise SystemExit(
            "ABORTADO: el preflight se ejecuta únicamente contra "
            "kardex_rhidroperu_test.\n"
            f"BASE ACTUAL: {engine.url.database}"
        )

    reader = XLSMReader(archivo)
    lineas = []

    def out(msg=""):
        lineas.append(str(msg))

    bloqueantes = []
    incidencias_historicas = []
    advertencias = []

    try:
        faltantes = sorted(EXPECTED_TABLES - set(reader.tables))
        if faltantes:
            bloqueantes.append(
                "Faltan tablas Excel esperadas: " + ", ".join(faltantes)
            )

        base = reader.table_rows("base_de_datos")
        maestros = reader.table_rows("maestro_epp")
        trabajadores_master = reader.table_rows("maestro_trabajadores")
        proyectos_master = reader.table_rows("maestro_proyectos")
        proveedores_master = reader.table_rows("maestro_proveedores")
        fifo = reader.table_rows("movimientos_fifo")
        lotes = reader.table_rows("compras_epp")
        stock = reader.table_rows("tblStockActual")
        carga = reader.table_rows("tblCargaStockInicial")
        anulaciones = reader.table_rows("tblAnulaciones")
        matriz = matriz_requisitos(reader)

        # ---------------------------------------------------------
        # ESTRUCTURA GENERAL
        # ---------------------------------------------------------
        out("=" * 90)
        out("15.8.5.5A - PREFLIGHT EPP")
        out("=" * 90)
        out(f"BASE: {engine.url.database}")
        out(f"ARCHIVO: {archivo.name}")
        out(f"TAMANO: {archivo.stat().st_size} bytes")
        out(f"SHA256: {sha}")
        out()
        out("FUENTE EXCEL")
        out("-" * 90)
        out(f"Productos maestro: {len(maestros)}")
        out(f"Trabajadores maestro: {len(trabajadores_master)}")
        out(f"Proyectos maestro: {len(proyectos_master)}")
        out(f"Proveedores maestro: {len(proveedores_master)}")
        out(f"Filas base de datos: {len(base)}")
        out(f"Filas FIFO: {len(fifo)}")
        out(f"Lotes: {len(lotes)}")
        out(f"Productos stock: {len(stock)}")
        out(f"Filas carga inicial: {len(carga)}")
        out(f"Anulaciones: {len(anulaciones)}")
        out(f"Requisitos matriz detectados: {len(matriz)}")

        # ---------------------------------------------------------
        # PRODUCTOS / CATEGORÍAS
        # ---------------------------------------------------------
        master_by_code = {
            normalizar_texto(r.get("CÓDIGO")): r
            for r in maestros
            if texto(r.get("CÓDIGO"))
        }

        cat_productos = Counter()
        for r in maestros:
            cat_productos[normalizar_texto(r.get("CATEGORIA"))] += 1

        stock_by_code = {
            normalizar_texto(r.get("CODIGO")): r
            for r in stock
            if texto(r.get("CODIGO"))
        }

        cat_stock_qty = defaultdict(lambda: Decimal("0"))
        cat_stock_val = defaultdict(lambda: Decimal("0"))

        for r in stock:
            cat = normalizar_texto(r.get("CATEGORIA"))
            cat_stock_qty[cat] += decimal(
                r.get("STOCK_ACTUAL"), Decimal("0")
            ) or Decimal("0")
            cat_stock_val[cat] += decimal(
                r.get("VALOR_STOCK"), Decimal("0")
            ) or Decimal("0")

        out()
        out("CATEGORIAS DEL CATALOGO")
        out("-" * 90)
        for cat in sorted(cat_productos):
            out(
                f"{cat or '<VACIA>':35} "
                f"productos={cat_productos[cat]:3d} "
                f"stock={cat_stock_qty[cat]} "
                f"valor={cat_stock_val[cat]}"
            )

        categorias_generales = {
            cat
            for cat in cat_productos
            if cat in {"CARTEL", "AGUA"}
        }
        if categorias_generales:
            advertencias.append(
                "Existen categorías HSE generales que no corresponden "
                "a HSE-EPP/HSE-BOT/HSE-KIT: "
                + ", ".join(sorted(categorias_generales))
                + ". Deben tener destino explícito antes del APPLY."
            )

        # ---------------------------------------------------------
        # MATRIZ
        # ---------------------------------------------------------
        out()
        out("MATRIZ DE DOTACION")
        out("-" * 90)

        cargos = []
        for r in matriz:
            if r.get("cargo") and r["cargo"] not in cargos:
                cargos.append(r["cargo"])

        out(f"Cargos detectados: {len(cargos)}")
        for cargo in cargos:
            reqs = [r for r in matriz if r.get("cargo") == cargo]
            out(f"  - {cargo}: {len(reqs)} requisitos")

        sin_cargo = [r for r in matriz if not r.get("cargo")]
        if sin_cargo:
            bloqueantes.append(
                f"{len(sin_cargo)} filas de matriz tienen EPP pero no cargo."
            )

        vidas_no_parseadas = [
            r for r in matriz
            if r.get("vida")
            and (
                r.get("vida_valor") is None
                or r.get("vida_unidad") is None
            )
        ]
        if vidas_no_parseadas:
            bloqueantes.append(
                f"{len(vidas_no_parseadas)} vidas útiles de matriz "
                "no pudieron interpretarse."
            )

        tipos_matriz = defaultdict(set)
        for r in matriz:
            if r.get("cargo"):
                tipos_matriz[normalizar_texto(r["epp"])].add(
                    (
                        r.get("vida_valor"),
                        r.get("vida_unidad"),
                        r.get("vida"),
                    )
                )

        out()
        out("Tipos EPP únicos de matriz:")
        for tipo in sorted(tipos_matriz):
            vidas = sorted(
                {
                    v[2]
                    for v in tipos_matriz[tipo]
                    if v[2]
                }
            )
            out(
                f"  {tipo:30} vidas={'; '.join(vidas) or '-'}"
            )

        if vidas_no_parseadas:
            out()
            out("VIDAS NO INTERPRETADAS")
            for r in vidas_no_parseadas[:50]:
                out(
                    f"  fila={r['fila']} cargo={r.get('cargo')} "
                    f"epp={r.get('epp')} vida={r.get('vida')!r}"
                )

        # ---------------------------------------------------------
        # TRABAJADORES
        # ---------------------------------------------------------
        master_workers = {
            normalizar_texto(r.get("NOMBRE"))
            for r in trabajadores_master
            if texto(r.get("NOMBRE"))
        }
        hist_workers = {
            normalizar_texto(r.get("NOMBRE"))
            for r in base
            if texto(r.get("NOMBRE"))
        }

        pseudo_workers = sorted(
            w for w in master_workers
            if any(
                token in w
                for token in ("OFICINA ", "ALMACEN ", "ALMACÉN ")
            )
        )

        out()
        out("TRABAJADORES / DESTINATARIOS")
        out("-" * 90)
        out(f"Maestro actual únicos: {len(master_workers)}")
        out(f"Histórico únicos: {len(hist_workers)}")
        out(
            "Históricos no presentes en maestro actual: "
            f"{len(hist_workers - master_workers)}"
        )
        out(f"Destinatarios no-persona detectados: {len(pseudo_workers)}")
        for w in pseudo_workers:
            out(f"  - {w}")

        if pseudo_workers:
            advertencias.append(
                "El maestro de trabajadores contiene destinatarios no-persona "
                "(por ejemplo oficinas). No deben convertirse automáticamente "
                "en trabajadores."
            )

        # ---------------------------------------------------------
        # PROYECTOS
        # ---------------------------------------------------------
        master_projects = {
            normalizar_texto(r.get("PROYECTO"))
            for r in proyectos_master
            if texto(r.get("PROYECTO"))
        }
        hist_projects = {
            normalizar_texto(r.get("PROYECTO"))
            for r in base
            if texto(r.get("PROYECTO"))
        }

        out()
        out("PROYECTOS FUENTE")
        out("-" * 90)
        out(f"Maestro actual únicos: {len(master_projects)}")
        out(f"Usados históricamente: {len(hist_projects)}")
        out(
            "Históricos fuera del maestro actual: "
            f"{len(hist_projects - master_projects)}"
        )

        # ---------------------------------------------------------
        # INTEGRIDAD BASE / CÓDIGOS
        # ---------------------------------------------------------
        base_sin_codigo = [
            r for r in base
            if not texto(r.get("CODIGO"))
        ]
        base_codigo_desconocido = [
            r for r in base
            if texto(r.get("CODIGO"))
            and normalizar_texto(r.get("CODIGO")) not in master_by_code
        ]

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

        base_fifo = [
            r for r in base
            if normalizar_texto(r.get("ID_ENTREGA")) in fifo_ids
        ]
        base_anulada = [
            r for r in base
            if normalizar_texto(r.get("ID_ENTREGA")) in anulados_ids
        ]
        base_historica = [
            r for r in base
            if normalizar_texto(r.get("ID_ENTREGA")) not in fifo_ids
            and normalizar_texto(r.get("ID_ENTREGA")) not in anulados_ids
        ]

        if base_sin_codigo:
            incidencias_historicas.append(
                f"{len(base_sin_codigo)} filas de historial sin CODIGO."
            )
        if base_codigo_desconocido:
            incidencias_historicas.append(
                f"{len(base_codigo_desconocido)} filas de historial usan "
                "códigos ausentes del maestro actual."
            )

        actuales_sin_codigo = [
            r for r in base_fifo
            if not texto(r.get("CODIGO"))
        ]
        actuales_codigo_desconocido = [
            r for r in base_fifo
            if texto(r.get("CODIGO"))
            and normalizar_texto(r.get("CODIGO")) not in master_by_code
        ]

        if actuales_sin_codigo:
            bloqueantes.append(
                f"{len(actuales_sin_codigo)} entregas vinculadas a FIFO "
                "no tienen código."
            )
        if actuales_codigo_desconocido:
            bloqueantes.append(
                f"{len(actuales_codigo_desconocido)} entregas vinculadas "
                "a FIFO usan códigos fuera del maestro."
            )

        out()
        out("HISTORIAL DE ENTREGAS")
        out("-" * 90)
        out(f"Filas totales: {len(base)}")
        out(f"Filas vinculadas a FIFO vigente: {len(base_fifo)}")
        out(f"Filas anuladas detectadas: {len(base_anulada)}")
        out(f"Filas históricas sin FIFO: {len(base_historica)}")
        out(f"Filas sin código: {len(base_sin_codigo)}")
        out(f"Filas con código fuera del maestro: {len(base_codigo_desconocido)}")

        if base_sin_codigo:
            out()
            out("MUESTRA HISTORIAL SIN CODIGO")
            for r in base_sin_codigo[:20]:
                out(
                    f"  fila={r['_excel_row']} "
                    f"id={texto(r.get('ID_ENTREGA'))} "
                    f"nombre={texto(r.get('NOMBRE'))} "
                    f"epp={texto(r.get('EPP'))} "
                    f"fecha={r.get('FECHA')} "
                    f"costo={r.get('COSTO_TOTAL')}"
                )

        if base_codigo_desconocido:
            out()
            out("CODIGOS HISTORICOS FUERA DEL MAESTRO")
            for codigo_ in sorted({
                texto(r.get("CODIGO"))
                for r in base_codigo_desconocido
            }):
                cantidad = sum(
                    1 for r in base_codigo_desconocido
                    if texto(r.get("CODIGO")) == codigo_
                )
                out(f"  {codigo_}: {cantidad} filas")

        # Costos históricamente muy altos: solo señal, no corrección.
        costos_altos = [
            r for r in base
            if (
                decimal(r.get("COSTO_TOTAL"), Decimal("0"))
                or Decimal("0")
            ) >= Decimal("1000")
        ]
        if costos_altos:
            incidencias_historicas.append(
                f"{len(costos_altos)} filas tienen COSTO_TOTAL >= 1000; "
                "se conservarán como incidencia hasta revisión."
            )
            out()
            out("COSTOS HISTORICOS >= 1000")
            for r in costos_altos[:30]:
                out(
                    f"  fila={r['_excel_row']} "
                    f"id={texto(r.get('ID_ENTREGA'))} "
                    f"codigo={texto(r.get('CODIGO')) or '<VACIO>'} "
                    f"epp={texto(r.get('EPP'))} "
                    f"costo={r.get('COSTO_TOTAL')}"
                )

        # ---------------------------------------------------------
        # FIFO VS BASE
        # ---------------------------------------------------------
        base_qty = defaultdict(lambda: Decimal("0"))
        for r in base:
            key = (
                normalizar_texto(r.get("ID_ENTREGA")),
                normalizar_texto(r.get("CODIGO")),
            )
            base_qty[key] += decimal(
                r.get("CANTIDAD"), Decimal("0")
            ) or Decimal("0")

        fifo_qty = defaultdict(lambda: Decimal("0"))
        fifo_cost = defaultdict(lambda: Decimal("0"))
        for r in fifo:
            key = (
                normalizar_texto(r.get("ID_ENTREGA")),
                normalizar_texto(r.get("CODIGO")),
            )
            fifo_qty[key] += decimal(
                r.get("CANTIDAD"), Decimal("0")
            ) or Decimal("0")
            fifo_cost[key] += decimal(
                r.get("COSTO_TOTAL"), Decimal("0")
            ) or Decimal("0")

        fifo_diff = []
        for key, qty in fifo_qty.items():
            if base_qty.get(key, Decimal("0")) != qty:
                fifo_diff.append(
                    (key, base_qty.get(key, Decimal("0")), qty)
                )

        fifo_keys_sin_base = [
            key for key in fifo_qty
            if key not in base_qty
        ]

        if fifo_diff:
            bloqueantes.append(
                f"{len(fifo_diff)} claves ID_ENTREGA/CODIGO "
                "no cuadran entre base y FIFO."
            )
        if fifo_keys_sin_base:
            bloqueantes.append(
                f"{len(fifo_keys_sin_base)} consumos FIFO no tienen "
                "detalle correspondiente en base de datos."
            )

        out()
        out("RECONCILIACION FIFO")
        out("-" * 90)
        out(f"Filas FIFO: {len(fifo)}")
        out(f"IDs FIFO únicos: {len(fifo_ids)}")
        out(
            "Cantidad total FIFO: "
            f"{sum(fifo_qty.values(), Decimal('0'))}"
        )
        out(f"Diferencias FIFO vs base: {len(fifo_diff)}")
        out(f"FIFO sin base: {len(fifo_keys_sin_base)}")

        # IDs E* en base que no están en FIFO ni anulados.
        ids_e_no_fifo = sorted({
            normalizar_texto(r.get("ID_ENTREGA"))
            for r in base
            if normalizar_texto(r.get("ID_ENTREGA")).startswith("E")
            and normalizar_texto(r.get("ID_ENTREGA")) not in fifo_ids
            and normalizar_texto(r.get("ID_ENTREGA")) not in anulados_ids
        })
        if ids_e_no_fifo:
            advertencias.append(
                f"{len(ids_e_no_fifo)} IDs tipo E* están en base pero "
                "no aparecen en FIFO ni en anulaciones."
            )
            out("IDs E* SIN FIFO/ANULACION:")
            out("  " + ", ".join(ids_e_no_fifo))

        # ---------------------------------------------------------
        # LOTES VS FIFO
        # ---------------------------------------------------------
        fifo_por_lote = agrupar_suma(fifo, "ID_LOTE", "CANTIDAD")
        lote_diff = []

        for r in lotes:
            lid = texto(r.get("ID_LOTE"))
            ingreso = decimal(r.get("CANTIDAD_INGRESO"), Decimal("0"))
            salida_excel = decimal(r.get("CANTIDAD_SALIDA"), Decimal("0"))
            saldo = decimal(r.get("SALDO_LOTE"), Decimal("0"))
            consumido = fifo_por_lote.get(lid, Decimal("0"))

            if ingreso != (salida_excel + saldo):
                lote_diff.append(
                    (lid, "ingreso != salida + saldo", ingreso, salida_excel, saldo)
                )
            if salida_excel != consumido:
                lote_diff.append(
                    (lid, "salida != FIFO", salida_excel, consumido, saldo)
                )

        if lote_diff:
            bloqueantes.append(
                f"{len(lote_diff)} diferencias de reconciliación en lotes."
            )

        origen_lotes = Counter(
            normalizar_texto(r.get("PROVEEDOR"))
            for r in lotes
        )

        out()
        out("LOTES")
        out("-" * 90)
        out(f"Lotes totales: {len(lotes)}")
        for origen, cantidad_ in sorted(origen_lotes.items()):
            out(f"  {origen or '<VACIO>'}: {cantidad_}")
        out(f"Diferencias lote/FIFO: {len(lote_diff)}")

        # ---------------------------------------------------------
        # STOCK VS SALDOS DE LOTES
        # ---------------------------------------------------------
        lot_stock_qty = defaultdict(lambda: Decimal("0"))
        lot_stock_val = defaultdict(lambda: Decimal("0"))

        for r in lotes:
            codigo_ = normalizar_texto(r.get("CODIGO"))
            saldo = decimal(r.get("SALDO_LOTE"), Decimal("0"))
            costo = decimal(r.get("COSTO_UNITARIO"), Decimal("0"))
            lot_stock_qty[codigo_] += saldo
            lot_stock_val[codigo_] += saldo * costo

        stock_diff = []
        stock_value_diff = []

        for r in stock:
            codigo_ = normalizar_texto(r.get("CODIGO"))
            qty_excel = decimal(r.get("STOCK_ACTUAL"), Decimal("0"))
            val_excel = decimal(r.get("VALOR_STOCK"), Decimal("0"))
            qty_lotes = lot_stock_qty.get(codigo_, Decimal("0"))
            val_lotes = lot_stock_val.get(codigo_, Decimal("0"))

            if qty_excel != qty_lotes:
                stock_diff.append((codigo_, qty_excel, qty_lotes))

            # El libro trabaja a centavos en el valor total.
            if val_excel.quantize(Decimal("0.01")) != val_lotes.quantize(Decimal("0.01")):
                stock_value_diff.append((codigo_, val_excel, val_lotes))

        stock_total = sum(
            (
                decimal(r.get("STOCK_ACTUAL"), Decimal("0"))
                or Decimal("0")
            )
            for r in stock
        )
        valor_total = sum(
            (
                decimal(r.get("VALOR_STOCK"), Decimal("0"))
                or Decimal("0")
            )
            for r in stock
        )
        lotes_total = sum(lot_stock_qty.values(), Decimal("0"))
        lotes_valor = sum(lot_stock_val.values(), Decimal("0"))

        if stock_diff:
            bloqueantes.append(
                f"{len(stock_diff)} productos no cuadran entre stock actual "
                "y saldo de lotes."
            )
        if stock_value_diff:
            bloqueantes.append(
                f"{len(stock_value_diff)} productos no cuadran en valorización "
                "stock vs lotes."
            )

        out()
        out("RECONCILIACION STOCK")
        out("-" * 90)
        out(f"Stock Excel: {stock_total}")
        out(f"Stock por lotes: {lotes_total}")
        out(f"Valor Excel: {valor_total.quantize(Decimal('0.01'))}")
        out(f"Valor por lotes: {lotes_valor.quantize(Decimal('0.01'))}")
        out(f"Diferencias cantidad: {len(stock_diff)}")
        out(f"Diferencias valor: {len(stock_value_diff)}")

        # ---------------------------------------------------------
        # ANULACIONES
        # ---------------------------------------------------------
        out()
        out("ANULACIONES")
        out("-" * 90)
        out(f"Registros: {len(anulaciones)}")
        for r in anulaciones:
            eid = normalizar_texto(r.get("ID_ENTREGA"))
            out(
                f"  {eid}: trabajador={texto(r.get('TRABAJADOR'))} "
                f"codigo={texto(r.get('CODIGO'))} "
                f"cantidad={r.get('CANTIDAD_ORIGINAL')} "
                f"devuelta={r.get('CANTIDAD_DEVUELTA')} "
                f"motivo={texto(r.get('MOTIVO'))} "
                f"en_base={'SI' if eid in {normalizar_texto(x.get('ID_ENTREGA')) for x in base} else 'NO'} "
                f"en_fifo={'SI' if eid in fifo_ids else 'NO'}"
            )

        # ---------------------------------------------------------
        # DESTINO POSTGRESQL
        # ---------------------------------------------------------
        insp = inspect(engine)

        out()
        out("DESTINO POSTGRESQL")
        out("-" * 90)

        tablas_destino = [
            "cargos",
            "trabajadores",
            "tipos_epp",
            "productos_epp",
            "matrices_epp",
            "matriz_epp_detalles",
            "entregas_epp",
            "entregas_epp_detalles",
        ]

        with engine.connect() as conn:
            for tabla in tablas_destino:
                if tabla not in insp.get_table_names():
                    bloqueantes.append(
                        f"No existe tabla destino {tabla}."
                    )
                    out(f"{tabla:28} NO EXISTE")
                    continue

                total = conn.execute(
                    sql_text(f'SELECT COUNT(*) FROM "{tabla}"')
                ).scalar_one()
                out(f"{tabla:28} {total}")

            refs_epp = 0
            imports_epp = 0

            if "importacion_referencias" in insp.get_table_names():
                refs_epp = conn.execute(
                    sql_text(
                        """
                        SELECT COUNT(*)
                        FROM importacion_referencias
                        WHERE fuente = 'EPP'
                        """
                    )
                ).scalar_one()

            if "importaciones_archivo" in insp.get_table_names():
                imports_epp = conn.execute(
                    sql_text(
                        """
                        SELECT COUNT(*)
                        FROM importaciones_archivo
                        WHERE fuente = 'EPP'
                        """
                    )
                ).scalar_one()

            out(f"{'referencias EPP':28} {refs_epp}")
            out(f"{'importaciones EPP':28} {imports_epp}")

            if "almacenes" in insp.get_table_names():
                almacenes = conn.execute(
                    sql_text(
                        """
                        SELECT id, codigo, nombre, activo
                        FROM almacenes
                        WHERE codigo LIKE 'HSE-%'
                        ORDER BY id
                        """
                    )
                ).mappings().all()

                out()
                out("ALMACENES HSE")
                for a in almacenes:
                    movimientos = conn.execute(
                        sql_text(
                            """
                            SELECT COUNT(*)
                            FROM movimientos
                            WHERE almacen_id = :id
                            """
                        ),
                        {"id": a["id"]},
                    ).scalar_one()

                    lotes_bd = conn.execute(
                        sql_text(
                            """
                            SELECT COUNT(*)
                            FROM lotes
                            WHERE almacen_id = :id
                            """
                        ),
                        {"id": a["id"]},
                    ).scalar_one()

                    stock_bd = conn.execute(
                        sql_text(
                            """
                            SELECT COALESCE(SUM(cantidad), 0)
                            FROM stock_almacen
                            WHERE almacen_id = :id
                            """
                        ),
                        {"id": a["id"]},
                    ).scalar_one()

                    out(
                        f"  {a['codigo']}: movimientos={movimientos}, "
                        f"lotes={lotes_bd}, stock={stock_bd}"
                    )

        # ---------------------------------------------------------
        # PROYECTOS EXCEL VS BD
        # ---------------------------------------------------------
        with engine.connect() as conn:
            proyectos_bd = {
                normalizar_texto(r["nombre"]): r["nombre"]
                for r in conn.execute(
                    sql_text(
                        "SELECT nombre FROM proyectos"
                    )
                ).mappings()
            }

        proyectos_master_no_bd = sorted(
            p for p in master_projects
            if p not in proyectos_bd
        )
        proyectos_hist_no_bd = sorted(
            p for p in hist_projects
            if p not in proyectos_bd
        )

        out()
        out("MAPEO PROYECTOS CONTRA BD")
        out("-" * 90)
        out(
            "Proyectos maestro EPP sin coincidencia normalizada en BD: "
            f"{len(proyectos_master_no_bd)}"
        )
        for p in proyectos_master_no_bd:
            out(f"  - {p}")

        out(
            "Proyectos históricos EPP sin coincidencia normalizada en BD: "
            f"{len(proyectos_hist_no_bd)}"
        )
        if len(proyectos_hist_no_bd) <= 120:
            for p in proyectos_hist_no_bd:
                out(f"  - {p}")

        if proyectos_master_no_bd:
            advertencias.append(
                "Hay proyectos del maestro EPP sin correspondencia exacta "
                "normalizada en proyectos de PostgreSQL. No se hará fuzzy merge "
                "automático."
            )

        # ---------------------------------------------------------
        # RESUMEN
        # ---------------------------------------------------------
        out()
        out("=" * 90)
        out("INCIDENCIAS HISTORICAS NO BLOQUEANTES")
        out("=" * 90)
        if incidencias_historicas:
            for i, item in enumerate(incidencias_historicas, 1):
                out(f"{i}. {item}")
        else:
            out("0")

        out()
        out("=" * 90)
        out("ADVERTENCIAS / DECISIONES PENDIENTES")
        out("=" * 90)
        if advertencias:
            for i, item in enumerate(advertencias, 1):
                out(f"{i}. {item}")
        else:
            out("0")

        out()
        out("=" * 90)
        out("BLOQUEANTES PARA APPLY")
        out("=" * 90)
        if bloqueantes:
            for i, item in enumerate(bloqueantes, 1):
                out(f"{i}. {item}")
        else:
            out("0")

        out()
        out("=" * 90)
        if bloqueantes:
            out("PREFLIGHT EPP: REQUIERE CORRECCION ANTES DE APPLY")
        else:
            out("PREFLIGHT EPP: FUENTE TRANSACCIONAL RECONCILIADA")
            out("NO SE MODIFICO POSTGRESQL")
        out("=" * 90)

        reporte = Path(args.report)
        reporte.write_text(
            "\n".join(lineas) + "\n",
            encoding="utf-8",
        )

        # Consola: resumen suficientemente corto.
        print("\n".join(lineas[-70:]))
        print()
        print(f"REPORTE COMPLETO: {reporte.resolve()}")
        print(f"TAMANO REPORTE: {reporte.stat().st_size} bytes")

    finally:
        reader.close()


if __name__ == "__main__":
    main()
