import type {
  CompraHistorialItem,
} from "../../types/compra";

import "./HistorialCompras.css";


interface HistorialComprasProps {
  items: CompraHistorialItem[];
  cargando: boolean;
}


function dinero(
  valor: string | number,
): string {
  const numero = Number(valor);

  if (!Number.isFinite(numero)) {
    return "S/ 0.00";
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      style: "currency",
      currency: "PEN",
      minimumFractionDigits: 2,
    },
  ).format(numero);
}


export function HistorialCompras(
  {
    items,
    cargando,
  }: HistorialComprasProps,
) {

  if (cargando) {
    return (
      <section className="historial-compras-card">
        <div className="historial-compras-empty">
          Cargando historial...
        </div>
      </section>
    );
  }


  if (items.length === 0) {
    return (
      <section className="historial-compras-card">
        <div className="historial-compras-empty">
          No existen compras registradas.
        </div>
      </section>
    );
  }


  return (
    <section className="historial-compras-card">

      <div className="historial-compras-header">
        <div>
          <h2>
            Historial de compras
          </h2>

          <p>
            Compras registradas y estado actual.
          </p>
        </div>
      </div>


      <div className="historial-compras-table-scroll">

        <table className="historial-compras-table">

          <thead>
            <tr>
              <th>ID</th>
              <th>Fecha</th>
              <th>Proveedor</th>
              <th>Documento</th>
              <th>Estado</th>
              <th className="numeric">
                Productos
              </th>
              <th className="numeric">
                Total
              </th>
            </tr>
          </thead>


          <tbody>

            {items.map(
              (compra) => (
                <tr key={compra.id}>

                  <td>
                    {compra.id}
                  </td>

                  <td>
                    {compra.fecha}
                  </td>

                  <td>
                    {compra.proveedor ?? "-"}
                  </td>

                  <td>
                    {compra.numero_documento
                      ?? "Sin documento"}
                  </td>

                  <td>
                    <span
                      className={
                        compra.estado === "ANULADO"
                          ? "historial-compras-status anulado"
                          : "historial-compras-status confirmado"
                      }
                    >
                      {compra.estado}
                    </span>
                  </td>

                  <td className="numeric">
                    {compra.total_productos}
                  </td>

                  <td className="money">
                    {dinero(
                      compra.costo_total,
                    )}
                  </td>

                </tr>
              ),
            )}

          </tbody>

        </table>

      </div>

    </section>
  );
}
