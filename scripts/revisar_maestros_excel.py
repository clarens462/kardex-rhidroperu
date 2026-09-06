from pathlib import Path
from collections import Counter

import win32com.client


ARCHIVO = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "legacy"
    / "KARDEX_RHIDROPERU.xlsm"
)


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

    # Si Excel devuelve una sola fila.
    if valores and not isinstance(valores[0], tuple):
        return [list(valores)]

    return [list(fila) for fila in valores]


def duplicados(valores):
    conteo = Counter(v for v in valores if v)
    return {
        valor: cantidad
        for valor, cantidad in conteo.items()
        if cantidad > 1
    }


def main():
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
                        "marca": marca,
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
                        "ruc": numero_ruc,
                        "estado": estado or "ACTIVO",
                    }
                )

        duplicados_productos = duplicados(
            [p["codigo"] for p in productos]
        )

        duplicados_proyectos = duplicados(
            [p["nombre"].upper() for p in proyectos]
        )

        duplicados_ruc = duplicados(
            [p["ruc"] for p in proveedores if p["ruc"]]
        )

        print()
        print("=" * 60)
        print("   REVISION DE MAESTROS - KARDEX RHIDROPERU")
        print("=" * 60)

        print(f"\nArchivo:")
        print(ARCHIVO)

        print("\nRESUMEN")
        print("-" * 60)
        print(f"Proyectos encontrados   : {len(proyectos)}")
        print(f"Productos encontrados   : {len(productos)}")
        print(f"Proveedores encontrados : {len(proveedores)}")

        print("\nDUPLICADOS")
        print("-" * 60)

        print(
            f"Códigos de producto duplicados : "
            f"{len(duplicados_productos)}"
        )

        print(
            f"Nombres de proyecto duplicados : "
            f"{len(duplicados_proyectos)}"
        )

        print(
            f"RUC de proveedor duplicados    : "
            f"{len(duplicados_ruc)}"
        )

        if duplicados_productos:
            print("\nProductos duplicados:")
            for valor, cantidad in duplicados_productos.items():
                print(f"  {valor}: {cantidad}")

        if duplicados_proyectos:
            print("\nProyectos duplicados:")
            for valor, cantidad in duplicados_proyectos.items():
                print(f"  {valor}: {cantidad}")

        if duplicados_ruc:
            print("\nRUC duplicados:")
            for valor, cantidad in duplicados_ruc.items():
                print(f"  {valor}: {cantidad}")

        print("\nVALIDACIONES")
        print("-" * 60)

        productos_sin_descripcion = [
            p["codigo"]
            for p in productos
            if not p["descripcion"]
        ]

        productos_sin_unidad = [
            p["codigo"]
            for p in productos
            if not p["unidad"]
        ]

        ruc_invalidos = [
            p
            for p in proveedores
            if p["ruc"] and len(p["ruc"]) != 11
        ]

        print(
            f"Productos sin descripción : "
            f"{len(productos_sin_descripcion)}"
        )

        print(
            f"Productos sin unidad      : "
            f"{len(productos_sin_unidad)}"
        )

        print(
            f"RUC con longitud != 11    : "
            f"{len(ruc_invalidos)}"
        )

        print("\nPRIMEROS 5 PRODUCTOS")
        print("-" * 60)

        for producto in productos[:5]:
            print(
                producto["codigo"],
                "|",
                producto["descripcion"],
                "|",
                producto["marca"],
                "|",
                producto["unidad"],
            )

        print()
        print("=" * 60)
        print("NO SE MODIFICO EL EXCEL.")
        print("NO SE INSERTARON DATOS EN POSTGRESQL.")
        print("=" * 60)

    finally:
        if libro is not None:
            libro.Close(SaveChanges=False)

        if excel is not None:
            excel.Quit()


if __name__ == "__main__":
    main()