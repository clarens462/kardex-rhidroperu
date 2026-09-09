from fastapi import FastAPI
from sqlalchemy import text

from app.api.ajustes import router as ajustes_router
from app.api.auditoria import router as auditoria_router
from app.api.auth import router as auth_router
from app.api.compras import router as compras_router
from app.api.documentos_compra import (
    router as documentos_compra_router,
)
from app.api.devoluciones import router as devoluciones_router
from app.api.entregas import router as entregas_router
from app.api.integridad import router as integridad_router
from app.api.movimientos import router as movimientos_router
from app.api.stock import router as stock_router
from app.api.usuarios import router as usuarios_router
from app.database.connection import engine
from app.api.control_documentario import (
    router as control_documentario_router,
)
from app.api.epp import router as epp_router
from app.api.maestros_epp import (
    router as maestros_epp_router,
)
from app.api.personal_matriz_epp import (
    router as personal_matriz_epp_router,
)

app = FastAPI(
    title="Kardex RHIDROPERU",
    version="0.1.0",
)


# Routers
app.include_router(stock_router)
app.include_router(movimientos_router)
app.include_router(integridad_router)
app.include_router(compras_router)
app.include_router(documentos_compra_router)
app.include_router(control_documentario_router)
app.include_router(entregas_router)
app.include_router(devoluciones_router)
app.include_router(ajustes_router)
app.include_router(auth_router)
app.include_router(usuarios_router)
app.include_router(auditoria_router)
app.include_router(epp_router)
app.include_router(
    maestros_epp_router
)
app.include_router(
    personal_matriz_epp_router
)

@app.get("/")
def inicio():
    return {
        "mensaje": "API Kardex RHIDROPERU funcionando"
    }


@app.get("/api/estado")
def estado():
    try:
        with engine.connect() as connection:
            usuario = connection.execute(
                text("SELECT current_user")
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