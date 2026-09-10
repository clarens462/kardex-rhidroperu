from __future__ import annotations

import argparse
import hashlib
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path


# =========================================================
# IMPORTAR BACKEND
# =========================================================

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(ROOT),
    )


from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.connection import engine
from app.services.integridad import (
    validar_integridad_kardex,
)


# =========================================================
# CONSTANTES XLSX / XLSM
# =========================================================

NS_MAIN = (
    "http://schemas.openxmlformats.org/"
    "spreadsheetml/2006/main"
)

NS_REL_DOC = (
    "http://schemas.openxmlformats.org/"
    "officeDocument/2006/relationships"
)

NS_REL_PKG = (
    "http://schemas.openxmlformats.org/"
    "package/2006/relationships"
)

TOL = Decimal("0.0001")
TOL_VALOR = Decimal("0.02")


# =========================================================
# NORMALIZADORES
# =========================================================


def texto(valor) -> str:

    if valor is None:
        return ""

    return " ".join(
        str(valor)
        .strip()
        .split()
    )


def normalizar(valor) -> str:

    return texto(
        valor
    ).upper()

def normalizar_comparable(
    valor,
) -> str:
    """
    Normaliza textos para comparaciones de
    campos descriptivos provenientes de Excel.

    Ejemplo:
        6
        6.0
        6.000
    se consideran equivalentes.

    NO usar para códigos, documentos o IDs,
    porque allí los ceros pueden ser significativos.
    """

    s = normalizar(
        valor
    )

    if not s:
        return ""

    if re.fullmatch(
        r"[+-]?\d+(?:\.\d+)?",
        s,
    ):

        try:

            numero = Decimal(
                s
            )

            if (
                numero
                == numero.to_integral_value()
            ):
                return str(
                    int(numero)
                )

            return format(
                numero.normalize(),
                "f",
            )

        except Exception:
            pass

    return s

def codigo(valor) -> str:

    s = texto(
        valor
    )

    if not s:
        return ""

    if re.fullmatch(
        r"[+-]?\d+(?:\.0+)?",
        s,
    ):
        return str(
            int(
                Decimal(s)
            )
        )

    return s


def decimal_o_cero(
    valor,
) -> Decimal:

    s = texto(
        valor
    )

    if not s:
        return Decimal("0")

    return Decimal(s)


def decimal_opcional(
    valor,
) -> Decimal | None:

    s = texto(
        valor
    )

    if not s:
        return None

    return Decimal(s)


def excel_datetime(
    valor,
) -> datetime | None:

    s = texto(
        valor
    )

    if not s:
        return None

    return (
        datetime(
            1899,
            12,
            30,
        )
        + timedelta(
            days=float(
                Decimal(s)
            )
        )
    )


def excel_date(
    valor,
):

    dt = excel_datetime(
        valor
    )

    if dt is None:
        return None

    return dt.date()


def igual_decimal(
    a,
    b,
    tolerancia=TOL,
) -> bool:

    if (
        a is None
        and b is None
    ):
        return True

    if (
        a is None
        or b is None
    ):
        return False

    return (
        abs(
            Decimal(a)
            - Decimal(b)
        )
        <= tolerancia
    )


# =========================================================
# LECTOR NATIVO XLSX/XLSM
#
# Solo lectura.
#
# No modifica el Excel.
# No requiere Excel instalado.
# No ejecuta macros.
# =========================================================


def col_indice(
    ref: str,
) -> int:

    match = re.match(
        r"([A-Z]+)",
        ref,
    )

    if not match:
        raise ValueError(
            "Referencia de celda "
            f"invalida: {ref}"
        )

    total = 0

    for ch in match.group(1):

        total = (
            total * 26
            + (
                ord(ch)
                - 64
            )
        )

    return total - 1


class XlsxXmlReader:

    def __init__(
        self,
        ruta: Path,
    ):

        self.ruta = ruta

        self.zf = zipfile.ZipFile(
            ruta
        )

        self.shared_strings: list[
            str
        ] = []

        # ---------------------------------------------
        # SHARED STRINGS
        # ---------------------------------------------

        if (
            "xl/sharedStrings.xml"
            in self.zf.namelist()
        ):

            root = ET.fromstring(
                self.zf.read(
                    "xl/sharedStrings.xml"
                )
            )

            for si in root.findall(
                f"{{{NS_MAIN}}}si"
            ):

                valor_texto = "".join(
                    nodo.text or ""
                    for nodo
                    in si.iter(
                        f"{{{NS_MAIN}}}t"
                    )
                )

                self.shared_strings.append(
                    valor_texto
                )

        # ---------------------------------------------
        # WORKBOOK
        # ---------------------------------------------

        workbook = ET.fromstring(
            self.zf.read(
                "xl/workbook.xml"
            )
        )

        rels_root = ET.fromstring(
            self.zf.read(
                "xl/_rels/"
                "workbook.xml.rels"
            )
        )

        relaciones = {
            nodo.attrib["Id"]:
            nodo.attrib["Target"]
            for nodo
            in rels_root.findall(
                f"{{{NS_REL_PKG}}}"
                "Relationship"
            )
        }

        self.sheets: dict[
            str,
            str,
        ] = {}

        sheets = workbook.find(
            f"{{{NS_MAIN}}}sheets"
        )

        if sheets is None:
            raise ValueError(
                "El archivo no "
                "contiene hojas."
            )

        for sheet in sheets:

            rid = sheet.attrib[
                f"{{{NS_REL_DOC}}}id"
            ]

            target = relaciones[
                rid
            ]

            if target.startswith(
                "/"
            ):
                destino = (
                    target.lstrip(
                        "/"
                    )
                )

            else:
                destino = (
                    posixpath.normpath(
                        posixpath.join(
                            "xl",
                            target,
                        )
                    )
                )

            self.sheets[
                sheet.attrib["name"]
            ] = destino

    def close(
        self,
    ):

        self.zf.close()

    def filas(
        self,
        nombre_hoja: str,
    ) -> dict[int, list]:

        if (
            nombre_hoja
            not in self.sheets
        ):
            raise ValueError(
                "Falta la hoja "
                f"requerida: "
                f"{nombre_hoja}"
            )

        root = ET.fromstring(
            self.zf.read(
                self.sheets[
                    nombre_hoja
                ]
            )
        )

        sheet_data = root.find(
            f"{{{NS_MAIN}}}"
            "sheetData"
        )

        if sheet_data is None:
            return {}

        salida: dict[
            int,
            list,
        ] = {}

        for row in sheet_data.findall(
            f"{{{NS_MAIN}}}row"
        ):

            numero = int(
                row.attrib["r"]
            )

            celdas: dict[
                int,
                object,
            ] = {}

            for cell in row.findall(
                f"{{{NS_MAIN}}}c"
            ):

                ref = cell.attrib.get(
                    "r",
                    "",
                )

                idx = col_indice(
                    ref
                )

                tipo = cell.attrib.get(
                    "t"
                )

                if (
                    tipo
                    == "inlineStr"
                ):

                    inline = (
                        cell.find(
                            f"{{{NS_MAIN}}}is"
                        )
                    )

                    if (
                        inline
                        is not None
                    ):

                        valor_celda = "".join(
                            nodo.text or ""
                            for nodo
                            in inline.iter(
                                f"{{{NS_MAIN}}}t"
                            )
                        )

                    else:
                        valor_celda = ""

                else:

                    v = cell.find(
                        f"{{{NS_MAIN}}}v"
                    )

                    raw = (
                        v.text
                        if v is not None
                        else None
                    )

                    if raw is None:

                        valor_celda = None

                    elif tipo == "s":

                        valor_celda = (
                            self.shared_strings[
                                int(raw)
                            ]
                        )

                    elif tipo == "b":

                        valor_celda = (
                            raw == "1"
                        )

                    else:

                        valor_celda = raw

                celdas[
                    idx
                ] = valor_celda

            max_idx = max(
                celdas.keys(),
                default=-1,
            )

            fila = (
                [None]
                * (
                    max_idx + 1
                )
            )

            for (
                idx,
                valor_celda,
            ) in celdas.items():

                fila[
                    idx
                ] = valor_celda

            salida[
                numero
            ] = fila

        return salida


