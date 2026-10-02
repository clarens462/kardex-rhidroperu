# Kardex RHidroperu --- Lecciones de Scripts PowerShell

## Propósito

Este documento registra errores y reglas aprendidas durante la
automatización del proyecto Kardex RHidroperu para evitar repetir
problemas en futuros scripts.

------------------------------------------------------------------------

## Regla 1 --- Scripts para pegar directamente en la terminal

Los scripts que se entreguen para copiar y pegar en una sesión
interactiva de PowerShell deben estar diseñados específicamente para una
terminal interactiva.

### Evitar

No usar como mecanismo normal de error al final de un bloque pegado:

``` powershell
exit 1
```

En una sesión interactiva, `exit 1` puede cerrar el proceso de
PowerShell. En VS Code esto puede producir:

> The terminal process ... terminated with exit code: 1.

### Preferir

Usar `try { ... } catch { ... }` y, en caso de fallo, mostrar claramente
el error sin cerrar la sesión.

``` powershell
try {
    # trabajo
}
catch {
    Write-Host "ERROR = $($_.Exception.Message)"
    Write-Host "LINEA = $($_.InvocationInfo.ScriptLineNumber)"
    Write-Host "RESULTADO = FAIL"
}
```

Si el bloque necesita abortar una operación dentro de una función o
script real, elegir el mecanismo de retorno según el contexto. No cerrar
innecesariamente la consola interactiva.

------------------------------------------------------------------------

## Regla 2 --- Evitar here-strings en bloques largos pegados

Se produjo un problema al utilizar:

``` powershell
$Content = @'
...
'@
```

PowerShell quedó en modo de continuación (`>>`) esperando el delimitador
final. Esto hace que parezca que el script está "pegado".

### Para scripts largos

Preferir:

``` powershell
$Lines = @(
    "línea 1"
    "línea 2"
    "línea 3"
)

Set-Content -LiteralPath $File -Value $Lines -Encoding utf8
```

Esto reduce el riesgo de delimitadores faltantes, comillas mal cerradas,
bloques incompletos y terminales atrapadas en `>>`.

------------------------------------------------------------------------

## Regla 3 --- No cerrar la terminal ante un error de diagnóstico

Un diagnóstico debe dejar la sesión disponible para continuar.

El patrón preferido es:

``` powershell
try {
    # diagnóstico
}
catch {
    Write-Host ""
    Write-Host "===== FAIL ====="
    Write-Host "ERROR = $($_.Exception.Message)"
    Write-Host "LINEA = $($_.InvocationInfo.ScriptLineNumber)"
    Write-Host ""
}
```

No utilizar `exit 1` en bloques destinados a ser pegados directamente en
la terminal interactiva, salvo que explícitamente se haya creado un
archivo `.ps1` que deba funcionar como proceso independiente y se haya
indicado ese comportamiento.

------------------------------------------------------------------------

## Regla 4 --- Los archivos de diagnóstico van dentro del proyecto

No guardar archivos temporales de Kardex en:

``` text
C:\Users\...\AppData\Local\Temp
```

Los diagnósticos deben utilizar una carpeta controlada dentro del
proyecto:

``` text
C:\Proyectos\kardex-rhidroperu\.kardex-ai\diagnostics\
```

Estructura recomendada:

``` text
.kardex-ai
└── diagnostics
    ├── authorization-source
    ├── authorization-contract-map
    ├── authorization-schema-impact
    └── ...
```

Cada ejecución debe tener su propio directorio:

``` text
run-YYYYMMDD-HHMMSS
```

------------------------------------------------------------------------

## Regla 5 --- Preflight / trabajo / postflight

Los scripts de modificación o generación deben seguir, cuando
corresponda:

``` text
PREFLIGHT
    ↓
OPERACIÓN
    ↓
VERIFY
    ↓
POSTFLIGHT
```

El resultado debe indicar explícitamente:

``` text
DATABASE          = NO MODIFICADA
BACKEND           = NO MODIFICADO
FRONTEND          = NO MODIFICADO
MIGRATIONS        = NO EJECUTADAS
```

cuando el script sea de solo lectura.

------------------------------------------------------------------------

## Regla 6 --- No asumir archivos ni rutas

Antes de utilizar una ruta:

``` powershell
Test-Path -LiteralPath $Path
```

Si no existe, detener la operación con un mensaje claro.

No asumir que existe `generar-contexto.ps1` ni ningún otro script que no
haya sido verificado.

------------------------------------------------------------------------

## Regla 7 --- No asumir funciones, tablas ni columnas

Aplicar siempre el Reuse Gate:

1.  Buscar si ya existe.
2.  Determinar dónde se utiliza.
3.  Verificar su firma/estructura real.
4.  Evaluar impacto.
5.  Reutilizar cuando corresponda.
6.  Solo crear algo nuevo si está justificado.

No generar código basándose en nombres supuestos.

------------------------------------------------------------------------

## Regla 8 --- Antes de modificar, verificar el estado real

Los diagnósticos deben ser de solo lectura cuando todavía estamos
descubriendo la arquitectura.

Nunca ejecutar una migración simplemente porque "parece necesaria".

Orden:

``` text
Diagnóstico
→ Contrato
→ Schema Impact
→ Reuse Gate
→ Diseño de migración
→ Revisión
→ Implementación
→ Tests
→ E2E
```

