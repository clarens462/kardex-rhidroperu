# Ensayo local Linux pendiente

Estado comprobado en este equipo: Windows sin privilegios administrativos; Docker y Podman ausentes; `wsl --list --quiet` devuelve la ayuda de instalación, sin distribución Linux utilizable. No se instalaron herramientas pesadas. **LINUX_DEPLOY_PASS no ejecutado; HTTPS de despliegue no certificado.**

Sin VM local: procedimiento exacto en un VPS temporal, con requisitos y costos a aprobar, en [VPS_REHEARSAL.md](VPS_REHEARSAL.md).

## Preparación reproducible, sin publicación

Usar una VM Linux desechable y aislada, con consola local, disco suficiente y paquetes PostgreSQL/Python/Caddy/GPG ya preparados. Mantener su adaptador externo desconectado durante el ensayo. No reutilizar principal, QA ni el servidor del piloto. Preparar previamente un wheelhouse compatible con el Linux de destino y las versiones de `backend/requirements.txt`. No copiar `.env`, bases ni certificados DEMO a la distribución comercial.

1. Generar el paquete revisado con `build_release.sh` o `package_release.py` tras un build frontend vigente. Copiar únicamente ese paquete a `/opt/kardex/app` de la VM.
2. Verificar `sha256sum -c RELEASE_SHA256SUMS` y ejecutar, en la consola de esa VM:

   ```bash
   KARDEX_WHEELHOUSE=/opt/wheelhouse /opt/kardex/app/deploy/scripts/install.sh localhost /opt/kardex/app rehearsal
   ```

   El modo `rehearsal` no descarga paquetes/wheels, no configura firewall, no usa ACME y configura Caddy exclusivamente en `127.0.0.1:8443`, backend en `127.0.0.1:8020` y PostgreSQL privado. Crea una base vacía; rechaza una instalación no vacía. El worker sigue deshabilitado y su CLI sale 78.
3. Revisar `ss -lntp`: solo listeners locales de la aplicación. Verificar con `caddy validate --config /etc/caddy/Caddyfile`. Para el navegador, usar la CA local de Caddy mediante un perfil desechable; no desactivar TLS ni instalar confianza global automáticamente.
4. Inicializar la organización y su ADMIN con `initialize_admin.py ... --organization-code ENSAYO_VM --organization-name 'Organización de ensayo'` (README §4). Desde la interfaz: crear almacén y proyecto, crear un usuario ALMACEN, asignarlo al proyecto, entrar como ALMACEN, operar y comprobar 403 en administración. Completar login, sesiones, archivos, reportes y GRE offline con datos nuevos y sintéticos, solo en la VM. No otorgar ADMIN universal para ocultar 403. (En Windows esto ya pasó sobre dos instalaciones desechables: diagnóstico `commercial-install-v1`.)
5. Configurar la clave pública GPG de ensayo y ejecutar `backup.sh`; restaurar en otra base vacía con `restore.sh`. Comparar datos/storage, reiniciar servicios y verificar persistencia. Conservar recibo, hashes, resumen y capturas finales; no declarar PASS por ejecutar solo el instalador.
6. Apagar y verificar la VM desechable al cerrar. Conservar el resultado compacto y eliminar únicamente recursos propios con procedencia confirmada.

## Aislamiento de pruebas Python

En Linux preparado, ejecutar desde `backend`:

```bash
../deploy/scripts/test_network_namespace.sh .venv/bin/python run_isolated_tests.py tests/test_network_isolation.py tests/test_gre_worker_local.py
```

El namespace solo tiene loopback y carece de ruta externa. El mock HTTPS debe arrancar dentro de ese mismo namespace. Un PostgreSQL de prueba también debe arrancar dentro; no autorizar el acceso al clúster del host para salvar un error de conexión. El wrapper falla si no dispone de namespaces de usuario/red. Este aislamiento de SO está preparado, **no probado en este Windows**.