def valor(
    fila: list,
    idx: int,
):

    if idx >= len(
        fila
    ):
        return None

    return fila[
        idx
    ]


# =========================================================
# HASH ARCHIVO
# =========================================================


def hash_archivo(
    ruta: Path,
) -> str:

    h = hashlib.sha256()

    with ruta.open(
        "rb"
    ) as f:

        for bloque in iter(
            lambda: f.read(
                1024 * 1024
            ),
            b"",
        ):
            h.update(
                bloque
            )

    return h.hexdigest()


# =========================================================
# CLAVE ESTABLE DE CABECERA
# =========================================================


def clave_cabecera(
    row: dict,
) -> tuple:

    return (
        normalizar(
            row["tipo"]
        ),
        row[
            "fecha"
        ].isoformat(),
        normalizar(
            row["proyecto"]
        ),
        normalizar(
            row["proveedor"]
        ),
        normalizar(
            row[
                "tipo_documento"
            ]
        ),
        normalizar(
            row[
                "numero_documento"
            ]
        ),
    )


def legacy_cabecera(
    clave: tuple,
) -> str:

    canon = "|".join(
        clave
    )

    digest = hashlib.sha256(
        canon.encode(
            "utf-8"
        )
    ).hexdigest()

    return (
        "HDR-"
        + digest[:40]
    )


# =========================================================
# CARGAR KARDEX
# =========================================================


