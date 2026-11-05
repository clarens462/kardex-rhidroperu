import fs from "node:fs";
import path from "node:path";

const ROOT = path.resolve("src");

const extensiones = new Set([
  ".ts",
  ".tsx",
  ".css",
  ".html",
]);

const problemas = [
  {
    nombre: "signo ? entre letras",
    regex:
      /[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]\?[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/g,
  },
  {
    nombre: "caracter de reemplazo Unicode",
    regex: /\uFFFD/g,
  },
  {
    nombre: "escape Unicode literal en interfaz",
    regex: /\\u[0-9a-fA-F]{4}/g,
  },
  {
    nombre: "mojibake UTF-8",
    regex: /Ã.|Â.|â€|â€™|â€œ|â€|â€“|â€”/g,
  },
];

const errores = [];

// Reviewed false positives of "signo ? entre letras" only: URL query strings after a path segment
// ("/ruta?param=") and exact lines (file + full trimmed text). A changed line is checked again.
const CONSULTA_URL = /(\/[A-Za-z0-9_-]+)\?(?=[A-Za-z_][A-Za-z0-9_]*=)/g;
const LINEAS_REVISADAS = new Set([
  "src/components/compras/Cotizaciones.tsx|if (!archivo.size || archivo.size > 20 * 1024 * 1024 || !/\\.(pdf|jpe?g|png)$/i.test(archivo.name)) { setError('Selecciona un PDF, JPG, JPEG o PNG no vacío de hasta 20 MB.'); return; }",
  "src/components/UsuariosAdministracion.tsx|setLista(prev=>prev.map(u=>u.id===actualizado.id?actualizado:u));setAviso(`Usuario ${actualizado.username}: ${actualizado.activo?'activo':'inactivo'}.`);",
]);

function revisarArchivo(archivo) {
  const texto = fs.readFileSync(
    archivo,
    "utf8",
  );

  const lineas = texto.split(/\r?\n/);

  const relativo = path.relative(process.cwd(), archivo).split(path.sep).join("/");

  lineas.forEach((linea, indice) => {
    for (const problema of problemas) {
      problema.regex.lastIndex = 0;
      let objetivo = linea;

      if (problema.nombre === "signo ? entre letras") {
        if (LINEAS_REVISADAS.has(`${relativo}|${linea.trim()}`)) continue;
        objetivo = linea.replace(CONSULTA_URL, "$1&");
      }

      if (problema.regex.test(objetivo)) {
        errores.push({
          archivo:
            path.relative(
              process.cwd(),
              archivo,
            ),
          linea: indice + 1,
          tipo: problema.nombre,
          texto: linea.trim(),
        });
      }
    }
  });
}

function recorrer(carpeta) {
  for (
    const entrada of fs.readdirSync(
      carpeta,
      {
        withFileTypes: true,
      },
    )
  ) {
    const ruta = path.join(
      carpeta,
      entrada.name,
    );

    if (entrada.isDirectory()) {
      recorrer(ruta);
      continue;
    }

    if (
      extensiones.has(
        path.extname(
          entrada.name,
        ).toLowerCase(),
      )
    ) {
      revisarArchivo(ruta);
    }
  }
}

recorrer(ROOT);

if (errores.length > 0) {
  console.error(
    "\nERROR: se detectaron textos posiblemente dañados:\n",
  );

  for (const error of errores) {
    console.error(
      `${error.archivo}:${error.linea}`,
    );
    console.error(
      `  ${error.tipo}`,
    );
    console.error(
      `  ${error.texto}\n`,
    );
  }

  process.exit(1);
}

console.log(
  "TEXTOS UTF-8: OK",
);
