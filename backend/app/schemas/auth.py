from pydantic import BaseModel, Field

from app.schemas.usuario import UsuarioRespuesta


class LoginCrear(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=50,
    )

    password: str = Field(
        min_length=1,
        max_length=128,
    )


class IdentidadTenant(BaseModel):
    tenant_id: int
    nombre_mostrado: str


class UsuarioSesion(UsuarioRespuesta):
    identidad_tenant: IdentidadTenant | None = None


class TokenRespuesta(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int

    usuario: UsuarioSesion
