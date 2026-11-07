"""Entidad fiscal emisora y habilitación empresarial de salidas con GRE externa (Gate 2B). Inactiva para operación real.

Una organización opera con UNA entidad emisora identificada por su RUC: si tiene varias empresas activas, solo una habilitación vigente la
determina; sin eso la salida queda bloqueada y el registro de GRE se rechaza por emisor ambiguo. La habilitación la otorga el operador
(scripts/habilitacion_gre_externa.py) con la evidencia del representante legal o delegado facultado y la lista de responsables que pueden
aprobar cada salida. Se firma con el secreto de la instalación y queda ligada al clúster y a la base, como el recibo de ensayo: copiada a
otro entorno o alterada en la tabla deja de valer. Solo se revoca. El modo REAL no se puede otorgar en esta versión (MODO_REAL_HABILITABLE).
"""
import hashlib
import hmac
import json
import os
from datetime import date

from fastapi import HTTPException
from sqlalchemy import select

from app.models.empresa_gestionada import EmpresaGestionada
from app.models.gre_externa import GreExternaHabilitacion
from app.services.instancia_ensayo import identidad_conexion

MODO_REAL_HABILITABLE = False
CAMPOS_FIRMADOS = ('tenant_id', 'empresa_id', 'ruc', 'modo', 'representante_nombre', 'representante_documento', 'representante_cargo',
                   'facultad_sha256', 'responsables', 'vigente_desde', 'vigente_hasta', 'operador', 'identidad_entorno')


def _contenido(datos: dict) -> str:
    valor = lambda v: v.isoformat() if isinstance(v, date) else sorted(v) if isinstance(v, list) else v
    return json.dumps({k: valor(datos.get(k)) for k in CAMPOS_FIRMADOS}, sort_keys=True, ensure_ascii=False)


def firmar(datos: dict, clave: str) -> str:
    return hmac.new(clave.encode(), _contenido(datos).encode(), hashlib.sha256).hexdigest()


def identidad_entorno(db) -> dict:
    cluster, base, organizaciones = identidad_conexion(db)
    return dict(system_identifier=cluster, database=base, organizaciones=organizaciones)


def motivo_invalidez(db, h: GreExternaHabilitacion, hoy: date) -> str | None:
    """None si la habilitación vale hoy en este entorno. El motivo va a auditoría y a la pantalla; nunca concede nada."""
    clave = os.environ.get('JWT_SECRET_KEY', '')
    datos = {k: getattr(h, k) for k in CAMPOS_FIRMADOS}
    if not clave or not hmac.compare_digest(firmar(datos, clave), h.firma or ''):
        return 'FIRMA_INVALIDA'
    if h.revocada_en is not None:
        return 'REVOCADA'
    if not (h.vigente_desde <= hoy <= h.vigente_hasta):
        return 'FUERA_DE_VIGENCIA'
    try:
        actual = identidad_entorno(db)
    except Exception:
        return 'IDENTIDAD_NO_VERIFICABLE'
    if actual != h.identidad_entorno:
        return 'ENTORNO_DISTINTO'
    empresa = db.get(EmpresaGestionada, h.empresa_id)
    if empresa is None or empresa.tenant_id != h.tenant_id or not empresa.activo or empresa.ruc != h.ruc:
        return 'EMPRESA_NO_COINCIDE'
    if h.modo == 'REAL' and not MODO_REAL_HABILITABLE:
        return 'MODO_REAL_NO_HABILITABLE'
    return None


def vigentes(db, tenant_id: int, hoy: date) -> list[GreExternaHabilitacion]:
    filas = db.scalars(select(GreExternaHabilitacion).where(GreExternaHabilitacion.tenant_id == tenant_id).order_by(GreExternaHabilitacion.id)).all()
    return [h for h in filas if motivo_invalidez(db, h, hoy) is None]


def entidad_emisora(db, tenant_id: int, hoy: date) -> tuple[EmpresaGestionada | None, GreExternaHabilitacion | None, str | None]:
    """(empresa, habilitación, motivo). La empresa se determina por la única habilitación vigente o, sin ninguna, por ser la única activa."""
    habilitadas = vigentes(db, tenant_id, hoy)
    if len({h.empresa_id for h in habilitadas}) > 1:
        return None, None, 'VARIAS_EMPRESAS_HABILITADAS'
    if habilitadas:
        h = habilitadas[-1]
        return db.get(EmpresaGestionada, h.empresa_id), h, None
    activas = db.scalars(select(EmpresaGestionada).where(EmpresaGestionada.tenant_id == tenant_id, EmpresaGestionada.activo.is_(True))).all()
    if len(activas) != 1:
        return None, None, 'EMISOR_AMBIGUO' if activas else 'SIN_EMPRESA_ACTIVA'
    return activas[0], None, None


def exigir_emisor(db, tenant_id: int, ruc: str, hoy: date) -> EmpresaGestionada:
    empresa, _, motivo = entidad_emisora(db, tenant_id, hoy)
    if empresa is None:
        raise HTTPException(409, 'No se puede determinar la empresa emisora de esta organización (varias empresas activas sin una habilitación que la designe). No se registró nada.')
    if empresa.ruc != ruc:
        raise HTTPException(422, f'El RUC emisor no es el de la empresa emisora de esta organización ({empresa.ruc}).')
    return empresa


def habilitacion_para_salida(db, tenant_id: int, empresa_id: int, modo: str, hoy: date) -> GreExternaHabilitacion:
    """La habilitación vigente de esa empresa en ese modo, o 409. El modo REAL nunca supera esta comprobación en esta versión."""
    for h in reversed(vigentes(db, tenant_id, hoy)):
        if h.empresa_id == empresa_id and h.modo == modo:
            return h
    raise HTTPException(409, 'Esta empresa no tiene una habilitación vigente para salidas con GRE externa. No salió stock.')


def estado(db, tenant_id: int, hoy: date) -> dict:
    """Vista de solo lectura para la pantalla: nunca expone la firma, la ruta ni el entorno."""
    filas = db.scalars(select(GreExternaHabilitacion).where(GreExternaHabilitacion.tenant_id == tenant_id).order_by(GreExternaHabilitacion.id.desc()).limit(20)).all()
    empresa, h, motivo = entidad_emisora(db, tenant_id, hoy)
    return dict(empresa_emisora=dict(id=empresa.id, ruc=empresa.ruc, razon_social=empresa.razon_social) if empresa else None, motivo_emisor=motivo,
                despacho_real_habilitable=MODO_REAL_HABILITABLE,
                habilitaciones=[dict(id=f.id, ruc=f.ruc, modo=f.modo, representante=f.representante_nombre, cargo=f.representante_cargo,
                                     responsables=f.responsables, vigente_desde=f.vigente_desde.isoformat(), vigente_hasta=f.vigente_hasta.isoformat(),
                                     revocada_en=f.revocada_en.isoformat() if f.revocada_en else None, valida=motivo_invalidez(db, f, hoy) is None,
                                     motivo=motivo_invalidez(db, f, hoy)) for f in filas])
