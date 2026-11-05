"""Interpretación única de la respuesta de consultarTicket y su CDR. No persiste ni autoriza por sí sola; reutiliza correlacionar_cdr y verificar_cdr.

Separa dos preguntas: qué dice la respuesta (estado) y de dónde viene (procedencia). Una CDR sintética nunca es oficial,
y una oficial solo cuenta con transporte autenticado y ancla de confianza registrada. Hoy no hay ninguna registrada.
"""
from dataclasses import dataclass, field
from enum import StrEnum
from io import BytesIO
from uuid import UUID
from zipfile import BadZipFile, ZipFile
import base64, hashlib, re
from app.services.gre_cdr_offline import ErrorCdr
from .cdr_confianza import ANCLAS_OFICIALES
from .cdr_real import verificar_cdr
from .contracts import ErrorConector, Identidad

MAX_CDR_ZIP = 5_000_000
MAX_XML = 2_000_000
PELIGROSOS = (b'<!DOCTYPE', b'<!ENTITY', b'<?XML-STYLESHEET', b'SYSTEM "', b"SYSTEM '")


class EstadoCdr(StrEnum):
    ACEPTADA = 'ACEPTADA'
    ACEPTADA_CON_OBSERVACIONES = 'ACEPTADA_CON_OBSERVACIONES'
    RECHAZADA = 'RECHAZADA'
    PENDIENTE = 'PENDIENTE'
    INCIERTA = 'INCIERTA'
    INVALIDA = 'INVALIDA'


class Procedencia(StrEnum):
    SIMULADOR_LOCAL = 'SIMULADOR_LOCAL'
    TRANSPORTE_SUNAT_AUTENTICADO = 'TRANSPORTE_SUNAT_AUTENTICADO'


@dataclass(frozen=True)
class SolicitudEnviada:
    """Lo que Kardex guardó al enviar: la respuesta se compara contra esto, nunca contra lo que ella misma afirma."""
    tenant_id: int
    identidad: Identidad
    ticket: str
    hash_xml: str


@dataclass(frozen=True)
class RespuestaTransporte:
    procedencia: Procedencia
    http_status: int | None
    cuerpo: object


@dataclass(frozen=True)
class InterpretacionCdr:
    estado: EstadoCdr
    motivo: str
    procedencia: Procedencia
    codigo: str | None = None
    observaciones: tuple = ()
    sha256_cdr: str | None = None
    firma_verificada: bool = False
    autentica_oficial: bool = False
    autoriza_salida: bool = field(default=False)

    def __post_init__(self):
        # Única puerta: aceptada, por transporte autenticado y con firma verificada contra ancla registrada.
        permitido = self.estado in (EstadoCdr.ACEPTADA, EstadoCdr.ACEPTADA_CON_OBSERVACIONES) and self.autentica_oficial and self.firma_verificada and self.procedencia is Procedencia.TRANSPORTE_SUNAT_AUTENTICADO
        object.__setattr__(self, 'autoriza_salida', permitido)


def _zip_seguro(datos, identidad):
    """Antes de abrir el XML: un solo archivo, nombre exacto, sin rutas, sin bomba de compresión, sin DTD ni entidades."""
    if len(datos) > MAX_CDR_ZIP:
        raise ErrorCdr('CDR_EXCESIVA')
    try:
        with ZipFile(BytesIO(datos)) as z:
            info = z.infolist()
            if len(info) != 1:
                raise ErrorCdr('CDR_ZIP_NO_CONTIENE_UN_SOLO_ARCHIVO')
            nombre = info[0].filename
            if '/' in nombre or '\\' in nombre or '..' in nombre or info[0].is_dir() or not nombre.lower().endswith('.xml'):
                raise ErrorCdr('CDR_NOMBRE_PELIGROSO')
            if info[0].file_size > MAX_XML or (info[0].compress_size and info[0].file_size / info[0].compress_size > 200):
                raise ErrorCdr('CDR_BOMBA_DE_COMPRESION')
            if info[0].flag_bits & 1:
                raise ErrorCdr('CDR_CIFRADA')
            xml = z.read(info[0])
    except BadZipFile:
        raise ErrorCdr('CDR_ZIP_CORRUPTO') from None
    if any(p in xml.upper() for p in PELIGROSOS):
        raise ErrorCdr('CDR_XML_INSEGURO')
    if identidad.nombre not in nombre:
        raise ErrorCdr('CDR_NOMBRE_NO_CORRESPONDE_A_LA_GRE')


