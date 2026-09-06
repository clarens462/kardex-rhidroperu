from pathlib import Path

import win32com.client


RAIZ = Path(__file__).resolve().parents[1]

ARCHIVO = (
    RAIZ
    / "data"
    / "legacy"
    / "KARDEX_RHIDROPERU.xlsm"
)


def obtener_encabezados(tabla):
    valores = tabla.HeaderRowRange.Value

    if not valores:
        return []

    if isinstance(valores[0], tuple):
        valores = valores[0]

    return [
        str(valor).strip() if valor is not None else ""
        for valor in valores
    ]


def cantidad_filas(tabla):
    if tabla.DataBodyRange is None:
        return 0

    return tabla.DataBodyRange.Rows.Count


def main():
    if not ARCHIVO.exists():
        raise FileNotFoundError(
            f"No se encontró:\n{ARCHIVO}"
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

        print()
        print("=" * 80)
        print("ESTRUCTURA REAL DEL KARDEX RHIDROPERU")
        print("=" * 80)

        for hoja in libro.Worksheets:
            if hoja.ListObjects.Count == 0:
                continue

            print()
            print("#" * 80)
            print(f"HOJA: {hoja.Name}")
            print("#" * 80)

            for tabla in hoja.ListObjects:
                print()
                print(f"TABLA: {tabla.Name}")
                print(
                    f"FILAS: {cantidad_filas(tabla)}"
                )

                encabezados = obtener_encabezados(
                    tabla
                )

                print("COLUMNAS:")

                for indice, encabezado in enumerate(
                    encabezados,
                    start=1,
                ):
                    print(
                        f"  {indice:02d}. "
                        f"{encabezado}"
                    )

        print()
        print("=" * 80)
        print("FIN DE LA REVISION")
        print("NO SE MODIFICO EL ARCHIVO.")
        print("=" * 80)

    finally:
        if libro is not None:
            libro.Close(
                SaveChanges=False
            )

        if excel is not None:
            excel.Quit()


if __name__ == "__main__":
    main()