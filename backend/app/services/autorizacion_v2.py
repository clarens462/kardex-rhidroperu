"""Effective V2 authorization, first vertical slice (owner decision 2026-10-27, local/isolated only).

Off unless KARDEX_AUTHZ_V2_MEMBERSHIPS lists exact `tenant_id:usuario_id` memberships (separate from the D1a
delegation flag). For an enabled membership a registered capability is decided only by the E2-B PDP: legacy
role grants are not consulted and a V2 DENY never falls back to V1. Every other user and code keeps V1.
"""
import os
from types import MappingProxyType

from app.services import permission as pdp

# Versioned slice registry. cargos.ver has a single route consumer (GET /api/epp/cargos) plus service re-checks.
VERSION = 'V2-SLICE-1'
POLITICAS = MappingProxyType({'cargos.ver': pdp.PoliticaPermisoV2(contextos=frozenset({'tenant'}))})


def membresias():
    enabled = set()
    for item in os.environ.get('KARDEX_AUTHZ_V2_MEMBERSHIPS', '').split(','):
        tenant, _, usuario = item.strip().partition(':')
        tenant, usuario = pdp._id_v2(tenant), pdp._id_v2(usuario)
        if tenant and usuario:
            enabled.add((tenant, usuario))
    return frozenset(enabled)


def decidir(db, usuario, codigo):
    """None: V1 applies unchanged. True/False: exclusive V2 decision for an enabled membership."""
    if codigo not in POLITICAS or (usuario.tenant_id, usuario.id) not in membresias():
        return None
    decision, _ = pdp._detalle_permiso_v2(db, usuario_id=usuario.id, tenant_id=usuario.tenant_id,
        permiso_codigo=codigo, recurso_tipo='tenant', recurso_clave=usuario.tenant_id, politicas=POLITICAS)
    return decision.permitido
