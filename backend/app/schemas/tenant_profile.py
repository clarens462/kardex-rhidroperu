"""Tenant contact metadata; never a managed company's legal identity."""
from functools import lru_cache
from importlib import resources
import re
from zoneinfo import available_timezones

from email_validator import validate_email
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

PROFILE_FIELDS = ('correo_corporativo', 'telefono', 'sitio_web', 'pais', 'idioma', 'zona_horaria')
SUPPORTED_LANGUAGES = {'es': 'Español'}

@lru_cache(maxsize=1)
def profile_options() -> dict:
    # tzdata is already pinned in requirements. This is IANA's ISO 3166-1 list,
    # not a hand-maintained subset or a country inferred from the session.
    raw = resources.files('tzdata.zoneinfo').joinpath('iso3166.tab').read_text(encoding='utf-8')
    countries = [dict(zip(('codigo', 'nombre'), line.split('\t', 1))) for line in raw.splitlines() if line and not line.startswith('#')]
    zones = sorted(available_timezones() - {'localtime', 'posixrules', 'Factory'})
    return {'paises': countries, 'idiomas': [{'codigo': k, 'nombre': v} for k, v in SUPPORTED_LANGUAGES.items()], 'zonas_horarias': zones}

class EditarPerfil(BaseModel):
    model_config = ConfigDict(extra='forbid')
    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    correo_corporativo: str | None = Field(default=None, max_length=254)
    telefono: str | None = Field(default=None, max_length=50)
    sitio_web: str | None = Field(default=None, max_length=2048)
    pais: str | None = Field(default=None, max_length=2)
    idioma: str | None = Field(default=None, max_length=16)
    zona_horaria: str | None = Field(default=None, max_length=64)

    @field_validator(*PROFILE_FIELDS, mode='before')
    @classmethod
    def empty_to_null(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @field_validator('nombre')
    @classmethod
    def normalize_name(cls, value):
        if value is None:
            raise ValueError('El nombre no puede quedar vacío.')
        value = ' '.join(value.split())
        if len(value) < 2:
            raise ValueError('El nombre debe tener al menos dos caracteres.')
        return value

    @field_validator('correo_corporativo')
    @classmethod
    def email(cls, value):
        if value is None:
            return None
        # Syntax/normalization only: never perform DNS/SMTP or send contact data.
        return validate_email(value, check_deliverability=False, allow_smtputf8=False).normalized

    @field_validator('telefono')
    @classmethod
    def phone(cls, value):
        if value is None:
            return None
        value = ' '.join(value.split())
        if not re.fullmatch(r'\+?[0-9 ()\-.]+(?:\s*(?:ext\.?|x|#)\s*[0-9]{1,10})?', value, re.IGNORECASE) or sum(c.isdigit() for c in value) < 3:
            raise ValueError('Usa un teléfono con prefijo internacional opcional, dígitos, espacios, paréntesis o guiones.')
        return value

    @field_validator('sitio_web')
    @classmethod
    def website(cls, value):
        if value is None:
            return None
        if any(ord(c) <= 32 or ord(c) == 127 for c in value):
            raise ValueError('El sitio web no debe contener espacios o caracteres de control.')
        url = HttpUrl(value)
        if url.scheme != 'https' or url.username is not None or url.password is not None:
            raise ValueError('Usa una URL HTTPS sin credenciales.')
        normalized = str(url)
        if len(normalized) > 2048:
            raise ValueError('El sitio web supera la longitud permitida.')
        return normalized

    @field_validator('pais')
    @classmethod
    def country(cls, value):
        if value is None:
            return None
        value = value.upper()
        if value not in {p['codigo'] for p in profile_options()['paises']}:
            raise ValueError('Selecciona un código de país ISO 3166-1 válido.')
        return value

    @field_validator('idioma')
    @classmethod
    def language(cls, value):
        if value is None:
            return None
        value = value.lower()
        if value not in SUPPORTED_LANGUAGES:
            raise ValueError('La aplicación admite actualmente español (es).')
        return value

    @field_validator('zona_horaria')
    @classmethod
    def timezone(cls, value):
        if value is not None and value not in profile_options()['zonas_horarias']:
            raise ValueError('Selecciona una zona horaria IANA válida.')
        return value

    @model_validator(mode='after')
    def not_empty(self):
        if not self.model_fields_set:
            raise ValueError('Indica al menos un campo para actualizar.')
        return self
