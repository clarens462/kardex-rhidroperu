# Respaldos y restauración

## Windows

Todos los comandos se ejecutan desde la carpeta del código:

```bat
cd D:\Ganvexa\Kardex
backend\.venv\Scripts\python.exe instalacion\windows\kardex_windows.py respaldar
```

### Qué contiene un respaldo

`<BASE>\Respaldos\kardex-<base>-AAAAMMDD-HHMMSS\`:

| Archivo | Contenido |
| --- | --- |
| `db.dump` | `pg_dump -Fc` de la base, consistente, tomado sin detener Kardex |
| `globales.sql` | Roles de PostgreSQL **sin** contraseñas |
| `conteos.json` | Filas por tabla, versión de migración y del código |
| `datos-aplicacion.zip` | `Datos\aplicacion`: adjuntos, clave maestra de la organización, custodia y material GRE |
| `archivos-privados.zip` | Logos |
| `instancia.json` | Configuración de la instalación |
| `secretos.sha256` | Huellas de los secretos (no los secretos) |
| `SHA256SUMS` | Huellas de todos los archivos anteriores |

> **Los respaldos contienen datos de la empresa** (y la clave maestra de la organización dentro de
> `datos-aplicacion.zip`). Guárdelos cifrados y fuera de este equipo. Los **secretos** de `Datos\secrets` no se incluyen:
> cópielos aparte, en un lugar seguro, una vez después de instalar. Sin ellos no se puede volver a iniciar la misma
> instalación en otro equipo.

### Verificar un respaldo

```bat
backend\.venv\Scripts\python.exe instalacion\windows\kardex_windows.py verificar-respaldo <carpeta del respaldo>
```

Comprueba las huellas, restaura el volcado en una base **temporal** del mismo servidor, compara las filas de cada tabla
con `conteos.json` y elimina la base temporal. La base en uso no se toca. Haga esta verificación con cada respaldo
importante.

### Restaurar

```bat
backend\.venv\Scripts\python.exe instalacion\windows\kardex_windows.py restaurar <carpeta del respaldo> --confirmo
```

La restauración **no borra nada**: crea una base nueva (`<base>_rest_AAAAMMDDHHMMSS`), comprueba que sus conteos coincidan
con el respaldo, vuelve a conceder los accesos de los workers GRE, pasa la instalación a esa base y reinicia la API y la
web. La base anterior queda en PostgreSQL y su nombre se anota en `Datos\instancia.json` (`bases_anteriores`) por si
necesita volver: cambie `base_datos` a la anterior, ejecute `Detener-Kardex.cmd` y vuelva a abrir.

Los adjuntos y logos del respaldo (`datos-aplicacion.zip`, `archivos-privados.zip`) se restauran a mano si se perdieron:
con Kardex detenido, descomprímalos sobre `Datos\aplicacion` y `Datos\archivos-privados`.

### Restaurar en otro equipo

> Procedimiento documentado pero **todavía no ensayado** en un segundo equipo (ver ESTADO_SEGURIDAD.md, pruebas pendientes).

1. Instale Kardex en el equipo nuevo con el mismo perfil.
2. Detenga Kardex y copie desde los secretos del equipo original `jwt_secret`, `gre_envoltura`, `kardex_app_db` y
   `gre_worker_db` sobre los de `Datos\secrets`. **Conserve** el `postgres_superuser` del equipo nuevo: es la contraseña
   de su propio servidor PostgreSQL. Las contraseñas de los demás roles se vuelven a fijar desde estos archivos durante
   la restauración (`init_demo.py permisos`).
3. Abra Kardex y ejecute `restaurar` con el respaldo; después descomprima `datos-aplicacion.zip` y
   `archivos-privados.zip` como se indica arriba.
4. Las credenciales SUNAT GRE guardadas con DPAPI pertenecen a la cuenta de Windows original y no se pueden abrir en otro
   equipo: vuelva a registrarlas en «Conexión SUNAT GRE».

## Linux / Docker

`deploy/cloud-demo/scripts/respaldar.sh`, `respaldo_externo.sh` (copia cifrada), `restaurar.sh` y
`recuperar_maquina_nueva.sh`. Procedimiento completo: [deploy/cloud-demo/RESPALDO_Y_RECUPERACION.md](deploy/cloud-demo/RESPALDO_Y_RECUPERACION.md).
El hallazgo pendiente sobre la procedencia de un respaldo externo está descrito en [ESTADO_SEGURIDAD.md](ESTADO_SEGURIDAD.md).

## Recomendación

| Frecuencia | Acción |
| --- | --- |
| Diario | `respaldar` (puede programarse con el Programador de tareas de Windows) |
| Semanal | `verificar-respaldo` del último respaldo y copia fuera del equipo |
| Antes de actualizar | `actualizar` ya respalda automáticamente |
