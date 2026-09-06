from collections import Counter, defaultdict
from pathlib import Path

import win32com.client


RAIZ = Path(__file__).resolve().parents[1]

ARCHIVO = (
    RAIZ
    / "data"
    / "legacy"
    / "KARDEX_RHIDROPERU.xlsm"
)


def texto(valor):
    if valor is None:
        return ""

    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))

    return str(valor).strip()


def numero(valor):
    if valor in (None, ""):
        return 0.0

    return float(valor)


def filas_tabla(tabla):
    if tabla.DataBodyRange is None:
        return []

    valores = tabla.DataBodyRange.Value

    if valores is None:
        return []

    if valores and not isinstance(valores[0], tuple):
        return [list(valores)]

    return [list(fila) for fila in valores]


def main():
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

        # -------------------------------------------------
        # MOVIMIENTOS
        # -------------------------------------------------

        hoja_mov = libro.Worksheets("MOVIMIENTOS")
        tabla_mov = hoja_mov.ListObjects("tblMovimientos")

        movimientos = [
            fila
            for fila in filas_tabla(tabla_mov)
            if texto(fila[0])
        ]

        ids_movimiento = {
            texto(fila[0])
            for fila in movimientos
        }

        tipos = Counter(
            texto(fila[2]).upper()
            for fila in movimientos
        )

        # Cabecera de una operación legacy.
        grupos = set()

        for fila in movimientos:
            clave = (
                texto(fila[2]).upper(),  # Tipo
                fila[1],                # Fecha
                texto(fila[3]),         # Proyecto
                texto(fila[4]),         # Proveedor
                texto(fila[5]),         # Tipo doc.
                texto(fila[6]),         # N° doc.
            )

            grupos.add(clave)

        grupos_por_tipo = Counter(
            clave[0]
            for clave in grupos
        )

        # -------------------------------------------------
        # LOTES
        # -------------------------------------------------

        hoja_lotes = libro.Worksheets("LOTES")
        tabla_lotes = hoja_lotes.ListObjects("tblLotes")
        lotes = filas_tabla(tabla_lotes)

        ids_lotes = {
            texto(fila[0])
            for fila in lotes
            if texto(fila[0])
        }

        origenes_lote = [
            texto(fila[13])
            for fila in lotes
            if texto(fila[13])
        ]

        origenes_faltantes = [
            origen
            for origen in origenes_lote
            if origen not in ids_movimiento
        ]

        tipos_lote = Counter(
            texto(fila[2]).upper()
            for fila in lotes
        )

        # -------------------------------------------------
        # CONSUMOS FIFO
        # -------------------------------------------------

        hoja_fifo = libro.Worksheets(
            "CONSUMO_FIFO"
        )

        tabla_fifo = hoja_fifo.ListObjects(
            "tblConsumoFIFO"
        )

        consumos = filas_tabla(tabla_fifo)

        fifo_mov_faltantes = []
        fifo_lote_faltantes = []

        for fila in consumos:
            id_mov = texto(fila[1])
            id_lote = texto(fila[9])

            if id_mov not in ids_movimiento:
                fifo_mov_faltantes.append(id_mov)

            if id_lote not in ids_lotes:
                fifo_lote_faltantes.append(id_lote)

        # -------------------------------------------------
        # STOCK vs LOTES
        # -------------------------------------------------

        hoja_stock = libro.Worksheets("STOCK")
        tabla_stock = hoja_stock.ListObjects("tblStock")
        stock = filas_tabla(tabla_stock)

        saldo_lotes = defaultdict(float)

        for fila in lotes:
            codigo = texto(fila[3])
            disponible = numero(fila[10])

            saldo_lotes[codigo] += disponible

        diferencias_stock = []

        for fila in stock:
            codigo = texto(fila[0])
            stock_excel = numero(fila[9])
            stock_lotes = saldo_lotes[codigo]

            if abs(stock_excel - stock_lotes) > 0.0001:
                diferencias_stock.append(
                    (
                        codigo,
                        stock_excel,
                        stock_lotes,
                    )
                )

        # -------------------------------------------------
        # INFORME
        # -------------------------------------------------

        print()
        print("=" * 70)
        print("VALIDACION HISTORICA - KARDEX RHIDROPERU")
        print("=" * 70)

        print("\nMOVIMIENTOS")
        print("-" * 70)
        print(
            f"Filas validas             : "
            f"{len(movimientos)}"
        )
        print(
            f"Cabeceras calculadas      : "
            f"{len(grupos)}"
        )

        for tipo, cantidad in sorted(
            tipos.items()
        ):
            print(
                f"Detalles {tipo:<14}: "
                f"{cantidad}"
            )

        print("\nCABECERAS POR TIPO")
        print("-" * 70)

        for tipo, cantidad in sorted(
            grupos_por_tipo.items()
        ):
            print(
                f"{tipo:<20}: {cantidad}"
            )

        print("\nLOTES")
        print("-" * 70)
        print(
            f"Total lotes               : "
            f"{len(lotes)}"
        )

        for tipo, cantidad in sorted(
            tipos_lote.items()
        ):
            print(
                f"{tipo:<20}: {cantidad}"
            )

        print(
            f"Origenes inexistentes     : "
            f"{len(origenes_faltantes)}"
        )

        print("\nFIFO")
        print("-" * 70)
        print(
            f"Consumos FIFO             : "
            f"{len(consumos)}"
        )
        print(
            f"Movimientos inexistentes  : "
            f"{len(fifo_mov_faltantes)}"
        )
        print(
            f"Lotes inexistentes        : "
            f"{len(fifo_lote_faltantes)}"
        )

        print("\nSTOCK")
        print("-" * 70)
        print(
            f"Productos en stock        : "
            f"{len(stock)}"
        )
        print(
            f"Diferencias stock/lotes   : "
            f"{len(diferencias_stock)}"
        )

        if diferencias_stock:
            print("\nDIFERENCIAS ENCONTRADAS:")

            for (
                codigo,
                stock_excel,
                stock_lotes,
            ) in diferencias_stock:
                print(
                    f"{codigo}: "
                    f"Excel={stock_excel} | "
                    f"Lotes={stock_lotes}"
                )

        errores = (
            len(origenes_faltantes)
            + len(fifo_mov_faltantes)
            + len(fifo_lote_faltantes)
            + len(diferencias_stock)
        )

        print()
        print("=" * 70)

        if errores == 0:
            print(
                "RESULTADO: HISTORIAL CONSISTENTE "
                "Y LISTO PARA MIGRAR"
            )
        else:
            print(
                f"RESULTADO: SE DETECTARON "
                f"{errores} PROBLEMAS"
            )

        print("=" * 70)

        print(
            "\nNO SE INSERTARON DATOS "
            "EN POSTGRESQL."
        )

    finally:
        if libro is not None:
            libro.Close(
                SaveChanges=False
            )

        if excel is not None:
            excel.Quit()


if __name__ == "__main__":
    main()