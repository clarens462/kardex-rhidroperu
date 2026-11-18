from datetime import datetime

from pydantic import (
    BaseModel,
    Field,
    field_validator,
    model_validator,
)


ROLES_VALIDOS = {
    "ADMIN",
    "ALMACEN",
    "HSE",
    "CONTABILIDAD",
    "CONSULTA",
    "PROVEEDOR",
}


class UsuarioCrear(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=50,
    )

    nombre: str = Field(
        min_length=2,
        max_length=150,
    )

    email: str | None = Field(
        default=None,
        max_length=150,
    )

    password: str = Field(
        min_length=8,
        max_length=128,
    )

    rol: str = Field(
        default="CONSULTA",
    )

    area_organizacional_id: int = Field(
        ge=1,
    )

    proveedor_id: int | None = Field(
        default=None,
        ge=1,
    )

    # Quien crea la cuenta conoce la contraseña inicial: por defecto se exige cambiarla en el primer ingreso.
    exigir_cambio_clave: bool = True

    @field_validator("username")
    @classmethod
    def normalizar_username(
        cls,
        valor: str,
    ) -> str:
        valor = valor.strip().lower()

        if not valor:
            raise ValueError(
                "El username es obligatorio."
            )

        if " " in valor:
            raise ValueError(
                "El username no puede contener espacios."
            )

        return valor

    @field_validator("nombre")
    @classmethod
    def normalizar_nombre(
        cls,
        valor: str,
    ) -> str:
        valor = valor.strip()

        if not valor:
            raise ValueError(
                "El nombre es obligatorio."
            )

        return valor

    @field_validator("email")
    @classmethod
    def normalizar_email(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None

        valor = valor.strip().lower()

        return valor or None

    @field_validator("rol")
    @classmethod
    def validar_rol(
        cls,
        valor: str,
    ) -> str:
        valor = valor.strip().upper()

        if valor not in ROLES_VALIDOS:
            raise ValueError(
                "Rol invalido. Use ADMIN, ALMACEN, "
                "HSE, CONTABILIDAD, CONSULTA "
                "o PROVEEDOR."
            )

        return valor

    @model_validator(mode="after")
    def validar_proveedor(self):
        if (
            self.rol == "PROVEEDOR"
            and self.proveedor_id is None
        ):
            raise ValueError(
                "Un usuario PROVEEDOR debe tener "
                "proveedor_id."
            )

        if (
            self.rol != "PROVEEDOR"
            and self.proveedor_id is not None
        ):
            raise ValueError(
                "Solo un usuario PROVEEDOR puede "
                "tener proveedor_id."
            )

        return self


class UsuarioRespuesta(BaseModel):
    id: int
    username: str
    nombre: str
    email: str | None

    rol: str
    proveedor_id: int | None

    tenant_id: int | None
    area_organizacional_id: int | None
    rol_id: int | None

    activo: bool
    creado_en: datetime
    debe_cambiar_clave: bool = False

    model_config = {
        "from_attributes": True
    }


class UsuarioEstadoActualizar(BaseModel):
    activo: bool