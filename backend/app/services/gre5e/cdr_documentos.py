"""Protected CDR retrieval through the existing verified GRE context and outbox.

No new route is registered. Publishing the download requires its reviewed route
successor. Synthetic evidence is downloadable only with an explicit nonofficial name.
"""
from dataclasses import dataclass, field
from uuid import UUID
import hashlib

from fastapi import HTTPException
from .contracts import ErrorConector
from .cdr import correlacionar_cdr
from app.services.gre_cdr_offline import ErrorCdr


@dataclass(frozen=True)
class DocumentoCdr:
    nombre: str
    contenido: bytes = field(repr=False)
    ticket: str
    sha256: str
    codigo_observado: str
    simulado: bool
    estado: str = 'CDR_SINTETICA_NO_OFICIAL'
    aceptacion_sunat: bool = False
    confiable_sunat: bool = False


def documento_cdr(identidad, envio, *, ticket_consultado):
    expected=(identidad.tenant_id,identidad.empresa_id,identidad.guia_id,identidad.ruc,identidad.serie,identidad.correlativo)
    observed=tuple(envio.get(k) for k in ('tenant_id','empresa_id','guia_id','ruc','serie','correlativo'))
    if observed!=expected:raise ErrorConector('CDR_FUERA_DE_AMBITO')
    if type(envio.get('simulado')) is not bool:raise ErrorConector('PROCEDENCIA_CDR_DISCORDANTE')
    receipt=envio.get('recibo') or {}
    if not isinstance(receipt,dict):raise ErrorConector('PROCEDENCIA_CDR_DISCORDANTE')
    if envio['simulado'] and (receipt.get('origen')!='SIMULADOR_LOCAL' or receipt.get('aceptacion_sunat') is not False):
        raise ErrorConector('PROCEDENCIA_CDR_DISCORDANTE')
    if not envio['simulado']:
        import re
        if (receipt.get('origen')!='SUNAT_HTTPS' or not re.fullmatch('[a-f0-9]{64}',receipt.get('perfil_sha256',''))
            or not re.fullmatch('[a-f0-9]{64}',receipt.get('firma_sha256','')) or not receipt.get('aprobacion_referencia')):
            raise ErrorConector('PERFIL_CDR_OFICIAL_NO_REGISTRADO')
    try:
        ticket=str(UUID(str(envio['ticket'])))
        if ticket!=str(UUID(str(ticket_consultado))) or ticket!=str(UUID(str(receipt['ticket']))):raise ValueError
    except (ValueError,KeyError,TypeError,AttributeError):raise ErrorConector('TICKET_CDR_DISCORDANTE') from None
    raw=envio.get('cdr')
    if raw is None:raise ErrorConector('CDR_NO_DISPONIBLE')
    data=bytes(raw)
    digest=hashlib.sha256(data).hexdigest()
    if digest!=envio.get('hash_cdr') or digest!=receipt.get('cdr_sha256'):
        raise ErrorConector('INTEGRIDAD_CDR_DISCORDANTE')
    report=correlacionar_cdr(data,identidad)
    if report.codigo_observado!=receipt.get('codigo_cdr_observado'):
        raise ErrorConector('CODIGO_CDR_DISCORDANTE')
    if envio['simulado']:
        return DocumentoCdr('SIMULADO-R-'+identidad.nombre[:-4]+'.zip',data,ticket,digest,report.codigo_observado,True)
    trusted=envio.get('cdr_confiable') is True
    accepted=envio.get('aceptacion_sunat') is True
    if (trusted != (receipt.get('cdr_confiable') is True) or accepted != (receipt.get('aceptacion_sunat') is True)
        or (trusted and (receipt.get('estado_cdr')!=envio['estado'] or envio['estado'] not in ('ACEPTADA','ACEPTADA_CON_OBSERVACIONES','RECHAZADA','EXCEPCION')))
        or accepted != (trusted and envio['estado'] in ('ACEPTADA','ACEPTADA_CON_OBSERVACIONES'))):
        raise ErrorConector('PROCEDENCIA_CDR_DISCORDANTE')
    return DocumentoCdr('R-'+identidad.nombre[:-4]+'.zip',data,ticket,digest,report.codigo_observado,False,
                        envio['estado'] if trusted else 'CDR_NO_VERIFICADA',accepted,trusted)


def cdr_envio(db, usuario_id, guia_id):
    # Reuse exactly the same role/permission/tenant/company/guide binding as XML retrieval.
    from .preparacion import _contexto
    from .outbox_backend import OutboxPreparacion
    _,_,identidad=_contexto(db,usuario_id,guia_id,'gre.ver')
    repo=OutboxPreparacion(db)
    envio=repo.existente(identidad) if identidad else None
    if envio is None or envio.get('cdr') is None:raise HTTPException(404,'La guía aún no tiene CDR.')
    try:
        envio=repo.obtener(identidad,envio['id'])
        repo.eventos(identidad,envio['id'])  # Verify the retained chain before returning document bytes.
        return documento_cdr(identidad,envio,ticket_consultado=envio['ticket'])
    except (ErrorConector,ErrorCdr):
        raise HTTPException(409,'La CDR no supera la verificación de identidad, ticket, integridad o procedencia.') from None
