from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import traceback
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZipFile
import sys

# Permite ejecutar este archivo directamente desde backend/scripts.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
from xml.etree import ElementTree as ET

from sqlalchemy import text

from app.database.connection import engine


FUENTE = "MAAR"
DB_TEST = "kardex_rhidroperu_test"

# Valores confirmados por el usuario para el único registro histórico.
TIPO_HALLAZGO_CONFIRMADO = "ACTO_INSEGURO"
NIVEL_RIESGO_CONFIRMADO = "BAJO"

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def normalizar(valor: object) -> str:
    if valor is None:
        return ""
    s = str(valor).strip().upper()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def firma_tokens(valor: object) -> tuple[str, ...]:
    return tuple(sorted(normalizar(valor).split()))


def sha256_archivo(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def hash_payload(payload: dict) -> str:
    bruto = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(bruto).hexdigest()


def excel_a_fecha(valor: object):
    if valor is None or str(valor).strip() == "":
        return None

    s = str(valor).strip()

    try:
        numero = float(s)
        base = datetime(1899, 12, 30)
        return (base + timedelta(days=numero)).date()
    except ValueError:
        pass

    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue

    raise RuntimeError(f"Fecha Excel no reconocida: {valor!r}")


def col_a_num(ref: str) -> int:
    letras = ""
    for c in ref:
        if c.isalpha():
            letras += c
        else:
            break

    n = 0
    for c in letras.upper():
        n = n * 26 + ord(c) - 64
    return n


def normalizar_target(base: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(
        posixpath.join(posixpath.dirname(base), target)
    )


def leer_relaciones(z: ZipFile, origen_xml: str) -> dict[str, str]:
    carpeta = posixpath.dirname(origen_xml)
    nombre = posixpath.basename(origen_xml)
    rel_path = posixpath.join(carpeta, "_rels", nombre + ".rels")

    if rel_path not in z.namelist():
        return {}

    root = ET.fromstring(z.read(rel_path))
    resultado = {}

    for rel in root.findall("pr:Relationship", NS):
        rid = rel.attrib.get("Id")
        target = rel.attrib.get("Target")
        if rid and target:
            resultado[rid] = normalizar_target(origen_xml, target)

    return resultado


def shared_strings(z: ZipFile) -> list[str]:
    ruta = "xl/sharedStrings.xml"
    if ruta not in z.namelist():
        return []

    root = ET.fromstring(z.read(ruta))
    salida = []

    for si in root.findall("m:si", NS):
        partes = []
        for t in si.iter(
            "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
        ):
            partes.append(t.text or "")
        salida.append("".join(partes))

    return salida


def valor_celda(celda, shared: list[str]):
    tipo = celda.attrib.get("t")

    if tipo == "inlineStr":
        nodo = celda.find("m:is/m:t", NS)
        return nodo.text if nodo is not None else ""

    nodo = celda.find("m:v", NS)
    if nodo is None:
        return ""

    bruto = nodo.text or ""

    if tipo == "s":
        return shared[int(bruto)]

    if tipo == "b":
        return "TRUE" if bruto == "1" else "FALSE"

    return bruto


def ruta_hoja(z: ZipFile, nombre_objetivo: str) -> str:
    workbook_path = "xl/workbook.xml"
    root = ET.fromstring(z.read(workbook_path))
    rels = leer_relaciones(z, workbook_path)

    sheets = root.find("m:sheets", NS)
    if sheets is None:
        raise RuntimeError("Workbook sin hojas")

    for sheet in sheets:
        nombre = sheet.attrib.get("name", "")
        rid = sheet.attrib.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        )

        if normalizar(nombre) == normalizar(nombre_objetivo):
            ruta = rels.get(rid)
            if not ruta:
                raise RuntimeError(
                    f"No se pudo resolver XML de hoja {nombre_objetivo}"
                )
            return ruta

    raise RuntimeError(f"No existe hoja {nombre_objetivo!r}")


def leer_base_datos(archivo: Path) -> list[dict]:
    with ZipFile(archivo, "r") as z:
        shared = shared_strings(z)
        ruta = ruta_hoja(z, "Base_Datos")
        root = ET.fromstring(z.read(ruta))

        sheet_data = root.find("m:sheetData", NS)
        if sheet_data is None:
            raise RuntimeError("Base_Datos sin sheetData")

        filas = {}

        for row in sheet_data.findall("m:row", NS):
            nro = int(row.attrib.get("r", "0"))
            valores = {}

            for celda in row.findall("m:c", NS):
                ref = celda.attrib.get("r", "")
                col = col_a_num(ref)
                valores[col] = valor_celda(celda, shared)

            filas[nro] = valores

    cabecera = filas.get(2, {})
    esperada = {
        1: "ID TARJETA",
        2: "FECHA",
        3: "PROYECTO",
        4: "SUPERVISOR",
        5: "TIPO",
        6: "ASPECTO OBSERVADO",
        7: "TRABAJADOR AMONESTADO",
        8: "PERIODO",
    }

    for col, nombre in esperada.items():
        if normalizar(cabecera.get(col)) != nombre:
            raise RuntimeError(
                f"Cabecera inesperada C{col}: "
                f"{cabecera.get(col)!r}; esperado {nombre!r}"
            )

    registros = []

    for nro in sorted(k for k in filas if k >= 3):
        v = filas[nro]
        codigo = normalizar(v.get(1))

        if not codigo:
            continue

        registros.append(
            {
                "_fila": nro,
                "codigo": str(v.get(1)).strip(),
                "fecha": excel_a_fecha(v.get(2)),
                "proyecto": str(v.get(3) or "").strip(),
                "supervisor": str(v.get(4) or "").strip(),
                "tipo_fuente": normalizar(v.get(5)),
                "aspecto": str(v.get(6) or "").strip(),
                "trabajador": str(v.get(7) or "").strip(),
                "periodo": excel_a_fecha(v.get(8)),
            }
        )

    return registros


def resolver_exacto(conn, tabla: str, campo: str, valor: str):
    rows = conn.execute(
        text(f"SELECT id, {campo} AS nombre FROM {tabla}")
    ).mappings().all()

    matches = [
        r for r in rows
        if normalizar(r["nombre"]) == normalizar(valor)
    ]

    if len(matches) != 1:
        raise RuntimeError(
            f"{tabla}.{campo}: se esperaba 1 match exacto para "
            f"{valor!r}; encontrados={len(matches)}"
        )

    return int(matches[0]["id"]), str(matches[0]["nombre"])


def resolver_persona_por_firma(conn, valor: str):
    rows = conn.execute(
        text(
            """
            SELECT id, nombre_completo, activo
            FROM trabajadores
            """
        )
    ).mappings().all()

    exactos = [
        r for r in rows
        if normalizar(r["nombre_completo"]) == normalizar(valor)
    ]

    if len(exactos) == 1:
        r = exactos[0]
        return int(r["id"]), str(r["nombre_completo"]), "EXACTO"

    if len(exactos) > 1:
        raise RuntimeError(
            f"Persona ambigua por nombre exacto: {valor!r}"
        )

    firma = firma_tokens(valor)
    mismos_tokens = [
        r for r in rows
        if firma_tokens(r["nombre_completo"]) == firma
    ]

    if len(mismos_tokens) != 1:
        raise RuntimeError(
            f"Persona sin resolución determinística para {valor!r}; "
            f"matches por firma={len(mismos_tokens)}"
        )

    r = mismos_tokens[0]
    return int(r["id"]), str(r["nombre_completo"]), "FIRMA_TOKENS"


def construir_plan(conn, registro: dict) -> dict:
    if registro["tipo_fuente"] != "INSEGURO":
        raise RuntimeError(
            f"Tipo fuente inesperado: {registro['tipo_fuente']!r}"
        )

    proyecto_id, proyecto_nombre = resolver_exacto(
        conn, "proyectos", "nombre", registro["proyecto"]
    )

    trabajador_id, trabajador_canon, trabajador_metodo = (
        resolver_persona_por_firma(conn, registro["trabajador"])
    )

    supervisor_id, supervisor_canon, supervisor_metodo = (
        resolver_persona_por_firma(conn, registro["supervisor"])
    )

    payload = {
        "codigo": registro["codigo"],
        "fecha": registro["fecha"].isoformat(),
        "proyecto_fuente": registro["proyecto"],
        "proyecto_id": proyecto_id,
        "trabajador_fuente": normalizar(registro["trabajador"]),
        "trabajador_observado_id": trabajador_id,
        "supervisor_fuente": normalizar(registro["supervisor"]),
        "supervisor_id": supervisor_id,
        "tipo_fuente": registro["tipo_fuente"],
        "tipo_hallazgo": TIPO_HALLAZGO_CONFIRMADO,
        "nivel_riesgo": NIVEL_RIESGO_CONFIRMADO,
        "aspecto": registro["aspecto"],
        "periodo": (
            registro["periodo"].isoformat()
            if registro["periodo"] is not None
            else None
        ),
    }

    return {
        "registro": registro,
        "payload": payload,
        "hash_datos": hash_payload(payload),
        "proyecto_id": proyecto_id,
        "proyecto_nombre": proyecto_nombre,
        "trabajador_id": trabajador_id,
        "trabajador_canon": trabajador_canon,
        "trabajador_metodo": trabajador_metodo,
        "supervisor_id": supervisor_id,
        "supervisor_canon": supervisor_canon,
        "supervisor_metodo": supervisor_metodo,
    }


def mostrar_plan(plan: dict, existe_ref: bool):
    r = plan["registro"]

    print("=" * 78)
    print("15.8.5.6 - PLAN MAAR")
    print("=" * 78)
    print("Codigo:", r["codigo"])
    print("Fecha:", r["fecha"])
    print(
        "Proyecto:",
        f"{r['proyecto']} -> "
        f"{plan['proyecto_nombre']} (id={plan['proyecto_id']})",
    )
    print(
        "Trabajador:",
        f"{r['trabajador']} -> "
        f"{plan['trabajador_canon']} "
        f"(id={plan['trabajador_id']}, "
        f"{plan['trabajador_metodo']})",
    )
    print(
        "Supervisor:",
        f"{r['supervisor']} -> "
        f"{plan['supervisor_canon']} "
        f"(id={plan['supervisor_id']}, "
        f"{plan['supervisor_metodo']})",
    )
    print("Tipo fuente:", r["tipo_fuente"])
    print("Tipo destino:", TIPO_HALLAZGO_CONFIRMADO)
    print("Nivel riesgo:", NIVEL_RIESGO_CONFIRMADO)
    print("Descripcion:", r["aspecto"])
    print("Estado destino: ABIERTO")
    print("Accion inmediata: NULL")
    print("Accion correctiva: NULL")
    print("Fecha cierre: NULL")
    print("Seguimientos: 0")
    print("Evidencias: 0")
    print("Referencia MAAR ya existe:", "SI" if existe_ref else "NO")
    print("Hash datos:", plan["hash_datos"])
    print("=" * 78)


def crear_importacion(archivo: Path, sha: str) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                text(
                    """
                    INSERT INTO importaciones_archivo (
                        fuente, nombre_archivo, sha256, tamano_bytes,
                        modo, estado, registros_leidos,
                        registros_nuevos, registros_existentes,
                        registros_actualizados, total_incidencias, detalle
                    )
                    VALUES (
                        'MAAR', :nombre, :sha, :tamano,
                        'INICIAL', 'INICIADA', 0, 0, 0, 0, 0,
                        '15.8.5.6 - Importacion MAAR'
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


def marcar_fallida(importacion_id: int, exc: Exception):
    detalle = (
        f"{type(exc).__name__}: {exc}\n"
        + traceback.format_exc(limit=8)
    )[:10000]

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE importaciones_archivo
                SET estado='FALLIDA',
                    finalizado_en=now(),
                    detalle=:detalle
                WHERE id=:id
                """
            ),
            {"id": importacion_id, "detalle": detalle},
        )


