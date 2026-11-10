# UAT-008 — Obras de cliente, establecimientos fiscales y vista previa ordenada de la GRE simulada

Estado: **CANDIDATO en rama de revisión** `feat/uat-008-obras-cliente-gre` (sobre `4b42ccf`, UAT-001..007). No integrado en OWNER_UAT ni en otras ramas.

> **Pendiente de dictamen tributario especializado.** Esta mejora implementa una regla operativa prudente y estricta. **No afirma conformidad tributaria final.** Antes de usarla en operaciones reales debe confirmarlo un especialista en cuatro puntos:
> 1. cómo clasificar tributariamente el traslado de materiales propios a una obra de cliente (13 con sustento, u otro motivo);
> 2. cuándo ese destino es o no establecimiento del remitente;
> 3. si el motivo elegido exige o no códigos de establecimiento;
> 4. qué campos son obligatorios en cada combinación de motivo y modalidad.

## 1. Diagnóstico del modelo actual (UAT-005/007)

| Elemento | Situación previa |
|---|---|
| Almacenes | Dirección, ubigeo y `codigo_establecimiento_sunat`. Son de la empresa y sirven de partida. |
| Proyectos/obras | Dirección y ubigeo (las torres y frentes heredan la del principal) y `codigo_establecimiento_sunat`. **No había una condición fiscal del lugar.** |
| Puntos de recepción | El proyecto y sus hijos activos con ubicación propia (torres, frentes o etapas). No había un «punto de recepción interno» ni un responsable de recepción. |
| Matriz de campos | Exige el código de partida y de llegada solo con el motivo 04; en los demás motivos el código es opcional y la pantalla no lo envía. |
| Validación oficial (`gre_externa._traslado`) | Con 04 exige ambos códigos **antes** de cualquier otra comprobación. |

Problemas encontrados:
- **Cualquier proyecto con código se trataba como establecimiento propio.** No había forma de decir «obra de cliente», así que nada impedía elegir 04 hacia ella.
- **El mensaje de error no explicaba el problema real.** Con 04 hacia una obra de cliente, el rechazo decía «requiere el código de establecimiento», cuando el problema era el motivo.
- **13 servía de atajo entre establecimientos propios**, y bastaba cualquier descripción.
- **«Revisar resumen» era una lista de datos sueltos**, no una guía. Además no coincidía con el PDF.

## 2. Matriz por tipo de ubicación

| Tipo de ubicación | Requisito fiscal | Campos obligatorios de llegada | Campos opcionales | Motivo compatible |
|---|---|---|---|---|
| Establecimiento fiscal propio | Anexo registrado en el RUC de la empresa | Dirección y ubigeo. Con 04: código de establecimiento (4 dígitos, nunca 0000) | Punto de recepción interno | **04** si el destinatario es la propia empresa. 13 solo si el destinatario es otro. |
| Obra o ubicación de cliente | No es establecimiento del remitente | Dirección y ubigeo | Punto de recepción interno | 13 con sustento (≥ 10 caracteres), o el que dictamine el especialista. **Nunca 04.** |
| Punto operativo / recepción | Espacio operativo; no es establecimiento | Dirección y ubigeo | Punto de recepción interno | Igual que obra de cliente. **Nunca 04.** |
| Otro punto físico | No es establecimiento | Dirección y ubigeo | Punto de recepción interno | Igual que obra de cliente. **Nunca 04.** |
| Sin clasificar (registros anteriores) | Desconocido | Comportamiento de UAT-005 | Comportamiento de UAT-005 | Comportamiento de UAT-005 |

Se mantiene la matriz por motivo y modalidad de UAT-005:
- vehículo y conductor según 01, 02 o M1/L;
- comprador obligatorio en 03;
- llegada no aplica en 18.

Las demás combinaciones siguen el catálogo 20 local y siguen pendientes de dictamen.

## 3. Cambios mínimos

- **Migración aditiva `b9d0e1f2a3b4`.** Agrega a `proyectos` dos columnas nulas: `clasificacion_ubicacion` y `punto_recepcion`.
  - Una restricción permite el código SUNAT solo en un establecimiento propio o en una fila sin clasificar.
  - No asigna valores: ninguna obra se clasifica sola y no se crean permisos.
