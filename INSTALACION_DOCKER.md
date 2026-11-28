# Instalación en Linux con Docker (VPS, p. ej. Contabo)

Hay dos procedimientos Linux en el repositorio. Ambos se conservan sin cambios en esta versión y no dependen de rutas de
Windows ni de carpetas personales.

| Procedimiento | Para qué | Guía detallada | Estado |
| --- | --- | --- | --- |
| **Cloud DEMO con Docker Compose** (`deploy/cloud-demo`) | Demostración en Internet con datos 100 % ficticios y GRE simulada | [deploy/cloud-demo/README.md](deploy/cloud-demo/README.md) · [RELEASE_RC.md](deploy/cloud-demo/RELEASE_RC.md) | Candidata. Ensayada en Windows sin Docker (`ensayo/ensayo_windows.py`); **la prueba en un Linux real sigue pendiente** |
| **Instalación por cliente con systemd** (`deploy/scripts/install.sh`) | Una empresa real por servidor, Caddy con HTTPS, respaldos cifrados con GPG | [deploy/README_DEPLOY.md](deploy/README_DEPLOY.md) · [VPS_REHEARSAL.md](deploy/VPS_REHEARSAL.md) | Procedimiento revisado; no ejecutado en un VPS real |

## Cloud DEMO en un VPS (resumen)

Requisitos: Ubuntu 24.04 LTS o Debian 13, 2 vCPU, 4 GB de RAM, 30–60 GB SSD, Docker Engine ≥ 26 con Compose ≥ 2.24, git,
openssl y curl. Firewall: solo SSH entrante; la web se publica por un túnel saliente de Cloudflare cuando el propietario lo apruebe.

```bash
git clone https://github.com/clarens462/kardex-rhidroperu.git /opt/kardex-demo
cd /opt/kardex-demo && git checkout <commit o etiqueta revisada>
# Copiar el paquete XSD público de SUNAT verificado (carpeta con MANIFEST.json), p. ej. a /opt/kardex-bundle
cd deploy/cloud-demo
sudo scripts/instalar.sh --bundle /opt/kardex-bundle
```

`instalar.sh` genera los secretos en `deploy/cloud-demo/secrets` (permisos 0400, fuera de Git, nunca impresos), construye
las imágenes fijadas por versión y digest, crea la base con el mismo instalador de Kardex que usa Windows
(`backend/scripts/instalar_cliente.py`), carga los datos ficticios y prepara la GRE DEMO.

| Tarea | Comando (en `deploy/cloud-demo`) |
| --- | --- |
| Iniciar / detener / estado | `scripts/iniciar.sh` · `scripts/detener.sh` · `scripts/estado.sh` |
| Respaldo | `scripts/respaldar.sh` (pg_dump + datos + conteos + SHA-256) y `scripts/respaldo_externo.sh` (copia cifrada) |
| Restaurar / recuperar en otra máquina | `scripts/restaurar.sh` · `scripts/recuperar_maquina_nueva.sh` |
| Actualizar / revertir | `scripts/actualizar.sh` (se niega si la versión trae migraciones) · `scripts/revertir.sh` |
| Nueva organización cliente | `scripts/alta_organizacion.sh` |

Publicación en Internet: [deploy/cloud-demo/SEGURIDAD_INTERNET.md](deploy/cloud-demo/SEGURIDAD_INTERNET.md). Antes de
abrirla a clientes deben resolverse los puntos de [ESTADO_SEGURIDAD.md](ESTADO_SEGURIDAD.md), en particular el candidato
del simulador GRE DEMO compartido por RUC, que afecta justamente a una DEMO multiorganización.

## Empresa real en Linux

La Cloud DEMO **no** es para datos reales (rótulo DEMO, GRE solo simulada, recibo de ensayo firmado). Para una empresa
real en Linux use `deploy/README_DEPLOY.md` (perfil por cliente con systemd) o adapte `compose.yaml` quitando las
variables de ensayo y GRE DEMO, siguiendo [ESTADO_SEGURIDAD.md](ESTADO_SEGURIDAD.md). La emisión GRE real exige además
`deploy/GRE_OFICIAL_CHECKLIST.md` y `deploy/GRE_OPERACION_REAL.md`, con aprobación explícita del propietario.

## Equivalencias con Windows

| Concepto | Windows (`kardex_windows.py`) | Docker (`deploy/cloud-demo`) |
| --- | --- | --- |
| Secretos | `<BASE>\Datos\secrets` | `deploy/cloud-demo/secrets` → `/run/secrets` |
| Datos de la aplicación | `<BASE>\Datos\aplicacion` | volumen `kardex-data` (`/var/lib/kardex`) |
| Logos | `<BASE>\Datos\archivos-privados` (enlace desde `backend\.private_uploads`) | volumen `kardex-branding` |
| PostgreSQL | servidor propio en `Datos\pgdata`, puerto 60789 | contenedor `db` en la red interna |
| Instalador de base | `init_demo.py` + `instalar_cliente.py` | los mismos scripts en el job `init` |
| Respaldo | `kardex_windows.py respaldar` | `scripts/respaldar.sh` (mismo contenido: dump, globales, conteos, datos, SHA-256) |

Un respaldo de una plataforma se puede restaurar en la otra con `pg_restore`, pero la custodia de credenciales GRE no
viaja: en Windows (perfil EMPRESA) la protege DPAPI de la cuenta de Windows; en Docker DEMO, el secreto `gre_envoltura`.
Tras migrar, las credenciales SUNAT de cada empresa deben volver a registrarse.
