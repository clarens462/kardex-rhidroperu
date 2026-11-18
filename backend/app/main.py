import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.ajustes import (
    router as ajustes_router,
)
from app.api.anulaciones import (
    router as anulaciones_router,
)
from app.api.auditoria import (
    router as auditoria_router,
)
from app.api.auth import (
    router as auth_router,
)
from app.api.cotizaciones import (
    router as cotizaciones_router,
)
from app.api.compras import (
    router as compras_router,
)
from app.api.control_documentario import (
    router as control_documentario_router,
)
from app.api.documentos_compra import (
    router as documentos_compra_router,
)
from app.api.adjuntos_operativos import router as adjuntos_operativos_router
from app.api.devoluciones import (
    router as devoluciones_router,
)
from app.api.entregas import (
    router as entregas_router,
)
from app.api.integridad import (
    router as integridad_router,
)
from app.api.inventarios_fisicos import (
    router as inventarios_fisicos_router,
)
from app.api.movimientos import (
    router as movimientos_router,
)
from app.api.movimientos_financieros import (
    router as movimientos_financieros_router,
)
from app.api.pagos_orden_compra import (
    router as pagos_orden_compra_router,
)
from app.api.portal_proveedor import (
    router as portal_proveedor_router,
)
from app.api.ordenes_compra import (
    router as ordenes_compra_router,
)
from app.api.requerimientos import (
    router as requerimientos_router,
)
from app.api.reportes import (
    router as reportes_router,
)
from app.api.proyectos import (
    router as proyectos_router,
)
from app.api.stock import (
    router as stock_router,
)
from app.api.usuarios import (
    router as usuarios_router,
)

from app.api.epp import (
    router as epp_router,
)
from app.api.maestros_epp import (
    router as maestros_epp_router,
)
from app.api.personal_matriz_epp import (
    router as personal_matriz_epp_router,
)

from app.api.activos_hse import (
    router as activos_hse_router,
)
from app.api.checklists_hse import (
    router as checklists_hse_router,
)
from app.api.inspecciones_hse import (
    router as inspecciones_hse_router,
)
from app.api.reposiciones_hse import (
    router as reposiciones_hse_router,
)
from app.api.maar import (
    router as maar_router,
)
from app.api.evidencias_maar import (
    router as evidencias_maar_router,
)

from app.api.empresas_gestionadas import router as empresas_gestionadas_router
from app.api.almacenes import router as almacenes_router
from app.api.gre_externa import router as gre_externa_router
from app.api.configuracion_integrada import router as configuracion_integrada_router
from app.database.connection import engine


from app.api.tenant_profile import router as tenant_profile_router

# KARDEX_OCULTAR_DOCS=1 (Cloud DEMO): sin /docs, /redoc ni /openapi.json públicos; app.openapi() sigue disponible en el proceso.
_ocultar_docs = os.environ.get("KARDEX_OCULTAR_DOCS", "").strip() == "1"
app = FastAPI(
    title="Kardex ERP",
    version="0.1.0",
    **(dict(docs_url=None, redoc_url=None, openapi_url=None) if _ocultar_docs else {}),
)

app.include_router(empresas_gestionadas_router)
app.include_router(tenant_profile_router)
app.include_router(almacenes_router)
app.include_router(configuracion_integrada_router)

# Orígenes con CORS: el servidor de desarrollo de Vite por defecto. KARDEX_CORS_ORIGENES (lista separada por comas) lo
# reemplaza; vacía = ninguno (Cloud DEMO: la web y la API comparten origen detrás de Caddy).
_cors_origenes = os.environ.get("KARDEX_CORS_ORIGENES")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ] if _cors_origenes is None else [o.strip() for o in _cors_origenes.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================================================
# ROUTERS GENERALES
# =========================================================

app.include_router(
    stock_router
)
from app.api.onboarding_productos import router as onboarding_productos_router
app.include_router(onboarding_productos_router)
app.include_router(
    movimientos_router
)
app.include_router(
    movimientos_financieros_router
)
app.include_router(
    pagos_orden_compra_router
)
app.include_router(
    reportes_router
)
app.include_router(
    proyectos_router
)
app.include_router(
    integridad_router
)
app.include_router(
    inventarios_fisicos_router
)
app.include_router(
    compras_router
)
app.include_router(
    requerimientos_router
)
app.include_router(
    cotizaciones_router
)
app.include_router(
    portal_proveedor_router
)
app.include_router(
    ordenes_compra_router
)
app.include_router(
    documentos_compra_router
)
app.include_router(adjuntos_operativos_router)
app.include_router(
    control_documentario_router
)
app.include_router(
    entregas_router
)
app.include_router(
    devoluciones_router
)
app.include_router(
    ajustes_router
)
app.include_router(
    auth_router
)
app.include_router(
    usuarios_router
)
app.include_router(
    auditoria_router
)

app.include_router(
    anulaciones_router
)


# =========================================================
# EPP
# =========================================================

app.include_router(
    epp_router
)
app.include_router(
    maestros_epp_router
)
app.include_router(
    personal_matriz_epp_router
)


# =========================================================
# HSE
# =========================================================

app.include_router(
    activos_hse_router
)
app.include_router(
    checklists_hse_router
)
app.include_router(
    inspecciones_hse_router
)
app.include_router(
    reposiciones_hse_router
)
app.include_router(
    maar_router
)
app.include_router(
    evidencias_maar_router
)

# =========================================================
# ESTADO API
# =========================================================


@app.get("/")
def inicio():
    return {
        "mensaje": (
            "API Kardex "
            "funcionando"
        )
    }


@app.get("/api/estado")
def estado():
    # Ruta pública: solo dice si la API y la base responden. Nunca nombres de usuarios de base, servidores ni errores internos.
    try:
        with engine.connect() as connection:
            connection.execute(
                text(
                    "SELECT 1"
                )
            ).scalar()

        return {
            "estado": "ok",
            "base_datos": "conectada",
        }

    except Exception:
        logging.getLogger("kardex.estado").exception("La base de datos no responde")
        return JSONResponse(
            status_code=503,
            content={
                "estado": "error",
                "base_datos": "no disponible",
            },
        )

# E2-C1 definitions: isolated working copy only.
from app.api.roles_definiciones import router as roles_definiciones_router
app.include_router(roles_definiciones_router)

# GRE inside Entregas (phase 4): preparation and transport masters; no SUNAT emission.
from app.api.gre import router as gre_router
app.include_router(gre_router)
from app.api.gre_configuracion import router as gre_configuracion_router  # alta SUNAT GRE por empresa (módulo gre)
app.include_router(gre_configuracion_router)
app.include_router(gre_externa_router)
# UAT-004: GRE simulada de ensayo; cada ruta exige en el servidor una instancia sintética autorizada.
from app.api.gre_simulada import router as gre_simulada_router
app.include_router(gre_simulada_router)
from app.api.maestros_gre import router as maestros_gre_router  # UAT-005: datos GRE en maestros existentes
app.include_router(maestros_gre_router)
# UAT-007: política de aprobación interna de entregas, por organización (Administración → Configuración de entregas).
from app.api.politica_aprobacion import router as politica_aprobacion_router
app.include_router(politica_aprobacion_router)
# UAT-010: Maestros → Áreas de la empresa (maestro areas_organizacionales; areas.ver / areas.gestionar).
from app.api.areas_organizacionales import router as areas_organizacionales_router
app.include_router(areas_organizacionales_router)
