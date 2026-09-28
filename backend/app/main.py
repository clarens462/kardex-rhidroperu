from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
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

from app.database.connection import engine


app = FastAPI(
    title="Kardex RHIDROPERU",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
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
            "API Kardex RHIDROPERU "
            "funcionando"
        )
    }


@app.get("/api/estado")
def estado():
    try:
        with engine.connect() as connection:
            usuario = connection.execute(
                text(
                    "SELECT current_user"
                )
            ).scalar()

        return {
            "estado": "ok",
            "base_datos": "conectada",
            "usuario_bd": usuario,
        }

    except Exception as error:
        return {
            "estado": "error",
            "detalle": str(error),
        }
