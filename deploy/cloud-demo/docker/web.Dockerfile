# syntax=docker/dockerfile:1.7
# Kardex V10 — web de la DEMO: compila el frontend (rótulo DEMO activado) y lo sirve con Caddy junto al proxy /api.
FROM node:24.20.0-trixie-slim@sha256:50c3b2f6988dfc307b86e5301d69611af31f4789bdf232863b07d3b02fe55ae0 AS build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV VITE_KARDEX_DEMO=1
RUN npm run build

FROM caddy:2.11.8-alpine@sha256:f6228111e5fafa1a5238258d0858e103f10599b8d1659a146e7726681a002bb9
COPY deploy/cloud-demo/docker/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/frontend/dist /srv/kardex
USER 10002:10002
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/login"]