------------------------------------------------------------------------

## Incidente registrado --- 2026-10-02

### Síntoma

VS Code mostró:

``` text
The terminal process
"C:\Users\ACER\AppData\Local\Microsoft\WindowsApps\Microsoft.PowerShell_8wekyb3d8bbwe\pwsh.exe"
terminated with exit code: 1.
```

### Causa de diseño identificada

El script entregado para ejecución interactiva contenía:

``` powershell
exit 1
```

dentro del `catch`.

Ese patrón puede cerrar la instancia interactiva de PowerShell cuando el
bloque falla.

### Acción preventiva

A partir de este incidente:

-   Los scripts para copiar/pegar usarán `try/catch`.
-   No usarán `exit 1` para manejar errores en una consola interactiva.
-   Los scripts largos no usarán here-strings como mecanismo principal
    para construir documentos.
-   Los errores se imprimirán y la terminal permanecerá disponible.
-   Se verificará el resultado antes de continuar con el siguiente paso.

------------------------------------------------------------------------

## Incidente anterior --- PowerShell `>>`

### Síntoma

La consola quedó mostrando repetidamente:

``` text
>>
```

### Causa

PowerShell estaba esperando el cierre de un bloque multilinea,
especialmente un here-string:

``` powershell
@'
...
'@
```

### Acción preventiva

Para documentos largos, utilizar una matriz `$Lines` y `Set-Content`.

------------------------------------------------------------------------

## Regla final

El objetivo no es solamente que un script "funcione".

Debe ser:

-   seguro;
-   reproducible;
-   reversible cuando corresponda;
-   claro en sus resultados;
-   compatible con ejecución interactiva;
-   sin cerrar inesperadamente la terminal;
-   sin modificar BD/backend/frontend cuando el paso sea diagnóstico;
-   y con evidencia verificable del resultado.

------------------------------------------------------------------------

## Estado

Documento creado para registrar las lecciones de scripting de Kardex
RHidroperu.

Estas reglas deben considerarse antes de generar futuros scripts
PowerShell para el proyecto.

---

## Incidente adicional — 2026-10-02 — COMMIT SCOPE REPORT REVIEW

### Problema 1

El primer script de revisión buscaba encabezados de sección mediante comparación exacta y no toleraba diferencias de espacios.

### Problema 2

El segundo script normalizó los encabezados y los encontró, pero el algoritmo de extracción devolvió secciones vacías y aun así reportó REPORT_REVIEW = PASS.

### Causa

El criterio de éxito verificaba únicamente la ejecución del script y no la evidencia extraída.

### Regla nueva

Un script de validación solo puede declarar PASS cuando verifica el resultado esperado y la evidencia mínima necesaria. La ausencia de excepción no constituye por sí sola una validación exitosa.

### Prevención

Para revisiones críticas, preferir lectura directa verificable del archivo, validación de contenido y conteos esperados antes de declarar PASS.

---

## Incidente — AUTHORIZATION BASELINE SYNC V2

Fecha: 2026-10-02

Problema:
El script de sincronización produjo ParserError al construir bloques extensos de texto dentro de arrays de strings.

Síntoma:
PowerShell indicó Token inesperado en una línea de texto del bloque de arquitectura.

Impacto:
El script no se ejecutó porque el error ocurrió durante el parseo.

Regla:
Para scripts PowerShell pegados directamente en consola, evitar bloques extensos de texto con muchas comillas.

Prevención:
Preferir funciones simples de escritura por línea o bloques controlados y validar el script antes de ejecutar operaciones Git.

Regla adicional:
Las rutas provenientes de Git deben normalizarse antes de compararlas con rutas construidas por PowerShell.

---

## Incidente - FINAL BASELINE COMMIT GATE V1

Fecha: 2026-10-02

Problema:
El gate busco un marcador Unicode exacto: Area = Modulo.
La salida de Git fue interpretada con caracteres Unicode alterados en PowerShell.

Sintoma:
El documento contenia la regla arquitectonica, pero el gate reporto AUTHORIZATION_TARGET_MARKER_MISSING.

Causa del gate:
El validador dependia de una cadena exacta con caracteres no ASCII.

Solucion:
Los gates deben validar marcadores ASCII estables o reglas estructurales.

Regla:
No utilizar coincidencias literales de texto Unicode como unica evidencia para validar arquitectura.

Prevencion:
Preferir marcadores ASCII, identificadores, encabezados estables y verificaciones estructurales.

Nota:
Git conserva los bytes del archivo; el problema observado fue de interpretacion de salida del comando dentro del gate.

---

## Incidente - FINAL BASELINE COMMIT GATE V2

Fecha: 2026-10-02

Problema:
El gate V2 busco el marcador ASCII multi-tenant usando comparacion sensible a mayusculas.

El documento objetivo contenia MULTI-TENANT en mayusculas.

Resultado:
El gate reporto AUTHORIZATION_TARGET_MARKER_MISSING aunque la regla arquitectonica estaba presente.

Causa:
El validador utilizo String.Contains con comparacion sensible a mayusculas y minusculas.

Solucion:
Los markers de los gates deben compararse de forma case-insensitive cuando la regla validada no depende de capitalizacion.

Regla:
La capitalizacion de un marker no debe provocar un falso negativo del gate.

Prevencion:
Utilizar StringComparison.OrdinalIgnoreCase para markers ASCII estables.
