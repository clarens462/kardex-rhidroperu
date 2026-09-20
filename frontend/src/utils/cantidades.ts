export function esUnidadEntera(
  unidad: string | null | undefined,
): boolean {
  const normalizada =
    (unidad ?? "").trim().toUpperCase();

  return (
    normalizada === "UND"
    || normalizada === "PAR"
  );
}


export function sanitizarCantidad(
  valor: string,
  unidad: string | null | undefined,
): string {
  let limpio = valor
    .replace(",", ".")
    .replace(/[^0-9.]/g, "");

  const primerPunto = limpio.indexOf(".");

  if (primerPunto >= 0) {
    limpio =
      limpio.slice(0, primerPunto + 1)
      + limpio
        .slice(primerPunto + 1)
        .replaceAll(".", "");
  }

  if (esUnidadEntera(unidad)) {
    return limpio.split(".")[0];
  }

  const partes = limpio.split(".");

  if (partes.length === 1) {
    return partes[0];
  }

  return (
    partes[0]
    + "."
    + partes[1].slice(0, 2)
  );
}


export function formatearCantidad(
  valor: number | string | null | undefined,
): string {
  if (
    valor === null
    || valor === undefined
  ) {
    return "-";
  }

  const numero = Number(valor);

  if (!Number.isFinite(numero)) {
    return String(valor);
  }

  return new Intl.NumberFormat(
    "es-PE",
    {
      minimumFractionDigits: 0,
      maximumFractionDigits: 2,
    },
  ).format(numero);
}
