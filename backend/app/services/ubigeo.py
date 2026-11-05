"""Read-only Peruvian territorial catalogue (INEI 6-digit ubigeo, as used by SUNAT). Versioned data file; no DB table."""
from functools import lru_cache
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data' / 'ubigeo_peru.json'


@lru_cache(maxsize=1)
def catalogo():
    data = json.loads(DATA.read_text(encoding='utf-8'))
    distritos = {codigo: (dep, prov, dist) for codigo, dep, prov, dist in data['distritos']}
    return data, distritos


def existe(codigo):
    return codigo in catalogo()[1]


def describir(codigo):
    """{'ubigeo','departamento','provincia','distrito'} for a known code, else None."""
    item = catalogo()[1].get(codigo) if codigo else None
    if item is None:
        return None
    return dict(ubigeo=codigo, departamento=item[0], provincia=item[1], distrito=item[2])


def arbol():
    """Department -> province -> district tree for linked selectors."""
    data, distritos = catalogo()
    departamentos = {}
    for codigo, (dep, prov, dist) in distritos.items():
        d = departamentos.setdefault(codigo[:2], dict(codigo=codigo[:2], nombre=dep, provincias={}))
        p = d['provincias'].setdefault(codigo[:4], dict(codigo=codigo[:4], nombre=prov, distritos=[]))
        p['distritos'].append(dict(ubigeo=codigo, nombre=dist))
    return dict(version=data['version'], estado=data['estado'], departamentos=[
        dict(d, provincias=sorted(d['provincias'].values(), key=lambda p: p['nombre']))
        for d in sorted(departamentos.values(), key=lambda d: d['nombre'])])
