import argparse
import sys
from pathlib import Path

import win32com.client
from sqlalchemy import select


# ---------------------------------------------------------
# RUTAS
# ---------------------------------------------------------

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.database.connection import SessionLocal
from app.models.producto import Producto
from app.models.proyecto import Proyecto
from app.models.proveedor import Proveedor


ARCHIVO = (
    RAIZ
    / "data"
    / "legacy"
    / "KARDEX_RHIDROPERU.xlsm"
)


# ---------------------------------------------------------
# NORMALIZACION
# ---------------------------------------------------------

def texto(valor):
    if valor is None:
        return ""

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


def ruc(valor):
    if valor is None:
        return ""

    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))

    if isinstance(valor, int):
        return str(valor)

    return str(valor).strip()


def filas_tabla(tabla):
    if tabla.DataBodyRange is None:
        return []

    valores = tabla.DataBodyRange.Value

    if valores is None:
        return []

    if not isinstance(valores, tuple):
        return [[valores]]

    if valores and not isinstance(valores[0], tuple):
        return [list(valores)]

    return [list(fila) for fila in valores]


# ---------------------------------------------------------
# LEER EXCEL
# ---------------------------------------------------------

def leer_excel():
    if not ARCHIVO.exists():
        raise FileNotFoundError(
            f"No se encontró el archivo:\n{ARCHIVO}"
        )

    excel = None
    libro = None

    try:
        excel = win32com.client.DispatchEx("Excel.Application")
        excel.Visible = False
        excel.DisplayAlerts = False

        libro = excel.Workbooks.Open(
            str(ARCHIVO),
            ReadOnly=True,
        )

        hoja = libro.Worksheets("MAESTROS")

        tbl_proyectos = hoja.ListObjects("tblProyectos")
        tbl_productos = hoja.ListObjects("tblProductos")
        tbl_proveedores = hoja.ListObjects("tblProveedores")

        proyectos = []
        for fila in filas_tabla(tbl_proyectos):
            nombre = texto(fila[0])
            estado = texto(fila[1]).upper()

            if nombre:
                proyectos.append(
                    {
                        "nombre": nombre,
                        "estado": estado or "ACTIVO",
                    }
                )

        productos = []
        for fila in filas_tabla(tbl_productos):
            cod = codigo(fila[0])
            descripcion = texto(fila[1])
            marca = texto(fila[2])
            unidad = texto(fila[3])

            if cod:
                productos.append(
                    {
                        "codigo": cod,
                        "descripcion": descripcion,
                        "marca": marca or None,
                        "unidad": unidad,
                    }
                )

        proveedores = []
        for fila in filas_tabla(tbl_proveedores):
            razon_social = texto(fila[0])
            numero_ruc = ruc(fila[1])
            estado = texto(fila[2]).upper()

            if razon_social:
                proveedores.append(
                    {
                        "razon_social": razon_social,
                        "ruc": numero_ruc or None,
                        "estado": estado or "ACTIVO",
                    }
                )

        return proyectos, productos, proveedores

    finally:
        if libro is not None:
            libro.Close(SaveChanges=False)

        if excel is not None:
            excel.Quit()


# ---------------------------------------------------------
# IMPORTACION
# ---------------------------------------------------------