def cargar_excel(
    ruta: Path,
) -> dict:

    reader = XlsxXmlReader(
        ruta
    )

    try:

        requeridas = {
            "MAESTROS",
            "STOCK",
            "MOVIMIENTOS",
            "LOTES",
            "CONSUMO_FIFO",
        }

        faltantes = (
            requeridas
            - set(
                reader.sheets
            )
        )

        if faltantes:

            raise ValueError(
                "Faltan hojas requeridas: "
                + ", ".join(
                    sorted(
                        faltantes
                    )
                )
            )

        maestros = reader.filas(
            "MAESTROS"
        )

        movimientos_raw = (
            reader.filas(
                "MOVIMIENTOS"
            )
        )

        lotes_raw = (
            reader.filas(
                "LOTES"
            )
        )

        fifo_raw = (
            reader.filas(
                "CONSUMO_FIFO"
            )
        )

        stock_raw = (
            reader.filas(
                "STOCK"
            )
        )

        # =================================================
        # MAESTROS
        # =================================================

        proyectos = []
        productos = []
        proveedores = []

        for n in sorted(
            maestros
        ):

            if n < 5:
                continue

            fila = maestros[
                n
            ]

            # -----------------------------------------
            # PROYECTOS A:B
            # -----------------------------------------

            if texto(
                valor(
                    fila,
                    0,
                )
            ):

                proyectos.append(
                    {
                        "nombre":
                            texto(
                                valor(
                                    fila,
                                    0,
                                )
                            ),
                        "estado":
                            normalizar(
                                valor(
                                    fila,
                                    1,
                                )
                            )
                            or "ACTIVO",
                    }
                )

            # -----------------------------------------
            # PRODUCTOS D:G
            # -----------------------------------------

            if texto(
                valor(
                    fila,
                    3,
                )
            ):

                productos.append(
                    {
                        "codigo":
                            codigo(
                                valor(
                                    fila,
                                    3,
                                )
                            ),
                        "descripcion":
                            texto(
                                valor(
                                    fila,
                                    4,
                                )
                            ),
                        "marca":
                            texto(
                                valor(
                                    fila,
                                    5,
                                )
                            )
                            or None,
                        "unidad":
                            texto(
                                valor(
                                    fila,
                                    6,
                                )
                            ),
                    }
                )

            # -----------------------------------------
            # PROVEEDORES I:K
            # -----------------------------------------

            if texto(
                valor(
                    fila,
                    8,
                )
            ):

                proveedores.append(
                    {
                        "razon_social":
                            texto(
                                valor(
                                    fila,
                                    8,
                                )
                            ),
                        "ruc":
                            codigo(
                                valor(
                                    fila,
                                    9,
                                )
                            )
                            or None,
                        "estado":
                            normalizar(
                                valor(
                                    fila,
                                    10,
                                )
                            )
                            or "ACTIVO",
                    }
                )

        # =================================================
        # MOVIMIENTOS
        # =================================================

        movimientos = []

        for n in sorted(
            movimientos_raw
        ):

            if n < 5:
                continue

            fila = (
                movimientos_raw[
                    n
                ]
            )

            legacy = texto(
                valor(
                    fila,
                    0,
                )
            )

            if not legacy:
                continue

            movimientos.append(
                {
                    "fila_excel":
                        n,

                    "legacy_id":
                        legacy,

                    "fecha":
                        excel_date(
                            valor(
                                fila,
                                1,
                            )
                        ),

                    "tipo":
                        normalizar(
                            valor(
                                fila,
                                2,
                            )
                        ),

                    "proyecto":
                        texto(
                            valor(
                                fila,
                                3,
                            )
                        )
                        or None,

                    "proveedor":
                        texto(
                            valor(
                                fila,
                                4,
                            )
                        )
                        or None,

                    "tipo_documento":
                        texto(
                            valor(
                                fila,
                                5,
                            )
                        )
                        or None,

                    "numero_documento":
                        codigo(
                            valor(
                                fila,
                                6,
                            )
                        )
                        or None,

                    "codigo":
                        codigo(
                            valor(
                                fila,
                                7,
                            )
                        ),

                    "descripcion":
                        texto(
                            valor(
                                fila,
                                8,
                            )
                        ),

                    "marca":
                        texto(
                            valor(
                                fila,
                                9,
                            )
                        )
                        or None,

                    "unidad":
                        texto(
                            valor(
                                fila,
                                10,
                            )
                        ),

                    "id_lote":
                        texto(
                            valor(
                                fila,
                                11,
                            )
                        )
                        or None,

                    "cantidad":
                        decimal_o_cero(
                            valor(
                                fila,
                                12,
                            )
                        ),

                    "cantidad_neta":
                        decimal_opcional(
                            valor(
                                fila,
                                13,
                            )
                        ),

                    "usuario":
                        texto(
                            valor(
                                fila,
                                14,
                            )
                        )
                        or None,

                    "fecha_registro":
                        excel_datetime(
                            valor(
                                fila,
                                15,
                            )
                        ),

                    "observacion":
                        texto(
                            valor(
                                fila,
                                16,
                            )
                        )
                        or None,

                    "costo_unitario":
                        decimal_opcional(
                            valor(
                                fila,
                                17,
                            )
                        ),

                    "costo_total":
                        decimal_opcional(
                            valor(
                                fila,
                                18,
                            )
                        ),

                    "metodo":
                        texto(
                            valor(
                                fila,
                                19,
                            )
                        )
                        or None,
                }
            )

        # =================================================
        # LOTES
        # =================================================

        lotes = []

        for n in sorted(
            lotes_raw
        ):

            if n < 2:
                continue

            fila = lotes_raw[
                n
            ]

            legacy = texto(
                valor(
                    fila,
                    0,
                )
            )

            if not legacy:
                continue

            lotes.append(
                {
                    "fila_excel":
                        n,

                    "legacy_id":
                        legacy,

                    "fecha_entrada":
                        excel_date(
                            valor(
                                fila,
                                1,
                            )
                        ),

                    "tipo_entrada":
                        normalizar(
                            valor(
                                fila,
                                2,
                            )
                        ),

                    "codigo":
                        codigo(
                            valor(
                                fila,
                                3,
                            )
                        ),

                    "descripcion":
                        texto(
                            valor(
                                fila,
                                4,
                            )
                        ),

                    "marca":
                        texto(
                            valor(
                                fila,
                                5,
                            )
                        )
                        or None,

                    "unidad":
                        texto(
                            valor(
                                fila,
                                6,
                            )
                        ),

                    "documento":
                        codigo(
                            valor(
                                fila,
                                7,
                            )
                        )
                        or None,

                    "referencia":
                        texto(
                            valor(
                                fila,
                                8,
                            )
                        )
                        or None,

                    "cantidad_inicial":
                        decimal_o_cero(
                            valor(
                                fila,
                                9,
                            )
                        ),

                    "cantidad_disponible":
                        decimal_o_cero(
                            valor(
                                fila,
                                10,
                            )
                        ),

                    "costo_unitario":
                        decimal_o_cero(
                            valor(
                                fila,
                                11,
                            )
                        ),

                    "id_movimiento_origen":
                        texto(
                            valor(
                                fila,
                                13,
                            )
                        )
                        or None,
                }
            )

        # =================================================
        # CONSUMO FIFO
        # =================================================

        fifo = []

        for n in sorted(
            fifo_raw
        ):

            if n < 2:
                continue

            fila = fifo_raw[
                n
            ]

            legacy = texto(
                valor(
                    fila,
                    0,
                )
            )

            if not legacy:
                continue

            fifo.append(
                {
                    "fila_excel":
                        n,

                    "legacy_id":
                        legacy,

                    "movimiento_legacy_id":
                        texto(
                            valor(
                                fila,
                                1,
                            )
                        ),

                    "fecha":
                        excel_date(
                            valor(
                                fila,
                                2,
                            )
                        ),

                    "proyecto":
                        texto(
                            valor(
                                fila,
                                3,
                            )
                        )
                        or None,

                    "numero_guia":
                        codigo(
                            valor(
                                fila,
                                4,
                            )
                        )
                        or None,

                    "codigo":
                        codigo(
                            valor(
                                fila,
                                5,
                            )
                        ),

                    "descripcion":
                        texto(
                            valor(
                                fila,
                                6,
                            )
                        ),

                    "marca":
                        texto(
                            valor(
                                fila,
                                7,
                            )
                        )
                        or None,

                    "unidad":
                        texto(
                            valor(
                                fila,
                                8,
                            )
                        ),

                    "lote_legacy_id":
                        texto(
                            valor(
                                fila,
                                9,
                            )
                        ),

                    "cantidad":
                        decimal_o_cero(
                            valor(
                                fila,
                                10,
                            )
                        ),

                    "costo_unitario":
                        decimal_o_cero(
                            valor(
                                fila,
                                11,
                            )
                        ),

                    "costo_total":
                        decimal_o_cero(
                            valor(
                                fila,
                                12,
                            )
                        ),

                    "metodo":
                        texto(
                            valor(
                                fila,
                                13,
                            )
                        )
                        or "FIFO",
                }
            )

        # =================================================
        # STOCK
        # =================================================

        codigos_productos_maestro = {
            p["codigo"]
            for p in productos
        }

        stock = {}

        for n in sorted(
            stock_raw
        ):

            if n < 5:
                continue

            fila = stock_raw[
                n
            ]

            cod = codigo(
                valor(
                    fila,
                    0,
                )
            )

            if not cod:
                continue

            # -----------------------------------------
            # Ignorar notas informativas ubicadas
            # debajo de la tabla STOCK.
            #
            # Un producto real de STOCK debe existir
            # también en MAESTROS.
            # -----------------------------------------

            if (
                cod
                not in codigos_productos_maestro
            ):

                resto_fila = [
                    texto(
                        valor(
                            fila,
                            idx,
                        )
                    )
                    for idx in (
                        1,
                        2,
                        3,
                        9,
                        14,
                    )
                ]

                if not any(
                    resto_fila
                ):
                    continue

                raise ValueError(
                    "STOCK contiene un registro "
                    "que no existe en MAESTROS: "
                    f"{cod} "
                    f"(fila {n})"
                )
            try:

                cantidad_stock = (
                    decimal_o_cero(
                        valor(
                            fila,
                            9,
                        )
                    )
                )

                valor_stock = (
                    decimal_o_cero(
                        valor(
                            fila,
                            14,
                        )
                    )
                )

            except Exception:

                continue

            stock[
                cod
            ] = {
                "cantidad":
                    cantidad_stock,
                "valor":
                    valor_stock,
            }

        return {
            "proyectos":
                proyectos,
            "productos":
                productos,
            "proveedores":
                proveedores,
            "movimientos":
                movimientos,
            "lotes":
                lotes,
            "fifo":
                fifo,
            "stock":
                stock,
        }

    finally:

        reader.close()