- **Maestros.** Nueva ruta `PUT /api/maestros-gre/proyectos/{id}/recepcion`, con el permiso existente `proyectos.editar` y auditoría `ACTUALIZAR_RECEPCION_PROYECTO`.
  - La ruta de UAT-005 `/establecimiento` también rechaza un código en un lugar no propio.
  - La pantalla Maestros → Proyectos muestra «Condición fiscal del lugar» y «Punto de recepción interno», y solo pide el código si el lugar es propio.
- **Servidor (`exigir_destino`).** Se aplica antes de la validación oficial y de la matriz, para dar el motivo real del rechazo:
  - 04 hacia un lugar no propio se rechaza, también si la dirección se escribió a mano;
  - no se consigna un código de llegada hacia un lugar no propio;
  - 13 hacia un establecimiento propio con la propia empresa como destinatario se rechaza («corresponde el motivo 04»);
  - 13 exige un sustento de al menos 10 caracteres.
- **Autocompletado.** Propone el código solo si el lugar es propio o está sin clasificar. Informa la condición y el punto de recepción, y los guarda en la instantánea de la guía (`origen_datos.campos.llegada`).
- **Vista previa** (`POST /api/gre-simulada/vista-previa`). Ejecuta la emisión completa dentro de un savepoint que siempre se revierte: guardián, matriz, destino, maestros y simulación FIFO. No queda guía, número ni auditoría. Devuelve el número previsto.
- **PDF V2.** Las guías emitidas desde UAT-008 (`origen_datos.documento = GRE_SIM_DOC_V2`) se imprimen con la misma estructura que la vista previa. Las anteriores conservan su PDF byte a byte (generador V1 intacto). Ambos mantienen:
  - la banda superior y la marca diagonal de simulación;
  - las tres leyendas de ensayo;
  - ningún QR, hash ni serie oficial.

## 4. ¿Reutiliza el visor documental?

La vista previa es una **representación HTML nueva** (`GreSimuladaDocumento`). Muestra la respuesta del servidor con la misma distribución que el PDF V2 (sección 4.1).

No se usa el visor de UAT-002 antes de emitir porque todavía no hay documento. Ese visor sigue mostrando el PDF de la guía emitida («Ver documento»).

### 4.1 Diseño documental (revisión con la imagen de referencia)

Se tomó de la imagen de referencia del usuario **solo la estructura** de una guía impresa. No se copiaron logos, marcas, datos fiscales, resúmenes de firma ni QR. La vista previa y el PDF V2 siguen el mismo orden:

1. Banda roja «DOCUMENTO SIMULADO — SIN VALIDEZ TRIBUTARIA · No emitido por SUNAT · No autoriza traslado real».
2. Cabecera:
   - a la izquierda, el emisor de ensayo, el almacén de origen y el proyecto;
   - a la derecha, un recuadro con el R.U.C., «GUÍA DE REMISIÓN REMITENTE», «ENSAYO · SIMULADA» y el número (en la vista previa, el número previsto, que se confirma al emitir).
3. Líneas «Etiqueta : valor» para:
   - la fecha de emisión y la de inicio del traslado;
   - los puntos de partida y de llegada, con la condición del lugar y el punto de recepción.
4. Recuadros:
   - a la izquierda, destinatario (y comprador o proveedor si el motivo los lleva) y empresa de transportes;
   - a la derecha, unidad de transporte y conductor.
5. Referencia interna: la entrega del almacén al proyecto.
6. Tabla de bienes: N.º, código, descripción, cantidad y U.M.
7. Observaciones.
8. Pie:
   - a la izquierda, el motivo del traslado y su sustento;
   - a la derecha, el peso bruto total, el número de ítems y la modalidad.
9. Aviso de ensayo con borde rojo **donde una guía real lleva el QR**: sin QR, hash, firma digital ni CDR.

El PDF conserva además, en cada página, la marca diagonal y las leyendas de UAT-004 arriba y abajo, y la tabla de respuestas del simulador. Las guías anteriores a UAT-008 siguen imprimiéndose con el generador V1, byte a byte.

## 5. Lo que no se hizo

- **Responsable de recepción.** Ese concepto no existe en Kardex y no se inventó.
- **Código de establecimiento del destinatario.** Cuando la obra de un cliente esté registrada como anexo del cliente, el código **no** se consigna: queda como decisión del especialista.
- No se tocaron:
  - el gate oficial V6, el despacho real ni SUNAT;
  - OWNER_UAT 5230, la instancia 5270 ni las bases persistentes.
