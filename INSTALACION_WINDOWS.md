# Instalación en Windows

Kardex se instala en una carpeta base con cuatro subcarpetas. El código y los datos quedan separados: actualizar o volver
a descargar el código nunca toca los datos.

```
D:\Ganvexa\            (puede ser cualquier carpeta; en adelante <BASE>)
├── Kardex\            código (este repositorio) y los archivos Instalar / Abrir / Detener
├── Datos\             instancia.json, pgdata\ (PostgreSQL), secrets\, aplicacion\ (adjuntos, GRE), archivos-privados\ (logos)
├── Respaldos\         respaldos generados por Kardex
└── Logs\              registros de diagnóstico (kardex-windows.log, api.log, web.log, postgresql.log)
```

## 1. Requisitos

| Requisito | Versión | Cómo instalarlo (PowerShell o Símbolo del sistema) |
| --- | --- | --- |
| Windows | 10 u 11, 64 bits | — |
| Python | 3.12 o superior (probado con 3.14) | `winget install Python.Python.3.14` |
| Node.js | 20 o superior (probado con 26) | `winget install OpenJS.NodeJS.LTS` |
| PostgreSQL | 16 o superior (probado con 18) | `winget install PostgreSQL.PostgreSQL.18` (pide permisos de administrador) |
| Git | cualquiera reciente | `winget install Git.Git` |
| Disco | 2 GB libres | — |

Kardex usa los programas de PostgreSQL para crear **su propio** servidor de datos dentro de `Datos\pgdata`, en el puerto
60789 y solo para este equipo (127.0.0.1). No usa ni modifica el servicio de PostgreSQL de Windows (puerto 5432) ni otras
bases que existan en el equipo. Después de instalar requisitos, cierre y vuelva a abrir la ventana para que Windows los encuentre.

## 2. Descargar el código

```powershell
mkdir D:\Ganvexa
cd D:\Ganvexa
git clone https://github.com/clarens462/kardex-rhidroperu.git Kardex
```

El repositorio es privado: Git pedirá iniciar sesión en GitHub con una cuenta que tenga acceso.

## 3. Instalar

Doble clic en `D:\Ganvexa\Kardex\Instalar-Kardex.cmd`. El instalador:

1. Comprueba los requisitos y explica cómo instalar lo que falte.
2. Crea el entorno de Python (`backend\.venv`), instala los paquetes de la web y la compila.
3. Genera secretos aleatorios propios de este equipo en `Datos\secrets` (contraseñas de PostgreSQL, firma de sesiones y
   clave de custodia GRE). No hay contraseñas fijas en el código; nunca se muestran en pantalla ni en los registros.
4. Crea el servidor PostgreSQL de Kardex con autenticación SCRAM, solo accesible desde este equipo.
5. Crea la base vacía con el esquema completo (100 tablas, índices, restricciones y migraciones), los seis roles con su
   matriz de permisos aprobada y los catálogos técnicos.
6. Le pide los datos de **su** organización: nombre, código, razón social, RUC (se valida el dígito verificador),
   domicilio fiscal, almacén principal con su ubigeo, módulos (GRE, HSE, portal de proveedores) y el usuario
   administrador. La **contraseña del administrador la elige usted** (mínimo 10 caracteres; se escribe dos veces y no se muestra).
7. Crea el acceso directo **GANVEXA KARDEX V10** en el escritorio y abre Kardex en el navegador.

No se cargan empresas, productos, compras, movimientos ni usuarios de ejemplo. Si la instalación se interrumpe, vuelva a
ejecutar `Instalar-Kardex.cmd`: continúa donde quedó y nunca borra datos de una instalación terminada.

### Perfil DEMO (opcional, solo demostraciones)

```bat
Instalar-Kardex.cmd --perfil DEMO --bundle C:\ruta\al\paquete-xsd-sunat
```

Crea una organización y datos **100 % ficticios**, el rótulo «DEMO» en todas las pantallas y la GRE simulada (nunca envía
nada a SUNAT). `--bundle` es la carpeta del paquete XSD público de SUNAT verificado (con `MANIFEST.json`); sin ella no se
prepara el material GRE DEMO. Las contraseñas de los usuarios ficticios quedan en `Datos\credenciales-demo`. No use este
perfil con datos reales.

## 4. Uso diario

| Acción | Cómo |
| --- | --- |
| Abrir Kardex | Doble clic en el acceso directo **GANVEXA KARDEX V10** o en `Abrir-Kardex.cmd`. |
| Detener Kardex | `Detener-Kardex.cmd` |
| Ver el estado | `backend\.venv\Scripts\python.exe instalacion\windows\kardex_windows.py estado` |
| Recrear el acceso directo | `... kardex_windows.py acceso-directo` |