def ejecutar_apply(archivo: Path, sha: str, plan: dict):
    importacion_id = crear_importacion(archivo, sha)

    print(f"Importacion MAAR ID: {importacion_id}")
    print("BASE:", engine.url.database)
    print("Iniciando transaccion...")

    try:
        with engine.begin() as conn:
            codigo = plan["registro"]["codigo"]

            ref = conn.execute(
                text(
                    """
                    SELECT
                        id, tabla_destino, destino_id, hash_datos
                    FROM importacion_referencias
                    WHERE fuente='MAAR'
                      AND entidad='REPORTE'
                      AND legacy_id=:legacy
                    """
                ),
                {"legacy": codigo},
            ).mappings().one_or_none()

            nuevas = 0
            existentes = 0

            if ref is not None:
                if ref["tabla_destino"] != "maar_reportes":
                    raise RuntimeError(
                        "Referencia MAAR existente apunta a tabla incompatible"
                    )

                if ref["hash_datos"] and ref["hash_datos"] != plan["hash_datos"]:
                    raise RuntimeError(
                        f"HASH CAMBIADO para {codigo}. "
                        "No se sobrescribe historial."
                    )

                destino = conn.execute(
                    text(
                        """
                        SELECT id, codigo
                        FROM maar_reportes
                        WHERE id=:id
                        """
                    ),
                    {"id": ref["destino_id"]},
                ).mappings().one_or_none()

                if destino is None:
                    raise RuntimeError(
                        "Referencia MAAR huérfana: destino no existe"
                    )

                conn.execute(
                    text(
                        """
                        UPDATE importacion_referencias
                        SET ultima_importacion_id=:imp,
                            actualizado_en=now()
                        WHERE id=:id
                        """
                    ),
                    {
                        "imp": importacion_id,
                        "id": ref["id"],
                    },
                )

                reporte_id = int(ref["destino_id"])
                existentes = 1

            else:
                colision = conn.execute(
                    text(
                        """
                        SELECT id
                        FROM maar_reportes
                        WHERE codigo=:codigo
                        """
                    ),
                    {"codigo": codigo},
                ).scalar_one_or_none()

                if colision is not None:
                    raise RuntimeError(
                        f"Codigo {codigo} ya existe en maar_reportes "
                        "sin referencia de importacion MAAR"
                    )

                r = plan["registro"]

                reporte_id = int(
                    conn.execute(
                        text(
                            """
                            INSERT INTO maar_reportes (
                                codigo,
                                fecha,
                                proyecto_id,
                                trabajador_observado_id,
                                trabajador_nombre_snapshot,
                                cargo_snapshot,
                                supervisor_id,
                                supervisor_nombre_snapshot,
                                tipo_hallazgo,
                                nivel_riesgo,
                                descripcion_hallazgo,
                                ubicacion,
                                accion_inmediata,
                                accion_correctiva,
                                responsable_accion_id,
                                responsable_nombre_snapshot,
                                fecha_compromiso,
                                estado,
                                fecha_cierre,
                                resultado_cierre,
                                motivo_anulacion,
                                usuario_creador_id,
                                usuario_cierre_id
                            )
                            VALUES (
                                :codigo,
                                :fecha,
                                :proyecto_id,
                                :trabajador_id,
                                :trabajador_snapshot,
                                NULL,
                                :supervisor_id,
                                :supervisor_snapshot,
                                :tipo_hallazgo,
                                :nivel_riesgo,
                                :descripcion,
                                NULL,
                                NULL,
                                NULL,
                                NULL,
                                NULL,
                                NULL,
                                'ABIERTO',
                                NULL,
                                NULL,
                                NULL,
                                NULL,
                                NULL
                            )
                            RETURNING id
                            """
                        ),
                        {
                            "codigo": r["codigo"],
                            "fecha": r["fecha"],
                            "proyecto_id": plan["proyecto_id"],
                            "trabajador_id": plan["trabajador_id"],
                            "trabajador_snapshot": normalizar(r["trabajador"]),
                            "supervisor_id": plan["supervisor_id"],
                            "supervisor_snapshot": normalizar(r["supervisor"]),
                            "tipo_hallazgo": TIPO_HALLAZGO_CONFIRMADO,
                            "nivel_riesgo": NIVEL_RIESGO_CONFIRMADO,
                            "descripcion": r["aspecto"],
                        },
                    ).scalar_one()
                )

                conn.execute(
                    text(
                        """
                        INSERT INTO importacion_referencias (
                            fuente,
                            entidad,
                            legacy_id,
                            tabla_destino,
                            destino_id,
                            hash_datos,
                            importacion_origen_id,
                            ultima_importacion_id
                        )
                        VALUES (
                            'MAAR',
                            'REPORTE',
                            :legacy,
                            'maar_reportes',
                            :destino_id,
                            :hash,
                            :imp,
                            :imp
                        )
                        """
                    ),
                    {
                        "legacy": r["codigo"],
                        "destino_id": reporte_id,
                        "hash": plan["hash_datos"],
                        "imp": importacion_id,
                    },
                )

                nuevas = 1

            # Verificación pre-commit.
            refs = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM importacion_referencias
                    WHERE fuente='MAAR'
                      AND entidad='REPORTE'
                    """
                )
            ).scalar_one()

            reportes = conn.execute(
                text("SELECT COUNT(*) FROM maar_reportes")
            ).scalar_one()

            filas_codigo = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM maar_reportes
                    WHERE codigo=:codigo
                    """
                ),
                {"codigo": codigo},
            ).scalar_one()

            if refs != 1:
                raise RuntimeError(
                    f"Referencias MAAR esperadas=1, obtenidas={refs}"
                )

            if filas_codigo != 1:
                raise RuntimeError(
                    f"Codigo {codigo}: esperado 1 reporte, obtenido {filas_codigo}"
                )

            conn.execute(
                text(
                    """
                    UPDATE importaciones_archivo
                    SET estado='COMPLETADA',
                        registros_leidos=1,
                        registros_nuevos=:nuevos,
                        registros_existentes=:existentes,
                        registros_actualizados=0,
                        total_incidencias=0,
                        finalizado_en=now(),
                        detalle=:detalle
                    WHERE id=:id
                    """
                ),
                {
                    "id": importacion_id,
                    "nuevos": nuevas,
                    "existentes": existentes,
                    "detalle": (
                        "15.8.5.6 - MAAR importado sin inventar "
                        "accion, cierre, responsable ni evidencia. "
                        f"Reporte destino id={reporte_id}."
                    ),
                },
            )

            print()
            print("=" * 78)
            print("VERIFICACION PRE-COMMIT: OK")
            print("=" * 78)
            print("Referencias MAAR:", refs)
            print("Nuevas:", nuevas)
            print("Existentes:", existentes)
            print("Incidencias:", 0)
            print("Reporte destino ID:", reporte_id)
            print("Total maar_reportes:", reportes)
            print("Seguimientos creados:", 0)
            print("Evidencias creadas:", 0)

        print()
        print("=" * 78)
        print("COMMIT REALIZADO EN TEST")
        print("=" * 78)
        print("Importacion MAAR ID:", importacion_id)
        print("Estado: COMPLETADA")
        print("=" * 78)

    except Exception as exc:
        marcar_fallida(importacion_id, exc)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--expected-sha256", required=True)

    modo = parser.add_mutually_exclusive_group(required=True)
    modo.add_argument("--dry-run", action="store_true")
    modo.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    archivo = Path(args.file)

    if not archivo.exists():
        raise SystemExit(f"ABORTADO: no existe {archivo}")

    sha = sha256_archivo(archivo)

    if sha.lower() != args.expected_sha256.lower():
        raise SystemExit(
            "ABORTADO: SHA256 distinto.\n"
            f"Esperado: {args.expected_sha256}\n"
            f"Actual:   {sha}"
        )

    registros = leer_base_datos(archivo)

    if len(registros) != 1:
        raise SystemExit(
            f"ABORTADO: se esperaba exactamente 1 registro MAAR; "
            f"se encontraron {len(registros)}"
        )

    r = registros[0]

    if r["codigo"] != "MAAR-000001":
        raise SystemExit(
            f"ABORTADO: codigo fuente inesperado {r['codigo']!r}"
        )

    if r["fecha"].isoformat() != "2026-08-28":
        raise SystemExit(
            f"ABORTADO: fecha fuente inesperada {r['fecha']}"
        )

    if normalizar(r["proyecto"]) != "LEGADO":
        raise SystemExit(
            f"ABORTADO: proyecto fuente inesperado {r['proyecto']!r}"
        )

    if normalizar(r["tipo_fuente"]) != "INSEGURO":
        raise SystemExit(
            f"ABORTADO: tipo fuente inesperado {r['tipo_fuente']!r}"
        )

    if normalizar(r["aspecto"]) != "HERRAMIENTAS Y EQUIPOS":
        raise SystemExit(
            f"ABORTADO: aspecto fuente inesperado {r['aspecto']!r}"
        )

    print("BASE:", engine.url.database)
    print("ARCHIVO:", archivo.name)
    print("SHA256:", sha)

    if args.apply and engine.url.database != DB_TEST:
        raise SystemExit(
            "ABORTADO: --apply permitido solamente en "
            f"{DB_TEST}; base actual={engine.url.database}"
        )

    with engine.connect() as conn:
        plan = construir_plan(conn, r)

        ref = conn.execute(
            text(
                """
                SELECT id, destino_id, hash_datos
                FROM importacion_referencias
                WHERE fuente='MAAR'
                  AND entidad='REPORTE'
                  AND legacy_id=:legacy
                """
            ),
            {"legacy": r["codigo"]},
        ).mappings().one_or_none()

        if ref is not None and ref["hash_datos"] != plan["hash_datos"]:
            raise SystemExit(
                "ABORTADO: referencia MAAR existente tiene HASH CAMBIADO"
            )

        mostrar_plan(plan, ref is not None)

    if args.dry_run:
        print()
        print("DRY-RUN MAAR: PLAN CONSISTENTE")
        print("ESCRITURAS REALIZADAS: 0")
        return

    ejecutar_apply(archivo, sha, plan)


if __name__ == "__main__":
    main()
