"""UAT-004: quién puede usar el simulador de GRE. Se evalúa en el servidor, justo antes de cada operación, y falla cerrado.

Reutiliza el recibo firmado de ensayo (instancia_ensayo: datos sintéticos, entorno desechable, mismo clúster, base y única organización)
y además exige que ese mismo recibo declare, con una segunda firma del secreto de la instalación, el alcance GRE_SIMULADA, su vigencia y la
instancia autorizada. Una variable de entorno sola no habilita nada; ocultar botones tampoco. El simulador no se usa si alguien abrió los
controles de despacho real. Crear el alcance: scripts/recibo_simulador_gre.py.
"""
import hashlib
import hmac
import json
import os
from datetime import date
from pathlib import Path

from fastapi import HTTPException

from app.services.instancia_ensayo import CAMPOS_FIRMADOS, auditar_rechazo, motivo_rechazo

ALCANCE = 'GRE_SIMULADA'
CAMPOS_ALCANCE = CAMPOS_FIRMADOS + ('alcance', 'vigente_desde', 'vigente_hasta', 'instancia')
NO_HABILITADO = 'El simulador de GRE solo funciona en una instancia de ensayo autorizada. No se generó nada.'


def firmar_alcance(recibo: dict, clave: str) -> str:
    contenido = json.dumps({k: recibo.get(k) for k in CAMPOS_ALCANCE}, sort_keys=True, ensure_ascii=False)
    return hmac.new(clave.encode(), ('GRE_SIMULADA_V1|' + contenido).encode(), hashlib.sha256).hexdigest()


def _controles_reales_cerrados() -> bool:
    from app.services import gre_externa, gre_externa_habilitacion, salida_entrega
    return (gre_externa.DESPACHO_REAL_AUTORIZADO is False and gre_externa_habilitacion.MODO_REAL_HABILITABLE is False
            and not salida_entrega.EXCEPCIONES_VALIDADAS)


def motivo_rechazo_simulador(db) -> str | None:
    """None solo si esta instancia está autorizada para simular GRE hoy. El motivo va a la auditoría, nunca a la respuesta."""
    if os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') != '1':
        return 'ENTORNO_SIN_ENSAYO'
    if not _controles_reales_cerrados():
        return 'CONTROL_REAL_ABIERTO'
    base = motivo_rechazo(db)
    if base:
        return base
    try:
        recibo = json.loads(Path(os.environ['KARDEX_ENSAYO_RECIBO'].strip()).read_text(encoding='utf-8'))
    except (OSError, ValueError, KeyError):
        return 'RECIBO_ILEGIBLE'
    clave = os.environ.get('JWT_SECRET_KEY', '')
    if not clave or not isinstance(recibo.get('firma_simulador'), str) or not hmac.compare_digest(firmar_alcance(recibo, clave), recibo['firma_simulador']):
        return 'SIMULADOR_SIN_FIRMA_VALIDA'
    if not isinstance(recibo.get('alcance'), list) or ALCANCE not in recibo['alcance']:
        return 'SIMULADOR_FUERA_DE_ALCANCE'
    from app.services.hora_peru import hoy_peru
    try:
        desde, hasta = date.fromisoformat(recibo['vigente_desde']), date.fromisoformat(recibo['vigente_hasta'])
    except (KeyError, TypeError, ValueError):
        return 'SIMULADOR_SIN_VIGENCIA'
    if not desde <= hoy_peru() <= hasta:
        return 'SIMULADOR_FUERA_DE_VIGENCIA'
    instancia = os.environ.get('KARDEX_INSTANCIA', '').strip()
    if not instancia or instancia != recibo.get('instancia'):
        return 'INSTANCIA_DISTINTA'
    return None


def simulador_habilitado(db) -> bool:
    try:
        return motivo_rechazo_simulador(db) is None
    except Exception:
        return False


def exigir_simulador(db, usuario_id, operacion: str) -> None:
    """Antes de cualquier operación del simulador. El rechazo se audita en transacción propia; la respuesta no revela la causa."""
    try:
        motivo = motivo_rechazo_simulador(db)
    except Exception:
        motivo = 'IDENTIDAD_NO_VERIFICABLE'
    if motivo is not None:
        auditar_rechazo(db, usuario_id, f'gre_simulada {operacion}; causa={motivo}')
        raise HTTPException(409, NO_HABILITADO)