`Abrir-Kardex.cmd` comprueba si cada servicio ya funciona y no inicia duplicados; inicia en orden PostgreSQL → API → web,
verifica que la API y la página respondan y abre `http://127.0.0.1:60787`. Los servicios siguen funcionando aunque cierre
la ventana. Después de reiniciar Windows basta con volver a abrir.

`Detener-Kardex.cmd` detiene solo los procesos cuya línea de comando corresponde a esta instalación (su carpeta `backend`
y su configuración de la web) y el PostgreSQL de su carpeta `Datos\pgdata`. Nunca cierra programas ajenos aunque usen
los mismos puertos.

### Puertos

| Servicio | Puerto | Escucha en |
| --- | --- | --- |
| Web | 60787 | 127.0.0.1 |
| API | 60788 | 127.0.0.1 |
| PostgreSQL de Kardex | 60789 | 127.0.0.1 |

Si otro programa ocupa uno de ellos, Kardex lo informa y no lo cierra. Puede cambiarlos en `Datos\instancia.json`
(sección `puertos`) con Kardex detenido. Para una instalación nueva: `Instalar-Kardex.cmd --puertos 61787,61788,61789`.

Una carpeta de código sirve a **una** instalación. Para tener dos (por ejemplo, una DEMO y otra real) use dos carpetas
base distintas, cada una con su propio `Kardex\`.

## 5. Configuración

| Archivo | Contenido | ¿Secreto? |
| --- | --- | --- |
| `Datos\instancia.json` | perfil, base de datos, puertos, ruta de PostgreSQL, organización inicial | No |
| `Datos\secrets\*` | contraseñas de PostgreSQL, firma JWT, envoltura de la custodia GRE | **Sí**: guárdelos con los respaldos, fuera del equipo |
| `Datos\organizacion-inicial.json` | datos de la organización escritos al instalar | No |
| `instalacion/windows/instancia.example.json` | ejemplo comentado de `instancia.json` | No |
| `backend/.env.example` | variables del backend para ejecutarlo a mano (desarrollo) | Plantilla sin valores |

Los instaladores no usan archivos `.env`: arman el entorno de la API desde `instancia.json` y `Datos\secrets` al iniciarla.

## 6. Solución de problemas

Todos los mensajes indican qué hacer. El detalle queda en `<BASE>\Logs`.

| Mensaje | Causa y solución |
| --- | --- |
| *No se encontró Python 3.12 o superior* | Instale Python (`winget install Python.Python.3.14`), cierre la ventana y vuelva a ejecutar el instalador. |
| *No se encontró PostgreSQL 16 o superior* | `winget install PostgreSQL.PostgreSQL.18` como administrador. |
| *El puerto 6078x lo usa otro programa* | Cierre ese programa o cambie los puertos en `Datos\instancia.json`. Kardex no cierra programas ajenos. |
| *Kardex ya se está abriendo en otra ventana* | Espere unos segundos; el doble clic repetido no inicia duplicados. |
| *La API no respondió en 3 minutos* | Revise `Logs\api.log` (p. ej., secretos ausentes o base detenida). Ejecute `Detener-Kardex.cmd` y vuelva a abrir. |
| *PostgreSQL no pudo iniciar* | Revise `Logs\postgresql.log` (disco lleno, permisos de `Datos`, carpeta copiada mientras estaba en uso). |
| *Falta compilar la web* / *Falta el entorno de Python* | Ejecute `Instalar-Kardex.cmd` (no toca los datos de una instalación terminada). |
| *La instalación quedó incompleta* | Vuelva a ejecutar `Instalar-Kardex.cmd`; continúa donde quedó. |
| No puedo iniciar sesión | Tras 20 intentos fallidos desde el mismo equipo en 15 minutos el inicio de sesión se pausa durante esa ventana. Otro administrador puede restablecer la contraseña desde Administración → Usuarios. |

## 7. Comandos avanzados

`backend\.venv\Scripts\python.exe instalacion\windows\kardex_windows.py <orden>`:

| Orden | Uso |
| --- | --- |
| `instalar [--perfil EMPRESA\|DEMO] [--config ORG.json] [--puertos W,A,P]` | Instalación (también sin preguntas con `--config`). |
| `abrir [--no-navegador]` · `detener` · `estado` | Uso diario. |
| `dependencias` | Reinstala paquetes y recompila la web (no toca datos). |
| `respaldar` · `verificar-respaldo DIR` · `restaurar DIR --confirmo` | Ver [RESPALDOS.md](RESPALDOS.md). |
| `actualizar` | Ver [ACTUALIZACION.md](ACTUALIZACION.md). |
| `acceso-directo` | Crea el acceso directo del escritorio. |

`instalacion\windows\prueba_humo.py` recorre por la API los módulos principales y el validador de integridad del kardex,
sin modificar datos: útil para comprobar una instalación.
