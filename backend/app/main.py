from fastapi import FastAPI
from sqlalchemy import text

from app.database.connection import engine


app = FastAPI(
    title="Kardex RHIDROPERU API",
    version="0.1.0",
    description="Sistema de gestión de almacén RHIDROPERU",
)


@app.get("/")
def inicio():
    return {
        "sistema": "Kardex RHIDROPERU",
        "version": "0.1.0",
        "estado": "OK",
    }


@app.get("/api/estado")
def estado():
    try:
        with engine.connect() as connection:
            database = connection.execute(
                text("SELECT current_database()")
            ).scalar()

            usuario = connection.execute(
                text("SELECT current_user")
            ).scalar()

        return {
            "sistema": "Kardex RHIDROPERU",
            "backend": "OK",
            "base_de_datos": "conectada",
            "database": database,
            "usuario_bd": usuario,
        }

    except Exception as error:
        return {
            "sistema": "Kardex RHIDROPERU",
            "backend": "OK",
            "base_de_datos": "ERROR",
            "detalle": str(error),
        }