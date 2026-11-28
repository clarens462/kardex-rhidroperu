# Actualización

Actualizar cambia el **código** (`<BASE>\Kardex`); los datos viven en `<BASE>\Datos` y no se tocan.

## Windows

```bat
cd D:\Ganvexa\Kardex
backend\.venv\Scripts\python.exe instalacion\windows\kardex_windows.py actualizar
```

Pasos que ejecuta, en este orden, deteniéndose ante el primer problema:

1. Exige que el código no tenga cambios locales y que la rama siga a una rama de GitHub (normalmente `master`).
2. `git fetch` y comprueba que la actualización sea un **avance rápido** (la copia local no tiene commits propios).
3. Si la versión nueva trae cambios en `backend/migrations`, `deploy/migrations` o `deploy/sql`, **se detiene sin cambiar
   nada** (ver «Migraciones»).
4. Hace un respaldo completo (como `respaldar`).
5. Aplica el código nuevo (`git merge --ff-only`) y anota la versión anterior en `Datos\run\version_anterior.txt`.
6. Actualiza paquetes de Python y de la web solo si cambiaron, y recompila la web.
7. Comprueba que la versión de base que espera el código sea la que tiene la base.
8. Reinicia solo la API y la web (PostgreSQL sigue funcionando) y compara las filas de cada tabla antes y después.

Si algo falla después del paso 5, el mensaje indica cómo volver al código anterior:

```bat
git -C D:\Ganvexa\Kardex reset --keep <versión anterior>
backend\.venv\Scripts\python.exe instalacion\windows\kardex_windows.py dependencias
```

`actualizar --sin-git` omite los pasos de Git (útil si el código se actualizó a mano): respalda, revisa dependencias,
verifica la versión de base y reinicia.

## Migraciones

Cuando una versión nueva trae migraciones, el procedimiento es manual y revisado:

1. Leer las notas de la versión y las migraciones nuevas (deben ser aditivas).
2. `respaldar` y `verificar-respaldo`.
3. Ensayar la actualización en una copia: `restaurar` el respaldo en otra instalación de prueba y aplicar allí las
   migraciones con el procedimiento indicado en las notas de la versión.
4. Solo si el ensayo pasa, repetir en la instalación real en un horario sin usuarios.

Ninguna herramienta de este repositorio aplica migraciones automáticamente sobre una base existente.

## Linux / Docker

`deploy/cloud-demo/scripts/actualizar.sh` (respalda, construye imágenes con la nueva etiqueta, se niega si hay migraciones
y revierte solo si la versión nueva no queda sana) y `scripts/revertir.sh`.

## Desde una instalación de prueba anterior

Las instalaciones de prueba anteriores (vistas previas, UAT, candidatas) no se actualizan en su sitio. La forma segura
es instalar Kardex en `<BASE>` y copiar su `pgdata`, `secrets` y datos **con la instalación anterior detenida**, como se
hizo con la vista previa RC2 en el equipo del propietario (su inventario local de instalaciones se guarda fuera del
repositorio, en `<BASE>\Documentacion`), o restaurar un respaldo.
