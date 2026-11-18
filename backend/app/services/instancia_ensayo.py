"""Toda salida de ensayo, por cualquier vía, solo en una instancia desechable con datos sintéticos, comprobada por el servidor justo antes de operar.

Las variables de entorno no bastan: se exige además un recibo local (KARDEX_ENSAYO_RECIBO) firmado con el secreto de esta instalación, que declare datos
sintéticos y entorno desechable, y que coincida con el clúster, la base y la única organización a las que está conectado el servidor.
Una instalación DEMO con varias organizaciones clientes usa un recibo con 'organizaciones' (todas, firmadas): la llave cubre ese campo
solo cuando existe, así que los recibos de una organización siguen validándose exactamente igual. Una organización no listada lo invalida.
El navegador no interviene. Falla cerrado. Un recibo solo habilita modos rotulados de ensayo: nunca autoriza un despacho real.
Crear un recibo: scripts/recibo_ensayo.py.
"""
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)
CAMPOS_FIRMADOS = ('datos', 'desechable', 'system_identifier', 'database', 'organizacion')


def firmar(recibo: dict, clave: str) -> str:
    campos = CAMPOS_FIRMADOS + (('organizaciones',) if 'organizaciones' in recibo else ())
    contenido = json.dumps({k: recibo.get(k) for k in campos}, sort_keys=True, ensure_ascii=False)
    return hmac.new(clave.encode(), contenido.encode(), hashlib.sha256).hexdigest()


def identidad_conexion(db) -> tuple:
    """Identidad leída de la conexión del servidor, nunca de la solicitud."""
    with db.begin_nested():
        fila = db.execute(text('SELECT (SELECT system_identifier::text FROM pg_control_system()), current_database()')).one()
        organizaciones = db.scalars(text('SELECT codigo FROM tenants')).all()
    return fila[0], fila[1], list(organizaciones)


def motivo_rechazo(db) -> str | None:
    """None solo si la instancia está comprobada como sintética. El motivo va a la auditoría, no a la respuesta."""
    ruta = os.environ.get('KARDEX_ENSAYO_RECIBO', '').strip()
    if not ruta:
        return 'SIN_RECIBO'
    try:
        recibo = json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return 'RECIBO_ILEGIBLE'
    if not isinstance(recibo, dict):
        return 'RECIBO_ILEGIBLE'
    clave = os.environ.get('JWT_SECRET_KEY', '')
    if not clave or not isinstance(recibo.get('firma'), str) or not hmac.compare_digest(firmar(recibo, clave), recibo['firma']):
        return 'RECIBO_SIN_FIRMA_VALIDA'
    if recibo.get('datos') != 'SINTETICOS' or recibo.get('desechable') is not True:
        return 'NO_DECLARA_SINTETICO_DESECHABLE'
    try:
        cluster, base, organizaciones = identidad_conexion(db)
    except Exception:
        return 'IDENTIDAD_NO_VERIFICABLE'
    if cluster != recibo.get('system_identifier'):
        return 'CLUSTER_DISTINTO'
    if base != recibo.get('database'):
        return 'BASE_DISTINTA'
    if 'organizaciones' in recibo:
        lista = recibo['organizaciones']
        if (recibo.get('organizacion') is not None or not isinstance(lista, list) or not lista
                or any(not isinstance(o, str) for o in lista) or sorted(organizaciones) != sorted(lista)):
            return 'ORGANIZACION_DISTINTA'
    elif organizaciones != [recibo.get('organizacion')]:
        return 'ORGANIZACION_DISTINTA'
    return None


def instancia_sintetica(db) -> bool:
    return motivo_rechazo(db) is None


def ensayo_salida_habilitado(db) -> bool:
    """Único punto de habilitación de las salidas de ensayo."""
    return os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') == '1' and instancia_sintetica(db)


def auditar_rechazo(db, usuario_id, operacion: str) -> None:
    """En transacción propia: la de la operación se revierte. Si la auditoría falla, la operación sigue rechazada."""
    try:
        motivo = 'ENTORNO_SIN_ENSAYO' if os.environ.get('KARDEX_GRE_ENSAYO_SALIDA') != '1' else (motivo_rechazo(db) or 'FALTA_HABILITACION')
    except Exception:
        motivo = 'IDENTIDAD_NO_VERIFICABLE'
    logger.warning('Salida de ensayo rechazada: %s; %s; usuario=%s', operacion, motivo, usuario_id)
    try:
        bind = db.get_bind()
        if isinstance(bind, Engine):
            with bind.begin() as c:
                c.execute(text("""INSERT INTO auditoria(tenant_id,usuario_id,accion,entidad,detalle,fecha_hora)
                    SELECT tenant_id,id,'RECHAZAR_SALIDA_ENSAYO','ENTORNO',:d,now() FROM usuarios WHERE id=:u"""), dict(u=usuario_id, d=f'{operacion}; motivo={motivo}'))
    except Exception:
        logger.exception('No se pudo auditar el rechazo de una salida de ensayo')