# =========================================================
# MAIN
# =========================================================


def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "Preflight incremental "
            "del Kardex RHIDROPERU. "
            "Solo lectura."
        )
    )

    parser.add_argument(
        "--file",
        required=True,
        help=(
            "Ruta al XLSM/XLSX actual"
        ),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Obligatorio en esta etapa. "
            "No escribe en PostgreSQL."
        ),
    )

    args = parser.parse_args()

    # =====================================================
    # SOLO DRY RUN
    # =====================================================

    if not args.dry_run:

        print(
            "ABORTADO: en 15.8.5.4B "
            "solo se permite --dry-run."
        )

        return 2

    ruta = (
        Path(
            args.file
        )
        .expanduser()
        .resolve()
    )

    if not ruta.is_file():

        print(
            "ABORTADO: archivo "
            f"no encontrado: {ruta}"
        )

        return 2

    if (
        ruta.suffix.lower()
        not in {
            ".xlsm",
            ".xlsx",
        }
    ):

        print(
            "ABORTADO: se esperaba "
            "un archivo .xlsm o .xlsx"
        )

        return 2

    print(
        "=" * 78
    )

    print(
        "15.8.5.4B - "
        "PREFLIGHT INCREMENTAL KARDEX"
    )

    print(
        "=" * 78
    )

    print(
        "BASE:",
        engine.url.database,
    )

    print(
        "ARCHIVO:",
        ruta.name,
    )

    print(
        "TAMANO:",
        ruta.stat().st_size,
        "bytes",
    )

    print(
        "SHA256:",
        hash_archivo(
            ruta
        ),
    )

    # =====================================================
    # PROTEGER REAL
    # =====================================================

    if (
        engine.url.database
        != "kardex_rhidroperu_test"
    ):

        print(
            "ABORTADO: este preflight "
            "solo se ejecuta contra TEST."
        )

        return 2

    # =====================================================
    # LEER EXCEL
    # =====================================================

    data = cargar_excel(
        ruta
    )

    print()

    print(
        "EXCEL"
    )

    print(
        "-" * 78
    )

    print(
        "Proyectos:",
        len(
            data[
                "proyectos"
            ]
        ),
    )

    print(
        "Proveedores:",
        len(
            data[
                "proveedores"
            ]
        ),
    )

    print(
        "Productos:",
        len(
            data[
                "productos"
            ]
        ),
    )

    print(
        "Detalles MOVIMIENTOS:",
        len(
            data[
                "movimientos"
            ]
        ),
    )

    print(
        "Lotes:",
        len(
            data[
                "lotes"
            ]
        ),
    )

    print(
        "Consumos FIFO:",
        len(
            data[
                "fifo"
            ]
        ),
    )

    print(
        "Productos STOCK:",
        len(
            data[
                "stock"
            ]
        ),
    )

    incidencias: list[
        str
    ] = []

    # =====================================================
    # BASE DE DATOS
    # =====================================================

    with Session(
        engine
    ) as db:

        # =================================================
        # INTEGRIDAD ACTUAL
        # =================================================

        integ = (
            validar_integridad_kardex(
                db
            )
        )

        if (
            integ.total_problemas
            != 0
        ):

            print()

            print(
                "ABORTADO: TEST ya "
                "tenia problemas de "
                "integridad antes del dry-run."
            )

            print(
                "Estado:",
                integ.estado,
            )

            print(
                "Problemas:",
                integ.total_problemas,
            )

            return 2

        # =================================================
        # MAESTROS BD
        # =================================================

        db_proyectos = {
            normalizar(
                r["nombre"]
            ):
            dict(r)

            for r in db.execute(
                text(
                    """
                    SELECT
                        id,
                        nombre,
                        estado
                    FROM proyectos
                    """
                )
            ).mappings()
        }

        db_proveedores = list(
            db.execute(
                text(
                    """
                    SELECT
                        id,
                        razon_social,
                        ruc,
                        estado
                    FROM proveedores
                    """
                )
            ).mappings()
        )

        db_prov_por_ruc = {
            codigo(
                r["ruc"]
            ):
            dict(r)

            for r
            in db_proveedores

            if r[
                "ruc"
            ]
        }

        db_prov_por_nombre = {
            normalizar(
                r[
                    "razon_social"
                ]
            ):
            dict(r)

            for r
            in db_proveedores
        }

        db_productos = {
            codigo(
                r["codigo"]
            ):
            dict(r)

            for r in db.execute(
                text(
                    """
                    SELECT
                        id,
                        codigo,
                        descripcion,
                        marca,
                        unidad,
                        activo
                    FROM productos
                    """
                )
            ).mappings()
        }

        # =================================================
        # DELTA MAESTROS
        # =================================================

        nuevos_proyectos = [
            p

            for p
            in data[
                "proyectos"
            ]

            if normalizar(
                p[
                    "nombre"
                ]
            )
            not in db_proyectos
        ]

        nuevos_proveedores = []

        for p in data[
            "proveedores"
        ]:

            existente = None

            if p[
                "ruc"
            ]:

                existente = (
                    db_prov_por_ruc.get(
                        codigo(
                            p[
                                "ruc"
                            ]
                        )
                    )
                )

            if (
                existente
                is None
            ):

                existente = (
                    db_prov_por_nombre.get(
                        normalizar(
                            p[
                                "razon_social"
                            ]
                        )
                    )
                )

            if (
                existente
                is None
            ):

                nuevos_proveedores.append(
                    p
                )

        nuevos_productos = []

        for p in data[
            "productos"
        ]:


            existente = (
                db_productos.get(
                    p[
                        "codigo"
                    ]
                )
            )

            if (
                existente
                is None
            ):

                nuevos_productos.append(
                    p
                )

                continue

            if (
                normalizar(
                    existente[
                        "descripcion"
                    ]
                )
                !=
                normalizar(
                    p[
                        "descripcion"
                    ]
                )
            ):

                incidencias.append(
                    "PRODUCTO_MODIFICADO "
                    f"{p['codigo']}: "
                    "descripcion distinta"
                )

            if (
                normalizar_comparable(
                    existente[
                        "marca"
                    ]
                )
                !=
                normalizar_comparable(
                    p[
                        "marca"
                    ]
                )
            ):

                incidencias.append(
                    "PRODUCTO_MODIFICADO "
                    f"{p['codigo']}: "
                    "marca distinta"
                )

            if (
                normalizar(
                    existente[
                        "unidad"
                    ]
                )
                !=
                normalizar(
                    p[
                        "unidad"
                    ]
                )
            ):

                incidencias.append(
                    "PRODUCTO_MODIFICADO "
                    f"{p['codigo']}: "
                    "unidad distinta"
                )    

        # =================================================
        # DETALLES BD
        # =================================================

        db_detalles = {
            r[
                "legacy_id"
            ]:
            dict(r)

            for r
            in db.execute(
                text(
                    """
                    SELECT
                        md.id,
                        md.legacy_id,
                        md.movimiento_id,
                        p.codigo
                            AS producto_codigo,
                        md.cantidad,
                        md.descripcion_snapshot,
                        md.marca_snapshot,
                        md.unidad_snapshot,
                        md.costo_total,
                        md.id_lote_legacy,
                        md.cantidad_neta_legacy
                    FROM movimiento_detalles md
                    JOIN productos p
                        ON p.id =
                           md.producto_id
                    WHERE
                        md.legacy_id
                        IS NOT NULL
                    """
                )
            ).mappings()
        }

        excel_detalles = {
            r[
                "legacy_id"
            ]:
            r

            for r
            in data[
                "movimientos"
            ]
        }

        if (
            len(
                excel_detalles
            )
            !=
            len(
                data[
                    "movimientos"
                ]
            )
        ):

            incidencias.append(
                "MOVIMIENTOS: existen "
                "IDs legacy duplicados "
                "en Excel"
            )

        # ---------------------------------------------
        # BD no puede contener legacy que desaparecieron
        # del snapshot nuevo.
        # ---------------------------------------------

        ids_db_fuera_excel = sorted(
            set(
                db_detalles
            )
            -
            set(
                excel_detalles
            )
        )

        if (
            ids_db_fuera_excel
        ):

            incidencias.append(
                "MOVIMIENTOS: la BD contiene "
                "legacy_id que no aparecen "
                "en este snapshot: "
                + ", ".join(
                    ids_db_fuera_excel[
                        :10
                    ]
                )
            )

        # ---------------------------------------------
        # Validar que registros viejos
        # no hayan cambiado.
        # ---------------------------------------------

        for legacy_id in sorted(
            set(
                db_detalles
            )
            &
            set(
                excel_detalles
            )
        ):

            dbrow = (
                db_detalles[
                    legacy_id
                ]
            )

            x = (
                excel_detalles[
                    legacy_id
                ]
            )

            if (
                codigo(
                    dbrow[
                        "producto_codigo"
                    ]
                )
                !=
                x[
                    "codigo"
                ]
            ):

                incidencias.append(
                    "DETALLE_MODIFICADO "
                    f"{legacy_id}: producto"
                )

            if not igual_decimal(
                dbrow[
                    "cantidad"
                ],
                x[
                    "cantidad"
                ],
            ):

                incidencias.append(
                    "DETALLE_MODIFICADO "
                    f"{legacy_id}: cantidad"
                )

            if (
                normalizar(
                    dbrow[
                        "descripcion_snapshot"
                    ]
                )
                !=
                normalizar(
                    x[
                        "descripcion"
                    ]
                )
            ):

                incidencias.append(
                    "DETALLE_MODIFICADO "
                    f"{legacy_id}: descripcion"
                )

            if (
                normalizar(
                    dbrow[
                        "marca_snapshot"
                    ]
                )
                !=
                normalizar(
                    x[
                        "marca"
                    ]
                )
            ):

                incidencias.append(
                    "DETALLE_MODIFICADO "
                    f"{legacy_id}: marca"
                )

            if (
                normalizar(
                    dbrow[
                        "unidad_snapshot"
                    ]
                )
                !=
                normalizar(
                    x[
                        "unidad"
                    ]
                )
            ):

                incidencias.append(
                    "DETALLE_MODIFICADO "
                    f"{legacy_id}: unidad"
                )

            if not igual_decimal(
                dbrow[
                    "costo_total"
                ],
                x[
                    "costo_total"
                ],
            ):

                incidencias.append(
                    "DETALLE_MODIFICADO "
                    f"{legacy_id}: costo_total"
                )

            if (
                normalizar(
                    dbrow[
                        "id_lote_legacy"
                    ]
                )
                !=
                normalizar(
                    x[
                        "id_lote"
                    ]
                )
            ):

                incidencias.append(
                    "DETALLE_MODIFICADO "
                    f"{legacy_id}: id_lote"
                )

            if not igual_decimal(
                dbrow[
                    "cantidad_neta_legacy"
                ],
                x[
                    "cantidad_neta"
                ],
            ):

                incidencias.append(
                    "DETALLE_MODIFICADO "
                    f"{legacy_id}: "
                    "cantidad_neta"
                )

        nuevos_detalles = [
            r

            for r
            in data[
                "movimientos"
            ]

            if (
                r[
                    "legacy_id"
                ]
                not in db_detalles
            )
        ]

        # =================================================
        # CABECERAS DE MOVIMIENTO
        # =================================================

        movimientos_db = {}

        cabeceras_db = defaultdict(
            list
        )

        for r in db.execute(
            text(
                """
                SELECT
                    m.id,
                    m.tipo,
                    m.fecha,
                    p.nombre
                        AS proyecto,
                    pr.razon_social
                        AS proveedor,
                    m.tipo_documento,
                    m.numero_documento
                FROM movimientos m
                JOIN almacenes a
                    ON a.id =
                       m.almacen_id
                LEFT JOIN proyectos p
                    ON p.id =
                       m.proyecto_id
                LEFT JOIN proveedores pr
                    ON pr.id =
                       m.proveedor_id
                WHERE
                    a.codigo = 'ALM-001'
                """
            )
        ).mappings():

            row = dict(
                r
            )

            key = (
                normalizar(
                    row[
                        "tipo"
                    ]
                ),

                row[
                    "fecha"
                ].isoformat(),

                normalizar(
                    row[
                        "proyecto"
                    ]
                ),

                normalizar(
                    row[
                        "proveedor"
                    ]
                ),

                normalizar(
                    row[
                        "tipo_documento"
                    ]
                ),

                normalizar(
                    row[
                        "numero_documento"
                    ]
                ),
            )

            movimientos_db[
                row[
                    "id"
                ]
            ] = key

            cabeceras_db[
                key
            ].append(
                row[
                    "id"
                ]
            )

        # ---------------------------------------------
        # Agrupar Excel
        # ---------------------------------------------

        grupos_excel = defaultdict(
            list
        )

        for r in data[
            "movimientos"
        ]:

            grupos_excel[
                clave_cabecera(
                    r
                )
            ].append(
                r
            )

        nuevas_cabeceras = []

        grupos_extension = []

        grupos_existentes = 0

        for (
            key,
            filas,
        ) in grupos_excel.items():

            encontrados = [
                db_detalles[
                    f[
                        "legacy_id"
                    ]
                ]

                for f
                in filas

                if (
                    f[
                        "legacy_id"
                    ]
                    in db_detalles
                )
            ]

            nuevos = [
                f

                for f
                in filas

                if (
                    f[
                        "legacy_id"
                    ]
                    not in db_detalles
                )
            ]

            movimiento_ids = {
                r[
                    "movimiento_id"
                ]

                for r
                in encontrados
            }

            # -----------------------------------------
            # Un mismo grupo Excel no puede
            # apuntar a varias cabeceras BD.
            # -----------------------------------------

            if (
                len(
                    movimiento_ids
                )
                > 1
            ):

                incidencias.append(
                    "CABECERA_AMBIGUA "
                    f"{legacy_cabecera(key)}: "
                    "detalles existentes "
                    "apuntan a varios "
                    "movimientos"
                )

                continue

            if (
                movimiento_ids
            ):

                mid = next(
                    iter(
                        movimiento_ids
                    )
                )

                if (
                    movimientos_db.get(
                        mid
                    )
                    != key
                ):

                    incidencias.append(
                        "CABECERA_MODIFICADA "
                        f"{legacy_cabecera(key)}: "
                        "no coincide con "
                        f"movimiento BD {mid}"
                    )

                if nuevos:

                    grupos_extension.append(
                        (
                            key,
                            mid,
                            len(
                                nuevos
                            ),
                        )
                    )

                else:

                    grupos_existentes += 1

                continue

            ids_por_key = (
                cabeceras_db.get(
                    key,
                    [],
                )
            )

            if (
                len(
                    ids_por_key
                )
                > 1
            ):

                incidencias.append(
                    "CABECERA_AMBIGUA "
                    f"{legacy_cabecera(key)}: "
                    "existen varias cabeceras "
                    "iguales en BD"
                )

            elif (
                len(
                    ids_por_key
                )
                == 1
            ):

                grupos_extension.append(
                    (
                        key,
                        ids_por_key[
                            0
                        ],
                        len(
                            nuevos
                        ),
                    )
                )

            else:

                nuevas_cabeceras.append(
                    (
                        key,
                        len(
                            filas
                        ),
                    )
                )

        # =================================================
        # LOTES BD
        # =================================================

        db_lotes = {
            r[
                "legacy_id"
            ]:
            dict(r)

            for r
            in db.execute(
                text(
                    """
                    SELECT
                        l.id,
                        l.legacy_id,
                        p.codigo
                            AS producto_codigo,
                        l.fecha_entrada,
                        l.tipo_entrada,
                        l.documento_legacy,
                        l.referencia_legacy,
                        l.cantidad_inicial,
                        l.cantidad_disponible,
                        l.costo_unitario,
                        md.legacy_id
                            AS origen_legacy_id
                    FROM lotes l
                    JOIN productos p
                        ON p.id =
                           l.producto_id
                    LEFT JOIN
                        movimiento_detalles md
                        ON md.id =
                           l.movimiento_detalle_origen_id
                    WHERE
                        l.legacy_id
                        IS NOT NULL
                    """
                )
            ).mappings()
        }

        excel_lotes = {
            r[
                "legacy_id"
            ]:
            r

            for r
            in data[
                "lotes"
            ]
        }

        if (
            len(
                excel_lotes
            )
            !=
            len(
                data[
                    "lotes"
                ]
            )
        ):

            incidencias.append(
                "LOTES: existen "
                "legacy_id duplicados "
                "en Excel"
            )

        ids_lote_db_fuera_excel = (
            sorted(
                set(
                    db_lotes
                )
                -
                set(
                    excel_lotes
                )
            )
        )

        if (
            ids_lote_db_fuera_excel
        ):

            incidencias.append(
                "LOTES: la BD contiene "
                "legacy_id fuera del snapshot: "
                + ", ".join(
                    ids_lote_db_fuera_excel[
                        :10
                    ]
                )
            )

        # ---------------------------------------------
        # Lotes históricos no deben cambiar
        # en sus datos de origen.
        #
        # cantidad_disponible NO se compara aquí
        # porque precisamente cambiará con
        # el nuevo FIFO.
        # ---------------------------------------------

        for legacy_id in sorted(
            set(
                db_lotes
            )
            &
            set(
                excel_lotes
            )
        ):

            d = db_lotes[
                legacy_id
            ]

            x = excel_lotes[
                legacy_id
            ]

            checks = [
                (
                    codigo(
                        d[
                            "producto_codigo"
                        ]
                    )
                    ==
                    x[
                        "codigo"
                    ],
                    "producto",
                ),
                (
                    d[
                        "fecha_entrada"
                    ]
                    ==
                    x[
                        "fecha_entrada"
                    ],
                    "fecha_entrada",
                ),
                (
                    normalizar(
                        d[
                            "tipo_entrada"
                        ]
                    )
                    ==
                    normalizar(
                        x[
                            "tipo_entrada"
                        ]
                    ),
                    "tipo_entrada",
                ),
                (
                    normalizar(
                        d[
                            "documento_legacy"
                        ]
                    )
                    ==
                    normalizar(
                        x[
                            "documento"
                        ]
                    ),
                    "documento",
                ),
                (
                    normalizar(
                        d[
                            "referencia_legacy"
                        ]
                    )
                    ==
                    normalizar(
                        x[
                            "referencia"
                        ]
                    ),
                    "referencia",
                ),
                (
                    igual_decimal(
                        d[
                            "cantidad_inicial"
                        ],
                        x[
                            "cantidad_inicial"
                        ],
                    ),
                    "cantidad_inicial",
                ),
                (
                    igual_decimal(
                        d[
                            "costo_unitario"
                        ],
                        x[
                            "costo_unitario"
                        ],
                    ),
                    "costo_unitario",
                ),
                (
                    normalizar(
                        d[
                            "origen_legacy_id"
                        ]
                    )
                    ==
                    normalizar(
                        x[
                            "id_movimiento_origen"
                        ]
                    ),
                    "movimiento_origen",
                ),
            ]

            for (
                ok,
                campo,
            ) in checks:

                if not ok:

                    incidencias.append(
                        "LOTE_MODIFICADO "
                        f"{legacy_id}: "
                        f"{campo}"
                    )

        nuevos_lotes = [
            r

            for r
            in data[
                "lotes"
            ]

            if (
                r[
                    "legacy_id"
                ]
                not in db_lotes
            )
        ]

        # =================================================
        # FIFO BD
        # =================================================

        db_fifo = {
            r[
                "legacy_id"
            ]:
            dict(r)

            for r
            in db.execute(
                text(
                    """
                    SELECT
                        cf.id,
                        cf.legacy_id,
                        md.legacy_id
                            AS movimiento_legacy_id,
                        l.legacy_id
                            AS lote_legacy_id,
                        cf.cantidad_consumida,
                        cf.costo_unitario_real,
                        cf.costo_total_real,
                        cf.metodo
                    FROM consumos_fifo cf
                    JOIN movimiento_detalles md
                        ON md.id =
                           cf.movimiento_detalle_id
                    JOIN lotes l
                        ON l.id =
                           cf.lote_id
                    WHERE
                        cf.legacy_id
                        IS NOT NULL
                    """
                )
            ).mappings()
        }

        excel_fifo = {
            r[
                "legacy_id"
            ]:
            r

            for r
            in data[
                "fifo"
            ]
        }

        if (
            len(
                excel_fifo
            )
            !=
            len(
                data[
                    "fifo"
                ]
            )
        ):

            incidencias.append(
                "FIFO: existen "
                "legacy_id duplicados "
                "en Excel"
            )

        ids_fifo_db_fuera_excel = (
            sorted(
                set(
                    db_fifo
                )
                -
                set(
                    excel_fifo
                )
            )
        )

        if (
            ids_fifo_db_fuera_excel
        ):

            incidencias.append(
                "FIFO: la BD contiene "
                "legacy_id fuera del snapshot: "
                + ", ".join(
                    ids_fifo_db_fuera_excel[
                        :10
                    ]
                )
            )

        # ---------------------------------------------
        # FIFO ya existente no puede haber cambiado.
        # ---------------------------------------------

        for legacy_id in sorted(
            set(
                db_fifo
            )
            &
            set(
                excel_fifo
            )
        ):

            d = db_fifo[
                legacy_id
            ]

            x = excel_fifo[
                legacy_id
            ]

            checks = [
                (
                    normalizar(
                        d[
                            "movimiento_legacy_id"
                        ]
                    )
                    ==
                    normalizar(
                        x[
                            "movimiento_legacy_id"
                        ]
                    ),
                    "movimiento",
                ),
                (
                    normalizar(
                        d[
                            "lote_legacy_id"
                        ]
                    )
                    ==
                    normalizar(
                        x[
                            "lote_legacy_id"
                        ]
                    ),
                    "lote",
                ),
                (
                    igual_decimal(
                        d[
                            "cantidad_consumida"
                        ],
                        x[
                            "cantidad"
                        ],
                    ),
                    "cantidad",
                ),
                (
                    igual_decimal(
                        d[
                            "costo_unitario_real"
                        ],
                        x[
                            "costo_unitario"
                        ],
                    ),
                    "costo_unitario",
                ),
                (
                    igual_decimal(
                        d[
                            "costo_total_real"
                        ],
                        x[
                            "costo_total"
                        ],
                    ),
                    "costo_total",
                ),
                (
                    normalizar(
                        d[
                            "metodo"
                        ]
                    )
                    ==
                    normalizar(
                        x[
                            "metodo"
                        ]
                    ),
                    "metodo",
                ),
            ]

            for (
                ok,
                campo,
            ) in checks:

                if not ok:

                    incidencias.append(
                        "FIFO_MODIFICADO "
                        f"{legacy_id}: "
                        f"{campo}"
                    )

        nuevos_fifo = [
            r

            for r
            in data[
                "fifo"
            ]

            if (
                r[
                    "legacy_id"
                ]
                not in db_fifo
            )
        ]

        # =================================================
        # INTEGRIDAD REFERENCIAL DEL EXCEL
        # =================================================

        ids_detalle_excel = set(
            excel_detalles
        )

        ids_lote_excel = set(
            excel_lotes
        )

        for f in data[
            "fifo"
        ]:

            if (
                f[
                    "movimiento_legacy_id"
                ]
                not in ids_detalle_excel
            ):

                incidencias.append(
                    "FIFO_HUERFANO "
                    f"{f['legacy_id']}: "
                    "movimiento "
                    f"{f['movimiento_legacy_id']} "
                    "no existe en Excel"
                )

            if (
                f[
                    "lote_legacy_id"
                ]
                not in ids_lote_excel
            ):

                incidencias.append(
                    "FIFO_HUERFANO "
                    f"{f['legacy_id']}: "
                    "lote "
                    f"{f['lote_legacy_id']} "
                    "no existe en Excel"
                )

        # =================================================
        # PROYECCION DE LOTES
        # =================================================

        nuevos_fifo_por_lote = (
            defaultdict(
                lambda:
                    Decimal("0")
            )
        )

        todo_fifo_por_lote = (
            defaultdict(
                lambda:
                    Decimal("0")
            )
        )

        for f in data[
            "fifo"
        ]:

            todo_fifo_por_lote[
                f[
                    "lote_legacy_id"
                ]
            ] += (
                f[
                    "cantidad"
                ]
            )

            if (
                f[
                    "legacy_id"
                ]
                not in db_fifo
            ):

                nuevos_fifo_por_lote[
                    f[
                        "lote_legacy_id"
                    ]
                ] += (
                    f[
                        "cantidad"
                    ]
                )

        stock_proyectado = (
            defaultdict(
                lambda:
                    Decimal("0")
            )
        )

        valor_proyectado = (
            defaultdict(
                lambda:
                    Decimal("0")
            )
        )

        errores_saldo_lote = []

        for l in data[
            "lotes"
        ]:

            # -----------------------------------------
            # LOTE YA EXISTENTE
            #
            # Su saldo DB ya contiene FIFO viejo.
            # Solo descontamos el FIFO nuevo.
            # -----------------------------------------

            if (
                l[
                    "legacy_id"
                ]
                in db_lotes
            ):

                saldo = (
                    Decimal(
                        db_lotes[
                            l[
                                "legacy_id"
                            ]
                        ][
                            "cantidad_disponible"
                        ]
                    )
                    -
                    nuevos_fifo_por_lote[
                        l[
                            "legacy_id"
                        ]
                    ]
                )

            # -----------------------------------------
            # LOTE NUEVO
            #
            # Se parte de cantidad inicial y
            # se descuenta todo su FIFO.
            # -----------------------------------------

            else:

                saldo = (
                    l[
                        "cantidad_inicial"
                    ]
                    -
                    todo_fifo_por_lote[
                        l[
                            "legacy_id"
                        ]
                    ]
                )

            if (
                abs(
                    saldo
                    -
                    l[
                        "cantidad_disponible"
                    ]
                )
                > TOL
            ):

                errores_saldo_lote.append(
                    f"{l['legacy_id']}: "
                    f"proyectado={saldo} "
                    "excel="
                    f"{l['cantidad_disponible']}"
                )

            stock_proyectado[
                l[
                    "codigo"
                ]
            ] += saldo

            valor_proyectado[
                l[
                    "codigo"
                ]
            ] += (
                saldo
                *
                l[
                    "costo_unitario"
                ]
            )

        if (
            errores_saldo_lote
        ):

            incidencias.append(
                "SALDO_LOTES_PROYECTADO: "
                +
                " | ".join(
                    errores_saldo_lote[
                        :10
                    ]
                )
            )

        # =================================================
        # PROYECCION STOCK
        # =================================================

        errores_stock = []

        for (
            cod,
            x,
        ) in data[
            "stock"
        ].items():

            q = stock_proyectado[
                cod
            ]

            v = valor_proyectado[
                cod
            ]

            if (
                abs(
                    q
                    -
                    x[
                        "cantidad"
                    ]
                )
                > TOL
            ):

                errores_stock.append(
                    f"{cod}: "
                    "cantidad proyectada="
                    f"{q} "
                    "excel="
                    f"{x['cantidad']}"
                )

            if (
                abs(
                    v
                    -
                    x[
                        "valor"
                    ]
                )
                > TOL_VALOR
            ):

                errores_stock.append(
                    f"{cod}: "
                    "valor proyectado="
                    f"{v} "
                    "excel="
                    f"{x['valor']}"
                )

        if (
            errores_stock
        ):

            incidencias.append(
                "STOCK_PROYECTADO: "
                +
                " | ".join(
                    errores_stock[
                        :10
                    ]
                )
            )

        # =================================================
        # STOCK ACTUAL BD
        # =================================================

        stock_actual_db = (
            db.execute(
                text(
                    """
                    SELECT
                        COALESCE(
                            SUM(
                                s.cantidad
                            ),
                            0
                        )
                    FROM stock_almacen s
                    JOIN almacenes a
                        ON a.id =
                           s.almacen_id
                    WHERE
                        a.codigo =
                        'ALM-001'
                    """
                )
            ).scalar_one()
        )

        # =================================================
        # MOSTRAR DELTA
        # =================================================

        print()

        print(
            "DELTA DETECTADO"
        )

        print(
            "-" * 78
        )

        print(
            "Proyectos nuevos:",
            len(
                nuevos_proyectos
            ),
        )

        for p in nuevos_proyectos:

            print(
                "  +",
                p[
                    "nombre"
                ],
            )

        print(
            "Proveedores nuevos:",
            len(
                nuevos_proveedores
            ),
        )

        for p in nuevos_proveedores:

            print(
                "  +",
                p[
                    "razon_social"
                ],
                p[
                    "ruc"
                ]
                or "",
            )

        print(
            "Productos nuevos:",
            len(
                nuevos_productos
            ),
        )

        for p in nuevos_productos[
            :20
        ]:

            print(
                "  +",
                p[
                    "codigo"
                ],
                p[
                    "descripcion"
                ],
            )

        print(
            "Cabeceras nuevas:",
            len(
                nuevas_cabeceras
            ),
        )

        print(
            "Cabeceras existentes:",
            grupos_existentes,
        )

        print(
            "Cabeceras a extender:",
            len(
                grupos_extension
            ),
        )

        print(
            "Detalles nuevos:",
            len(
                nuevos_detalles
            ),
        )

        print(
            "Lotes nuevos:",
            len(
                nuevos_lotes
            ),
        )

        print(
            "FIFO nuevos:",
            len(
                nuevos_fifo
            ),
        )

        print(
            "Cantidad nueva "
            "consumida FIFO:",
            sum(
                (
                    f[
                        "cantidad"
                    ]
                    for f
                    in nuevos_fifo
                ),
                Decimal("0"),
            ),
        )

        # =================================================
        # CABECERAS NUEVAS
        # =================================================

        print()

        print(
            "CABECERAS NUEVAS"
        )

        print(
            "-" * 78
        )

        for (
            key,
            nfilas,
        ) in sorted(
            nuevas_cabeceras,
            key=lambda x:
                x[
                    0
                ],
        ):

            print(
                legacy_cabecera(
                    key
                ),
                "|",
                key[
                    1
                ],
                "|",
                key[
                    0
                ],
                "|",
                key[
                    2
                ]
                or "-",
                "|",
                key[
                    5
                ]
                or "-",
                "| detalles=",
                nfilas,
            )

        # =================================================
        # TOTALES PROYECTADOS
        # =================================================

        total_excel_stock = sum(
            (
                r[
                    "cantidad"
                ]
                for r
                in data[
                    "stock"
                ].values()
            ),
            Decimal("0"),
        )

        total_excel_valor = sum(
            (
                r[
                    "valor"
                ]
                for r
                in data[
                    "stock"
                ].values()
            ),
            Decimal("0"),
        )

        total_proyectado_stock = sum(
            stock_proyectado.values(),
            Decimal("0"),
        )

        total_proyectado_valor = sum(
            valor_proyectado.values(),
            Decimal("0"),
        )

        print()

        print(
            "RECONCILIACION PROYECTADA"
        )

        print(
            "-" * 78
        )

        print(
            "Stock actual BD:",
            stock_actual_db,
        )

        print(
            "Stock proyectado:",
            total_proyectado_stock,
        )

        print(
            "Stock Excel:",
            total_excel_stock,
        )

        print(
            "Valor proyectado:",
            total_proyectado_valor.quantize(
                Decimal("0.01")
            ),
        )

        print(
            "Valor Excel:",
            total_excel_valor.quantize(
                Decimal("0.01")
            ),
        )

        print(
            "Lotes con diferencia:",
            len(
                errores_saldo_lote
            ),
        )

        print(
            "Diferencias stock/valor:",
            len(
                errores_stock
            ),
        )

    # =====================================================
    # RESULTADO
    # =====================================================

    print()

    print(
        "INCIDENCIAS"
    )

    print(
        "-" * 78
    )

    if incidencias:

        print(
            "TOTAL:",
            len(
                incidencias
            ),
        )

        for item in incidencias[
            :50
        ]:

            print(
                " -",
                item,
            )

        print()

        print(
            "DRY-RUN KARDEX: "
            "CON INCIDENCIAS"
        )

        print(
            "NO SE MODIFICO POSTGRESQL"
        )

        return 2

    print(
        "TOTAL: 0"
    )

    print()

    print(
        "=" * 78
    )

    print(
        "DRY-RUN KARDEX: OK"
    )

    print(
        "NO SE MODIFICO POSTGRESQL"
    )

    print(
        "=" * 78
    )

    return 0


if __name__ == "__main__":

    raise SystemExit(
        main()
    )