def importar(dry_run=False):
    proyectos, productos, proveedores = leer_excel()

    session = SessionLocal()

    resultado = {
        "proyectos_nuevos": 0,
        "proyectos_existentes": 0,
        "productos_nuevos": 0,
        "productos_existentes": 0,
        "proveedores_nuevos": 0,
        "proveedores_existentes": 0,
        "conflictos": [],
    }

    try:
        # -------------------------------------------------
        # PROYECTOS
        # -------------------------------------------------

        for dato in proyectos:
            existente = session.scalar(
                select(Proyecto).where(
                    Proyecto.nombre == dato["nombre"]
                )
            )

            if existente:
                resultado["proyectos_existentes"] += 1

                if existente.estado != dato["estado"]:
                    resultado["conflictos"].append(
                        f"Proyecto '{dato['nombre']}': "
                        f"BD={existente.estado}, "
                        f"Excel={dato['estado']}"
                    )

                continue

            resultado["proyectos_nuevos"] += 1

            if not dry_run:
                session.add(
                    Proyecto(
                        nombre=dato["nombre"],
                        estado=dato["estado"],
                    )
                )

        # -------------------------------------------------
        # PRODUCTOS
        # -------------------------------------------------

        for dato in productos:
            existente = session.scalar(
                select(Producto).where(
                    Producto.codigo == dato["codigo"]
                )
            )

            if existente:
                resultado["productos_existentes"] += 1

                diferencias = []

                if existente.descripcion != dato["descripcion"]:
                    diferencias.append("descripcion")

                if (existente.marca or "") != (dato["marca"] or ""):
                    diferencias.append("marca")

                if existente.unidad != dato["unidad"]:
                    diferencias.append("unidad")

                if diferencias:
                    resultado["conflictos"].append(
                        f"Producto {dato['codigo']}: "
                        f"diferencias en {', '.join(diferencias)}"
                    )

                continue

            resultado["productos_nuevos"] += 1

            if not dry_run:
                session.add(
                    Producto(
                        codigo=dato["codigo"],
                        descripcion=dato["descripcion"],
                        marca=dato["marca"],
                        unidad=dato["unidad"],
                        activo=True,
                    )
                )

        # -------------------------------------------------
        # PROVEEDORES
        # -------------------------------------------------

        for dato in proveedores:
            existente = session.scalar(
                select(Proveedor).where(
                    Proveedor.razon_social
                    == dato["razon_social"]
                )
            )

            if existente:
                resultado["proveedores_existentes"] += 1

                diferencias = []

                if (existente.ruc or "") != (dato["ruc"] or ""):
                    diferencias.append("ruc")

                if existente.estado != dato["estado"]:
                    diferencias.append("estado")

                if diferencias:
                    resultado["conflictos"].append(
                        f"Proveedor '{dato['razon_social']}': "
                        f"diferencias en {', '.join(diferencias)}"
                    )

                continue

            resultado["proveedores_nuevos"] += 1

            if not dry_run:
                session.add(
                    Proveedor(
                        razon_social=dato["razon_social"],
                        ruc=dato["ruc"],
                        estado=dato["estado"],
                    )
                )

        # -------------------------------------------------
        # SEGURIDAD
        # -------------------------------------------------

        if resultado["conflictos"]:
            session.rollback()

            print()
            print("=" * 60)
            print("IMPORTACION CANCELADA POR CONFLICTOS")
            print("=" * 60)

            for conflicto in resultado["conflictos"]:
                print("-", conflicto)

            return

        if dry_run:
            session.rollback()
        else:
            session.commit()

        # -------------------------------------------------
        # INFORME
        # -------------------------------------------------

        print()
        print("=" * 60)

        if dry_run:
            print("   SIMULACION DE IMPORTACION")
        else:
            print("   IMPORTACION COMPLETADA")

        print("=" * 60)

        print("\nPROYECTOS")
        print("-" * 60)
        print(
            f"Nuevos      : "
            f"{resultado['proyectos_nuevos']}"
        )
        print(
            f"Ya existentes: "
            f"{resultado['proyectos_existentes']}"
        )

        print("\nPRODUCTOS")
        print("-" * 60)
        print(
            f"Nuevos      : "
            f"{resultado['productos_nuevos']}"
        )
        print(
            f"Ya existentes: "
            f"{resultado['productos_existentes']}"
        )

        print("\nPROVEEDORES")
        print("-" * 60)
        print(
            f"Nuevos      : "
            f"{resultado['proveedores_nuevos']}"
        )
        print(
            f"Ya existentes: "
            f"{resultado['proveedores_existentes']}"
        )

        print("\nCONFLICTOS")
        print("-" * 60)
        print(len(resultado["conflictos"]))

        if dry_run:
            print()
            print(
                "SIMULACION: no se insertó "
                "ningún registro en PostgreSQL."
            )
        else:
            print()
            print(
                "Los datos fueron guardados "
                "en PostgreSQL."
            )

        print("=" * 60)

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula la importación sin guardar datos.",
    )

    args = parser.parse_args()

    importar(dry_run=args.dry_run)