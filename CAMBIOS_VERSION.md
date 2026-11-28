# Cambios de versión

## Ganvexa Kardex V10 — candidata instalable (`v10.0.0-rc.instalable.1`)

Base: `release/v10-cloud-demo-rc2` (99b35ee), que desciende de `master` (35714ed) con **124 commits** nuevos.
Esta versión convierte esa base en la versión principal instalable. La integración en `master` es un avance rápido:
conserva todo el historial y las etiquetas existentes.

### Novedades de la consolidación (rama `consolidacion/ganvexa-kardex-v10`)

- **Instalación en Windows con doble clic**: `Instalar-Kardex.cmd`, `Abrir-Kardex.cmd`, `Detener-Kardex.cmd` y el acceso
  directo **GANVEXA KARDEX V10** (`instalacion/windows/kardex_windows.py`, solo biblioteca estándar de Python).
- **Instalación limpia por defecto (perfil EMPRESA)**: base vacía con esquema, roles, permisos y catálogos técnicos;
  organización y primer administrador escritos por quien instala, con contraseña elegida por él. Perfil DEMO solo a pedido.
- **Datos separados del código** (`<BASE>\Datos`, `Respaldos`, `Logs`); los logos subidos dejan de vivir en la carpeta
  del código (enlace `backend\.private_uploads` → `Datos\archivos-privados`).
- **Respaldos** con verificación por restauración de prueba y **restauración no destructiva** (en una base nueva).
- **Actualización segura**: solo avance rápido, respaldo previo, se niega ante migraciones y compara conteos.
- **Abrir/Detener seguros**: sin procesos duplicados, sin cerrar programas ajenos, errores en español con su registro.
- `instalacion/windows/prueba_humo.py`: recorrido de solo lectura por módulos e integridad del kardex.
- `backend/.env.example` y `instalacion/windows/instancia.example.json`.
- Documentación: README, instalación Windows y Docker, arquitectura, base de datos, respaldos, actualización y
  estado de seguridad.
- No se modificó código de producto (`backend/app`, `backend/scripts`, `backend/migrations`, `frontend/src`, `deploy`) ni
  ningún archivo sellado por los contratos de `.kardex-ai`.

### Contenido funcional heredado de RC2 (resumen de los 124 commits)

| Tema | Cambios principales |
| --- | --- |
| Integración V10 | Candidata V10 y sus cuatro migraciones; shell HYBRID V2 unificado; pantallas de inventario móviles. |
| Compras | Empresa compradora explícita con datos fiscales inmutables, recepciones físicas parciales por pago, búsqueda paginada de productos, PDF de orden de compra corregido. |
| Entregas | Entregas V2 con GRE externa verificada; aprobación interna configurable por organización; ruta heredada de entregas cerrada. |
| HSE | Devolución de EPP con inspección y reintegro FIFO autorizado. |
| GRE | GRE externa (traslado, cotejo XML/PDF, baja, catálogos oficiales 20 y ubigeo INEI); GRE simulada desde Entregas con autocompletado de maestros y vista previa/PDF; flujo GRE remitente de extremo a extremo con transición controlada a SUNAT; certificados de persona natural; modo DEMO del servidor; alta SUNAT GRE por empresa; custodia de credenciales v2 con DPAPI; equivalencias de unidades SUNAT (BLS→BG, M3→MTQ, M→MTR). |
| Reportes | Módulo de Reportes como tablero ejecutivo y analítica de inventario de solo lectura. |
| Áreas | Áreas de la empresa, alcance de requerimientos por área, «solo usuarios de esta área» y excepciones con motivo. |
| Organizaciones | Organizaciones clientes autónomas; alta, suspensión y restablecimiento de administrador por el operador de plataforma. |
| Seguridad | El proveedor no consulta configuración interna; rutas de ensayo cerradas tras la guardia de instancia sintética; acceso de CONSULTA al stock alineado con su permiso. |
| Administración | Modales de usuarios y lectura de responsabilidades de roles (RC2). |
| Despliegue | Cloud DEMO para VPS Linux con Docker Compose (Contabo), visor documental, verificador de adjuntos tras respaldo. |

Historial completo: `git log 35714ed..99b35ee`.

### Pruebas de esta versión

Resumen en [ESTADO_SEGURIDAD.md](ESTADO_SEGURIDAD.md#pruebas-de-la-consolidación); resultados en `<BASE>\Logs\pruebas`.

### Etiqueta

Mientras sigan abiertos los puntos de [ESTADO_SEGURIDAD.md](ESTADO_SEGURIDAD.md) la etiqueta es de **candidata
instalable** (`v10.0.0-rc.instalable.1`), no de versión de producción.
