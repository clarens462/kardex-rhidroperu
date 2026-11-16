"""Errores de custodia de secretos GRE (H5). Cada causa tiene su código; el mensaje es SOLO el código: nunca rutas, claves ni contenido.

Todos heredan de ErrorConector: quien ya captura ErrorConector sigue fallando en cerrado. CustodioCredenciales los resume hacia fuera
como 'Gestor de secretos no disponible'; el código preciso queda para el operador (secretos_emisor_v2 estado).
"""
from .contracts import ErrorConector


class ErrorSecreto(ErrorConector):
    codigo = 'SECRETO_NO_DISPONIBLE'

    def __init__(self, codigo=None):
        super().__init__(codigo or self.codigo)

    @property
    def codigo_error(self):
        return self.args[0]


class ClaveMaestraAusente(ErrorSecreto): codigo = 'CLAVE_MAESTRA_AUSENTE'
class ClaveMaestraInvalida(ErrorSecreto): codigo = 'CLAVE_MAESTRA_INVALIDA'
class CredencialInexistente(ErrorSecreto): codigo = 'CREDENCIAL_INEXISTENTE'
class CredencialRevocada(ErrorSecreto): codigo = 'CREDENCIAL_REVOCADA'
class CredencialVencida(CredencialRevocada): codigo = 'CREDENCIAL_VENCIDA'
class EntornoIncorrecto(ErrorSecreto): codigo = 'ENTORNO_INCORRECTO'
class IntegridadCriptografica(ErrorSecreto): codigo = 'INTEGRIDAD_CRIPTOGRAFICA'
class RevisionExistente(ErrorSecreto): codigo = 'REVISION_EXISTENTE'
class ConfiguracionInsegura(ErrorSecreto): codigo = 'CONFIGURACION_INSEGURA'
class AlmacenSinClave(ErrorSecreto): codigo = 'ALMACEN_EXISTENTE_SIN_CLAVE_UTILIZABLE'
class FormatoInvalido(ErrorSecreto): codigo = 'FORMATO_DE_SECRETO_INVALIDO'
