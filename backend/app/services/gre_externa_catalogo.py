"""Catálogo oficial versionado de la GRE externa: catálogo 20 de SUNAT con sus reglas condicionales y pertenencia de ubigeos al directorio INEI.
Se carga del repositorio sin conexión externa; un archivo alterado detiene la carga. Generado por
.kardex-ai/tools/v10_consolidacion/generar_catalogo_gre_externa_v10.py desde las fuentes oficiales (procedencia y SHA-256 en el propio archivo)."""
import hashlib, json
from functools import lru_cache
from pathlib import Path

from app.services.gre5c.catalogues import Catalogos5C

ARCHIVO = Path(__file__).resolve().parents[1] / 'data' / 'gre_externa_catalogo_v1.json'
SHA256 = '442c870fa324f8ece5fb15b3a323c32e9d95b384c39d205ba773b9331deed097'
VERSION = 'GRE_EXT_CATALOGO_V1'


class CatalogoAlterado(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _cargar():
    raw = ARCHIVO.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise CatalogoAlterado('Catálogo de la GRE externa alterado o no revisado')
    datos = json.loads(raw)
    c5 = Catalogos5C()  # verifica su propio manifiesto y el SHA-256 de cada snapshot
    if datos['version'] != VERSION or c5.manifest['files']['ubigeos_inei.json'] != datos['ubigeo']['vigente']['sha256']:
        raise CatalogoAlterado('El directorio INEI fijado no es el contrastado en este catálogo')
    return datos, {m['codigo']: m for m in datos['catalogo_20']['motivos']}, c5.ubigeos, frozenset(c5.sunat_ubigeos)


def motivo(codigo):
    """Regla del motivo, o None si el código no existe en el catálogo 20."""
    return _cargar()[1].get(codigo) if isinstance(codigo, str) else None


def ubigeo(codigo):
    """Distrito del directorio INEI vigente, o None. Pertenencia exacta: ni formato ni inferencia."""
    fila = _cargar()[2].get(codigo) if isinstance(codigo, str) else None
    if fila is None:
        return None
    return dict(ubigeo=codigo, departamento=fila['departamento'], provincia=fila['provincia'], distrito=fila['distrito'],
                observacion=None if codigo in _cargar()[3] else 'Distrito del INEI aún no incluido en el catálogo SFS 2.5 de SUNAT')


def documento_admitido(tipo):
    return tipo in _cargar()[0]['documentos_relacionados']['admitidos']


def publico():
    datos, motivos, _, _ = _cargar(); c = datos['catalogo_20']
    campos = ('codigo', 'descripcion', 'registro', 'salida', 'bloqueo', 'requiere_descripcion', 'destinatario', 'destinatario_ruc', 'proveedor',
              'comprador', 'establecimientos', 'llegada')
    return dict(version=datos['version'], norma=c['norma'], fuente=c['url'], sha256=c['sha256'], consultado=datos['consultado'],
                motivos=[{k: m.get(k) for k in campos} | dict(nota_salida=m.get('nota_salida'), proveedor_tipos=m.get('proveedor_tipos')) for m in motivos.values()],
                documentos_admitidos=datos['documentos_relacionados']['admitidos'], ubigeo_fuente=datos['ubigeo']['vigente']['origen'])