def interpretar(respuesta, solicitud, *, tenant_id, ticket, anclas=ANCLAS_OFICIALES, clasificacion_codigos=None, ahora=None):
    """Nunca lanza por contenido hostil: devuelve INVALIDA o INCIERTA. Sin autenticidad oficial, autoriza_salida es False."""
    if type(respuesta) is not RespuestaTransporte or type(solicitud) is not SolicitudEnviada:
        raise ErrorConector('INTERPRETACION_CDR_MAL_USADA')
    proc = respuesta.procedencia
    def res(estado, motivo, **k):
        return InterpretacionCdr(estado, motivo, proc, **k)
    # Relación con la organización y la solicitud: viene de lo guardado por Kardex, no de la respuesta.
    if tenant_id != solicitud.tenant_id or tenant_id != solicitud.identidad.tenant_id:
        return res(EstadoCdr.INVALIDA, 'ORGANIZACION_NO_CORRESPONDE')
    try:
        if str(UUID(str(ticket))) != str(UUID(str(solicitud.ticket))):
            return res(EstadoCdr.INVALIDA, 'TICKET_NO_CORRESPONDE')
    except ValueError:
        return res(EstadoCdr.INVALIDA, 'TICKET_INVALIDO')
    if respuesta.http_status is None or respuesta.http_status >= 500 or respuesta.http_status == 408:
        return res(EstadoCdr.INCIERTA, 'SIN_RESPUESTA_CONCLUYENTE')
    if respuesta.http_status != 200:
        return res(EstadoCdr.INVALIDA, 'HTTP_NO_ESPERADO')
    cuerpo = respuesta.cuerpo
    if not isinstance(cuerpo, dict):
        return res(EstadoCdr.INCIERTA, 'CUERPO_NO_JSON')
    codigo = cuerpo.get('codRespuesta'); indicador = cuerpo.get('indCdrGenerado'); enc = cuerpo.get('arcCdr')
    if codigo == '98':
        return res(EstadoCdr.PENDIENTE, 'EN_PROCESO', codigo=codigo) if enc is None else res(EstadoCdr.INVALIDA, 'CDR_INESPERADA_EN_PROCESO', codigo=codigo)
    if codigo not in ('0', '99'):
        return res(EstadoCdr.INCIERTA, 'CODIGO_NO_DOCUMENTADO', codigo=str(codigo)[:20])
    if indicador not in ('0', '1') or (indicador == '0') != (enc is None):
        return res(EstadoCdr.INVALIDA, 'INDICADOR_CDR_INCONSISTENTE', codigo=codigo)
    if indicador == '0':
        # 99 sin CDR: SUNAT informa error de envío. 0 sin CDR: el manual no lo describe como aceptación.
        return res(EstadoCdr.RECHAZADA, 'ENVIO_CON_ERROR_SIN_CDR', codigo=codigo) if codigo == '99' else res(EstadoCdr.INCIERTA, 'ENVIO_OK_SIN_CDR', codigo=codigo)
    try:
        datos = base64.b64decode(enc, validate=True)
    except (ValueError, TypeError):
        return res(EstadoCdr.INVALIDA, 'CDR_BASE64_INVALIDA', codigo=codigo)
    sha = hashlib.sha256(datos).hexdigest()
    try:
        _zip_seguro(datos, solicitud.identidad)
        # Las anclas solo cuentan con transporte autenticado: un simulador jamás llega a verificación oficial.
        oficiales = tuple(anclas) if proc is Procedencia.TRANSPORTE_SUNAT_AUTENTICADO else ()
        dictamen = verificar_cdr(datos, solicitud.identidad, anclas_pem=oficiales, ahora=ahora, clasificacion_codigos=clasificacion_codigos)
    except (ErrorCdr, ErrorConector, ValueError) as error:
        return res(EstadoCdr.INVALIDA, re.sub(r'[^A-Z0-9_ ]', '', str(error).upper())[:60] or 'CDR_NO_INTERPRETABLE', codigo=codigo, sha256_cdr=sha)
    except Exception:
        return res(EstadoCdr.INVALIDA, 'CDR_NO_INTERPRETABLE', codigo=codigo, sha256_cdr=sha)
    # El estado sale del contenido y la confianza de la firma: el texto nunca basta.
    leido = dictamen.codigo
    if codigo == '99' and leido == '0':
        return res(EstadoCdr.INVALIDA, 'CODIGO_CDR_CONTRADICE_RESPUESTA', codigo=leido, sha256_cdr=sha)
    if dictamen.confiable:
        estado = {'ACEPTADA': EstadoCdr.ACEPTADA, 'ACEPTADA_CON_OBSERVACIONES': EstadoCdr.ACEPTADA_CON_OBSERVACIONES, 'RECHAZADA': EstadoCdr.RECHAZADA}.get(dictamen.estado, EstadoCdr.INCIERTA)
        return res(estado, dictamen.motivo, codigo=leido, observaciones=dictamen.observaciones, sha256_cdr=sha, firma_verificada=True, autentica_oficial=proc is Procedencia.TRANSPORTE_SUNAT_AUTENTICADO)
    # Bien formada pero sin firma verificada: se informa lo que aparenta, sin efecto alguno.
    if leido == '0':
        aparente = EstadoCdr.ACEPTADA_CON_OBSERVACIONES if dictamen.observaciones else EstadoCdr.ACEPTADA
    else:
        aparente = EstadoCdr.RECHAZADA if codigo == '99' else EstadoCdr.INCIERTA
    return res(aparente, dictamen.motivo, codigo=leido, observaciones=dictamen.observaciones, sha256_cdr=sha)


def interpretar_consulta(respuesta, fila, identidad, *, simulado):
    """Para el flujo del worker: la procedencia la da el transporte que hizo la consulta, no la respuesta."""
    cuerpo = dict(codRespuesta=respuesta.codigo, indCdrGenerado='1' if respuesta.cdr_zip is not None else '0')
    if respuesta.cdr_zip is not None:
        cuerpo['arcCdr'] = base64.b64encode(respuesta.cdr_zip).decode('ascii')
    proc = Procedencia.SIMULADOR_LOCAL if simulado is not False else Procedencia.TRANSPORTE_SUNAT_AUTENTICADO
    return interpretar(RespuestaTransporte(proc, 200, cuerpo), SolicitudEnviada(identidad.tenant_id, identidad, str(fila['ticket']), fila['hash_xml']), tenant_id=identidad.tenant_id, ticket=str(fila['ticket']))


def autoriza_salida_fisica(fila, identidad):
    """Evidencia guardada de una fila de la cola. Sin procedencia oficial verificable, nunca autoriza."""
    if fila is None or fila.get('cdr') is None or fila.get('simulado') is not False or not fila.get('ticket'):
        return False
    consulta = type('C', (), dict(codigo='0', cdr_zip=bytes(fila['cdr'])))
    return interpretar_consulta(consulta, fila, identidad, simulado=False).autoriza_salida
