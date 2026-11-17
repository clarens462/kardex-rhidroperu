# syntax=docker/dockerfile:1.7
# Kardex V10 — API de la DEMO en la nube. Contexto de build: raíz del repositorio (ver compose.yaml).
FROM python:3.14.7-slim-trixie@sha256:51dafde81dbdb6ebde285137a295cf18a47ca95234fe388a343719cb97305b3d

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 TZ=America/Lima \
    KARDEX_DEMO_BACKEND=/opt/kardex/backend KARDEX_DEMO_DEPLOY=/opt/kardex/deploy

# Usuario sin privilegios fijo (los secretos del host se entregan con este uid); /var/lib/kardex es el único directorio de escritura.
RUN groupadd --system --gid 10001 kardex \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin kardex \
 && mkdir -p /var/lib/kardex && chown 10001:10001 /var/lib/kardex && chmod 0700 /var/lib/kardex

# Solo ruedas binarias (manylinux) con las versiones exactas del entorno certificado: sin compiladores en la imagen.
COPY deploy/cloud-demo/docker/requirements-linux.lock /tmp/requirements-linux.lock
RUN pip install --only-binary=:all: --no-deps -r /tmp/requirements-linux.lock && pip check && rm /tmp/requirements-linux.lock

COPY backend/ /opt/kardex/backend/
COPY deploy/sql/ /opt/kardex/deploy/sql/
COPY deploy/migrations/ /opt/kardex/deploy/migrations/
COPY deploy/cloud-demo/init/ /opt/kardex/cloud-demo/init/
COPY deploy/cloud-demo/config/ /opt/kardex/cloud-demo/config/
COPY --chmod=0755 deploy/cloud-demo/docker/api-entrypoint.sh /usr/local/bin/kardex-entrypoint
# Logos de la organización: ruta fija del código (backend/.private_uploads); allí se monta un volumen propio con este dueño.
RUN python -m compileall -q /opt/kardex/backend/app /opt/kardex/cloud-demo/init \
 && mkdir -p /opt/kardex/backend/.private_uploads/tenant_branding && chown -R 10001:10001 /opt/kardex/backend/.private_uploads

USER 10001:10001
WORKDIR /opt/kardex/backend
EXPOSE 8020
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 CMD ["python", "/opt/kardex/cloud-demo/init/salud.py"]
ENTRYPOINT ["/usr/local/bin/kardex-entrypoint"]
# Un solo proceso: en DEMO el simulador SUNAT y su PKI ficticia viven en el proceso de la API.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8020", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
