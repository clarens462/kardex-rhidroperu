# Arquitectura

## Componentes

```
Navegador ──► Web (React 19 + Vite, estáticos)  ──/api──►  API (FastAPI, Python 3.14)  ──►  PostgreSQL 18
             Windows: vite preview :60787                 uvicorn :60788, 1 proceso        servidor propio :60789
             Linux:   Caddy                               contenedor api                   contenedor db (red interna)
```

| Componente | Código | Notas |
| --- | --- | --- |
| Web | `frontend/` | SPA React + TypeScript. `npm run build` genera `frontend/dist`. `VITE_KARDEX_DEMO=1` agrega el rótulo DEMO. La web solo habla con `/api` en el mismo origen (sin CORS). |
| API | `backend/app/` | FastAPI: `api/` (rutas), `services/` (reglas de negocio), `models/` (SQLAlchemy), `schemas/` (Pydantic), `core/` (seguridad, permisos, límites). Autenticación JWT; autorización por rol + permisos con alcance (organización, almacén, obra). |
| Base de datos | `backend/migrations/` + `deploy/migrations/` + `deploy/sql/` | Alembic (94 revisiones + 1 de persistencia GRE oficial ejecutada como superusuario). Ver [BASE_DE_DATOS.md](BASE_DE_DATOS.md). |
| GRE | `backend/app/services/gre5*/` | Preparación, XML, firma, custodia de credenciales, *outbox* y worker. Modo DEMO del servidor con simulador SUNAT local. |
| Instalación Windows | `instalacion/windows/`, `*.cmd` en la raíz | Lanzador sin Docker; reutiliza los instaladores de `deploy/cloud-demo/init` y `backend/scripts`. |
| Instalación Linux | `deploy/` | Docker Compose (Cloud DEMO) o systemd por cliente. |
| Gobierno técnico | `.kardex-ai/`, `AGENTS.md` | Decisiones, contratos sellados por SHA-256, compuertas de autorización y pruebas históricas. |

## Organizaciones y aislamiento

Cada organización cliente es un *tenant*: usuarios, empresas gestionadas, almacenes, obras, productos y movimientos
pertenecen a una organización y la API filtra por ella en cada consulta. Dentro de una organización, los permisos
pueden limitarse por almacén u obra. La instalación crea una organización; un operador de la plataforma (no un usuario
de la aplicación) puede crear otras con `backend/scripts/provisionar_organizacion.py`.

## Procesos en Windows

| Proceso | Lo inicia | Se identifica por | Registro |
| --- | --- | --- | --- |
| PostgreSQL | `pg_ctl -D <BASE>\Datos\pgdata` | su carpeta de datos | `Logs\postgresql.log` |
| API | `backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir <código>\backend --port 60788` | la ruta de su `backend` y su puerto en la línea de comando | `Logs\api.log` |
| Web | `node node_modules/vite/bin/vite.js preview --config <BASE>\Datos\run\vite.kardex.mjs` | la ruta de su configuración | `Logs\web.log` |

Los procesos se lanzan desacoplados de la ventana. `Detener-Kardex.cmd` solo termina procesos que cumplen esas firmas.
La API recibe su entorno al iniciarse (conexión, firma JWT y rutas de datos leídas de `Datos\secrets` e `instancia.json`);
nada de eso se escribe en archivos `.env` ni aparece en la línea de comando.

## Perfiles

| Perfil | Datos | GRE | Rótulo |
| --- | --- | --- | --- |
| `EMPRESA` (por defecto) | Base vacía + organización y administrador escritos al instalar | Preparación, XML y PDF. Envío real desactivado hasta la habilitación revisada (custodia DPAPI de Windows, entorno ENSAYO) | No |
| `DEMO` (explícito) | Organización y datos 100 % ficticios | Simulador SUNAT local con recibo de ensayo firmado; nunca envía a SUNAT | «DEMO · datos ficticios» |

## Carpetas de datos (Windows)

| Carpeta | Contenido | En Git |
| --- | --- | --- |
| `Datos\pgdata` | Clúster PostgreSQL | No |
| `Datos\secrets` | Secretos de la instalación | No |
| `Datos\aplicacion` | Adjuntos (`storage`), clave maestra de la organización, custodia y material GRE, recibo de ensayo (DEMO) | No |
| `Datos\archivos-privados` | Logos de la organización | No |
| `Datos\run` | Archivos temporales de ejecución (configuración de la web, PIDs) | No |
| `Respaldos`, `Logs` | Respaldos y registros | No |
