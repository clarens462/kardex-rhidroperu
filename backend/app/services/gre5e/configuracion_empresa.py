"""Alta SUNAT GRE por empresa desde Kardex: datos fiscales, credenciales, certificado, series, verificación y estado.

Reutiliza la custodia KXBK2 v2 (ProveedorArchivoCifradoV2): una revisión nueva e inactiva por cada carga, activación explícita
(rotación y reversión), revocación definitiva, ámbito (tenant, empresa, RUC) tomado SIEMPRE de la sesión y de la base, nunca del
cliente. Ninguna respuesta, auditoría, error o log contiene un secreto. Clave maestra: cualquier ClaveMaestra con `entorno` (hoy
DPAPI de la cuenta de servicio de la instalación); el entorno ENSAYO se usa en DEMO y en instancias de ensayo, PRODUCCION nunca.

Roles (servidor): ADMIN de la organización configura; quien tiene gre.ver o gre.preparar solo consulta el estado; un proveedor
no entra (gre.autorizar lo rechaza). El soporte de la plataforma usa scripts/estado_gre_empresas.py (solo metadatos).
"""
from datetime import datetime, timedelta, timezone
import os, re, threading
from fastapi import HTTPException
from sqlalchemy import func, select, text
from app.models.gre import GuiaRemision, SerieGre
from app.services import gre
from app.services.auditoria import registrar_auditoria
from app.services.gre_catalogos import ruc_valido
from app.services.gre_cliente_offline import CredencialesMemoria
from . import demo
from .contracts import ErrorConector
from .credenciales import Referencia
from .secretos_errores import CredencialInexistente, CredencialRevocada, ErrorSecreto

ENV_SECRETOS, ENV_CLAVES, ENV_ENTORNO, ENV_IDENTIDAD = 'KARDEX_GRE_SECRETOS_DIR', 'KARDEX_GRE_CLAVES_DIR', 'KARDEX_GRE_ENTORNO', 'KARDEX_GRE_IDENTIDAD_SERVICIO'
ENV_VERIFICACION_REAL = 'KARDEX_GRE_VERIFICACION_REAL'
MAX_P12 = 100_000
ENTIDAD = 'EMPRESA_GESTIONADA'
_lock = threading.Lock(); _proveedores = {}


# ------------------------------------------------------------------ custody
def modo():
    if demo.activo(): return 'DEMO'
    if demo.instancia_de_ensayo(): return 'ENSAYO'
    return 'PRODUCCION'


def proveedor():
    """The installation's KXBK2 v2 store. DEMO and test instances may only use ENSAYO; production never auto-creates its key."""
    from .custodia_clave_dpapi import ClaveMaestraDpapi, exigir_entorno
    from .secretos_proveedor_v2 import SOLAPES_PROHIBIDOS, ProveedorArchivoCifradoV2
    raiz, claves, entorno = (os.environ.get(v, '').strip() for v in (ENV_SECRETOS, ENV_CLAVES, ENV_ENTORNO))
    if not (raiz and claves and entorno):
        raise HTTPException(409, 'La custodia de credenciales GRE no está configurada en esta instalación. Lo resuelve el operador de la plataforma.')
    entorno = exigir_entorno(entorno)
    if modo() != 'PRODUCCION' and entorno != 'ENSAYO':
        raise HTTPException(409, 'Una instalación de demostración o de ensayo solo puede usar la custodia de ENSAYO.')
    identidad = os.environ.get(ENV_IDENTIDAD, '').strip() or None
    if entorno == 'PRODUCCION' and identidad is None:
        raise HTTPException(409, 'La custodia de producción exige una identidad de servicio configurada por el operador.')
    # Linux/containers: DPAPI does not exist; only a DEMO + ENSAYO installation may wrap its key with the operator's DEMO file.
    from .custodia_clave_demo import envoltura_demo
    from .secretos_errores import ConfiguracionInsegura
    try:
        envoltura = envoltura_demo(modo(), entorno)
    except ConfiguracionInsegura:
        raise HTTPException(409, 'La custodia DEMO de esta instalación está mal configurada. Lo resuelve el operador de la plataforma.') from None
    clave_cache = (raiz, claves, entorno)
    with _lock:
        prov = _proveedores.get(clave_cache)
        if prov is None:
            clave = ClaveMaestraDpapi(claves, entorno, dpapi=envoltura, identidad_servicio=identidad)
            prov = ProveedorArchivoCifradoV2(raiz, clave, otros_directorios=[os.environ.get(v) for v in SOLAPES_PROHIBIDOS])
            if not clave.existe():
                if entorno != 'ENSAYO':
                    raise HTTPException(409, 'La clave maestra de producción no está inicializada. Lo resuelve el operador de la plataforma.')
                clave.crear(almacen_con_registros=prov.tiene_registros())
            _proveedores[clave_cache] = prov
        return prov


def _nueva_revision():
    return 'R' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')


# ------------------------------------------------------------------ actor and company (always from the session)
def _actor(db, usuario_id, configurar=False):
    from app.services.permission import resolver_rol_efectivo
    actor = gre.autorizar(db, usuario_id, 'gre.ver', 'gre.preparar')
    if configurar and resolver_rol_efectivo(db, actor) != 'ADMIN':
        raise HTTPException(403, 'Solo el administrador de la organización puede configurar la conexión SUNAT GRE.')
    return actor


def _empresa(db, actor, empresa_id):
    try:
        return gre._empresa(db, actor, int(empresa_id))
    except HTTPException:
        raise HTTPException(404, 'Empresa no encontrada en tu organización.') from None   # same answer for a foreign or missing id


def _ruc(empresa):
    if not empresa.ruc or not re.fullmatch('[0-9]{11}', empresa.ruc) or not ruc_valido(empresa.ruc):
        raise HTTPException(409, 'Registra primero un RUC válido para la empresa (paso 1).')
    return empresa.ruc


def _auditar(db, actor, empresa, accion, detalle):
    registrar_auditoria(db=db, usuario_id=actor.id, accion=accion, entidad=ENTIDAD, entidad_id=empresa.id, detalle=detalle[:500])


def _error_custodia(e):
    codigo = getattr(e, 'codigo', type(e).__name__)
    mensajes = {'CREDENCIAL_INEXISTENTE': 'No hay credenciales guardadas para esta empresa.', 'CREDENCIAL_REVOCADA': 'La revisión está revocada.',
                'CREDENCIAL_VENCIDA': 'La revisión está vencida.', 'FORMATO_DE_SECRETO_INVALIDO': 'Algún dato tiene un formato no admitido.',
                'REVISION_EXISTENTE': 'Esa revisión ya existe.'}
    return HTTPException(409 if codigo != 'FORMATO_DE_SECRETO_INVALIDO' else 422, mensajes.get(codigo, f'La custodia rechazó la operación ({codigo}).'))


# ------------------------------------------------------------------ credentials
_CAMPOS = dict(client_id=r'[A-Za-z0-9_-]{1,100}', client_secret=r'[\x21-\x7e]{1,200}', usuario_sol=r'[A-Za-z0-9]{1,20}', clave_sol=r'[\x21-\x7e]{1,200}')


def _credencial(datos):
    """Validates without ever echoing a value: only field names appear in errors."""
    if not isinstance(datos, dict) or set(datos) - set(_CAMPOS) - {'activar'}:
        raise HTTPException(422, 'Envía solo client_id, client_secret, usuario_sol y clave_sol.')
    malos = [k for k, p in _CAMPOS.items() if not isinstance(datos.get(k), str) or not re.fullmatch(p, datos[k])]
    if malos:
        raise HTTPException(422, dict(mensaje='Revisa estos campos.', campos=malos))
    return CredencialesMemoria(datos['client_id'], datos['client_secret'], datos['usuario_sol'].upper(), datos['clave_sol'])


def _vigente(prov, actor, empresa):
    try:
        return prov.vigente(actor.tenant_id, empresa.id, empresa.ruc).referencia
    except (CredencialInexistente, CredencialRevocada):
        return None


def _certificado_actual(prov, ref):
    if ref is None: return None
    try: return prov.leer_certificado(ref)
    except (ErrorSecreto, OSError, KeyError): return None


def guardar_credenciales(db, usuario_id, empresa_id, datos):
    actor = _actor(db, usuario_id, True); empresa = _empresa(db, actor, empresa_id); ruc = _ruc(empresa)
    credencial = _credencial(datos); prov = proveedor()
    actual = _vigente(prov, actor, empresa)
    ref = Referencia(actor.tenant_id, empresa.id, ruc, _nueva_revision())
    try:
        prov.guardar_revision(ref, credencial, certificado=_certificado_actual(prov, actual))   # rotation keeps the current certificate
        prov.activar(ref)
    except ErrorSecreto as e:
        raise _error_custodia(e) from None
    _auditar(db, actor, empresa, 'GRE_CREDENCIALES_GUARDADAS', f'ruc={ruc}; revision={ref.revision}; anterior={actual.revision if actual else "-"}; custodia={prov.entorno}')
    return estado(db, usuario_id, empresa_id)


def cambiar_revision(db, usuario_id, empresa_id, revision, accion):
    actor = _actor(db, usuario_id, True); empresa = _empresa(db, actor, empresa_id); ruc = _ruc(empresa); prov = proveedor()
    if not isinstance(revision, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', revision):
        raise HTTPException(422, 'Revisión no válida.')
    ref = Referencia(actor.tenant_id, empresa.id, ruc, revision)   # the scope comes from the session: another company's revision is unreachable
    try:
        (prov.activar if accion == 'activar' else prov.revocar)(ref)
    except ErrorSecreto as e:
        raise _error_custodia(e) from None
    _auditar(db, actor, empresa, 'GRE_CREDENCIALES_' + accion.upper(), f'ruc={ruc}; revision={revision}')
    return estado(db, usuario_id, empresa_id)


# ------------------------------------------------------------------ certificate
def _resumen(cert):
    from cryptography.x509.oid import NameOID
    sn = cert.subject.get_attributes_for_oid(NameOID.SERIAL_NUMBER); ahora = datetime.now(timezone.utc)
    return dict(titular=cert.subject.rfc4514_string(), emisor=cert.issuer.rfc4514_string(), identificador=sn[0].value if sn else None,
                vigente_desde=cert.not_valid_before_utc.isoformat(), vigente_hasta=cert.not_valid_after_utc.isoformat(), serie=format(cert.serial_number, 'x'),
                vencido=cert.not_valid_after_utc < ahora, dias_restantes=(cert.not_valid_after_utc - ahora).days,
                autofirmado=cert.subject == cert.issuer)


def validar_certificado_empresa(p12, clave, ruc, entorno_modo, ahora=None):
    """Production: CA-issued, no test marks, bound to the RUC (RUC, or DNI of a natural person's RUC), in force, RSA>=2048,
    digitalSignature. DEMO/ENSAYO: only a self-signed SINTETICO/DEMO certificate, still bound to the RUC and in force."""
    from cryptography.hazmat.primitives.serialization import pkcs12
    from app.services.gre_firma import ErrorFirma, validar_certificado
    from .firma_real import MARCAS_PRUEBA
    ahora = ahora or datetime.now(timezone.utc)
    if not isinstance(p12, (bytes, bytearray)) or not 0 < len(p12) <= MAX_P12 or not isinstance(clave, (bytes, bytearray)) or not 0 < len(clave) <= 200:
        raise HTTPException(422, 'Adjunta el archivo .p12 o .pfx (máximo 100 KB) y su contraseña.')
    try:
        key, cert, _ = pkcs12.load_key_and_certificates(bytes(p12), bytes(clave))
    except Exception:
        raise HTTPException(422, 'No se pudo abrir el certificado: revisa el archivo y su contraseña.') from None
    if cert is None or key is None:
        raise HTTPException(422, 'El archivo no contiene un certificado con su clave privada.')
    nombres = ' '.join(str(a.value).upper() for a in list(cert.subject) + list(cert.issuer))
    sintetico = cert.subject == cert.issuer or any(m in nombres for m in MARCAS_PRUEBA)
    if entorno_modo == 'PRODUCCION' and sintetico:
        raise HTTPException(422, 'En producción solo se admite un certificado emitido por una entidad acreditada (no autofirmado ni de prueba).')
    if entorno_modo != 'PRODUCCION' and not (cert.subject == cert.issuer and any(m in nombres for m in ('SINTETICO', 'DEMO'))):
        raise HTTPException(422, 'En DEMO solo se admiten certificados sintéticos de ensayo (CN con SINTETICO o DEMO).')
    try:
        validar_certificado(cert, ruc, ahora)
    except ErrorFirma as e:
        raise HTTPException(422, f'El certificado no es válido para el RUC {ruc}: {e}.') from None
    return _resumen(cert)


def guardar_certificado(db, usuario_id, empresa_id, p12, clave):
    from .secretos_proveedor import CertificadoMemoria
    actor = _actor(db, usuario_id, True); empresa = _empresa(db, actor, empresa_id); ruc = _ruc(empresa); prov = proveedor()
    resumen = validar_certificado_empresa(p12, clave, ruc, modo())
    actual = _vigente(prov, actor, empresa)
    if actual is None:
        raise HTTPException(409, 'Guarda primero las credenciales SUNAT (paso 3); el certificado se asocia a la revisión vigente.')
    try:
        credencial = prov.leer(actual)
        ref = Referencia(actor.tenant_id, empresa.id, ruc, _nueva_revision())
        prov.guardar_revision(ref, credencial, certificado=CertificadoMemoria(bytes(p12), bytes(clave)))
        prov.activar(ref)
    except ErrorSecreto as e:
        raise _error_custodia(e) from None
    finally:
        credencial = None
    _auditar(db, actor, empresa, 'GRE_CERTIFICADO_GUARDADO', f"ruc={ruc}; revision={ref.revision}; serie={resumen['serie']}; vence={resumen['vigente_hasta'][:10]}")
    return estado(db, usuario_id, empresa_id)


# ------------------------------------------------------------------ series (Remitente, tipo 09)
def _series(db, actor, empresa):
    filas = db.execute(select(SerieGre.id, SerieGre.serie, SerieGre.ultimo_correlativo, SerieGre.activo,
                              select(func.count(GuiaRemision.id)).where(GuiaRemision.serie_id == SerieGre.id, GuiaRemision.correlativo.is_not(None)).scalar_subquery(),
                              select(func.max(GuiaRemision.actualizado_en)).where(GuiaRemision.serie_id == SerieGre.id, GuiaRemision.correlativo.is_not(None)).scalar_subquery())
                       .where(SerieGre.tenant_id == actor.tenant_id, SerieGre.empresa_id == empresa.id).order_by(SerieGre.serie)).all()
    return [dict(id=f[0], serie=f[1], tipo='09', tipo_nombre='GRE Remitente', ultimo_correlativo=f[2], siguiente=f[2] + 1, activo=f[3],
                 numeros_usados=f[4], ultimo_uso=f[5].isoformat() if f[5] else None) for f in filas]


def crear_serie(db, usuario_id, empresa_id, serie):
    actor = _actor(db, usuario_id, True); empresa = _empresa(db, actor, empresa_id)
    if not isinstance(serie, str) or not re.fullmatch('T[A-Z0-9]{3}', serie.strip().upper()):
        raise HTTPException(422, 'La serie de una GRE Remitente tiene 4 caracteres y empieza con T (por ejemplo T001).')
    serie = serie.strip().upper()
    row = SerieGre(tenant_id=actor.tenant_id, empresa_id=empresa.id, serie=serie); db.add(row)
    gre._flush_unico(db, 'Esa serie ya está registrada para la empresa.')   # UNIQUE(tenant, empresa, serie) in the database
    _auditar(db, actor, empresa, 'GRE_SERIE_CREADA', f'serie={serie}; correlativo_inicial=0 (no consume números)')
    return _series(db, actor, empresa)


def cambiar_serie(db, usuario_id, empresa_id, serie_id, activo):
    actor = _actor(db, usuario_id, True); empresa = _empresa(db, actor, empresa_id)
    if type(activo) is not bool: raise HTTPException(422, 'Indica activo: true o false.')
    row = db.scalar(select(SerieGre).where(SerieGre.id == int(serie_id), SerieGre.tenant_id == actor.tenant_id, SerieGre.empresa_id == empresa.id).with_for_update())
    if row is None: raise HTTPException(404, 'Serie no encontrada en esta empresa.')
    row.activo = activo; db.flush()
    _auditar(db, actor, empresa, 'GRE_SERIE_' + ('ACTIVADA' if activo else 'DESACTIVADA'), f'serie={row.serie}; ultimo_correlativo={row.ultimo_correlativo}')
    return _series(db, actor, empresa)


# ------------------------------------------------------------------ connection check (authentication only)
def verificar_conexion(db, usuario_id, empresa_id, confirmo, escenario=None):
    from .oauth import ErrorOAuth
    actor = _actor(db, usuario_id, True); empresa = _empresa(db, actor, empresa_id); ruc = _ruc(empresa)
    if confirmo is not True:
        raise HTTPException(422, 'Confirma que deseas verificar la conexión (solo autenticación; no se emite nada).')
    prov = proveedor(); ref = _vigente(prov, actor, empresa)
    if ref is None: raise HTTPException(409, 'Guarda primero las credenciales SUNAT (paso 3).')
    m = modo(); credencial = None
    try:
        credencial = prov.leer(ref)
        if m != 'PRODUCCION' or prov.entorno != 'PRODUCCION':
            hechos = _verificar_simulado(ruc, credencial, escenario); simulado = True
        else:
            if os.environ.get(ENV_VERIFICACION_REAL) != '1':
                raise HTTPException(409, 'Esta instalación no tiene habilitada la verificación real con SUNAT. La habilita el operador de la plataforma.')
            hechos = _verificar_real(actor, empresa, ruc, credencial); simulado = False
        resultado = 'AUTENTICACION_CORRECTA'
    except ErrorOAuth as e:
        resultado = {'CREDENCIAL_RECHAZADA': 'CREDENCIALES_RECHAZADAS', 'SIN_AUTORIZACION': 'PERMISOS_INSUFICIENTES'}.get(str(e.fallo), 'ERROR_' + str(e.fallo))
        hechos = dict(http_status=e.status); simulado = m != 'PRODUCCION' or prov.entorno != 'PRODUCCION'
    except ErrorSecreto as e:
        raise _error_custodia(e) from None
    except ErrorConector as e:
        resultado = 'ERROR_' + re.sub('[^A-Z0-9_]', '', str(e).upper())[:60]; hechos = {}; simulado = m != 'PRODUCCION'
    finally:
        credencial = None
    fecha = datetime.now(timezone.utc).isoformat()
    _auditar(db, actor, empresa, 'GRE_VERIFICAR_CONEXION', f"ruc={ruc}; revision={ref.revision}; resultado={resultado}; modo={'SIMULADO' if simulado else 'REAL'}")
    return dict(resultado=resultado, simulado=simulado, fecha=fecha, revision=ref.revision,
                detalle={k: v for k, v in hechos.items() if k in ('perfil', 'token_type', 'expira_en', 'http_status')})   # never the token


def _verificar_simulado(ruc, credencial, escenario):
    """In-process loopback simulator only: it accepts exactly the stored test credentials. Never contacts SUNAT."""
    from .simulador import SimuladorSunat
    with SimuladorSunat(ruc) as sim:
        sim.credenciales = credencial
        sim.token_401 = escenario == 'CREDENCIALES_RECHAZADAS'
        return sim.cliente(credenciales=credencial).prueba_solo_token()


def _verificar_real(actor, empresa, ruc, credencial):
    """Production installations only, enabled by the operator and confirmed by the company ADMIN: one OAuth token, discarded."""
    from .oauth import PerfilToken
    from .sunat_real import ClienteSunatGre, ConfiguracionConexionOficial, Habilitacion, TransporteHttpsSunat
    ahora = datetime.now(timezone.utc)
    hab = Habilitacion(ruc=ruc, modo='SOLO_TOKEN', perfil_token=PerfilToken.STANDARD_FORM, aprobado_por=f'usuario:{actor.id}', aprobado_en=ahora,
                       valido_hasta=ahora + timedelta(minutes=5), referencia=f'VERIFICACION-UI-{empresa.id}-{ahora.strftime("%Y%m%dT%H%M%S")}')
    cfg = ConfiguracionConexionOficial(actor.tenant_id, empresa.id, hab, 'Manual de Servicios GRE 1.2.b; perfil STANDARD_FORM', 'KXBK2 PRODUCCION',
                                       f'RUC {ruc} de la empresa {empresa.id}')
    return ClienteSunatGre(TransporteHttpsSunat(configuracion_oficial=cfg), hab, lambda r: credencial if r == ruc else None).prueba_solo_token()


# ------------------------------------------------------------------ status panel
def _ultima_verificacion(db, actor, empresa):
    fila = db.execute(text('''SELECT detalle, fecha_hora FROM auditoria WHERE tenant_id=:t AND entidad=:e AND entidad_id=:id AND accion='GRE_VERIFICAR_CONEXION'
        ORDER BY id DESC LIMIT 1'''), dict(t=actor.tenant_id, e=ENTIDAD, id=empresa.id)).first()
    if fila is None: return None
    d = dict(p.split('=', 1) for p in fila[0].split('; ') if '=' in p)
    return dict(resultado=d.get('resultado'), modo=d.get('modo'), revision=d.get('revision'), fecha=fila[1].isoformat() if fila[1] else None)


def _oficial(actor, empresa):
    from . import operacion_oficial
    try: cfg = operacion_oficial.cargar()
    except ErrorConector: cfg = None
    if cfg is None or cfg.ambito != (actor.tenant_id, empresa.id, empresa.ruc): return dict(emision_real='DESHABILITADA', confianza_cdr='SIN_ANCLA_OFICIAL')
    return dict(emision_real='AUTORIZADA' if cfg.habilitacion.modo == 'EMISION' else 'SOLO_VERIFICACION', confianza_cdr='ANCLA_OFICIAL_REGISTRADA' if cfg.politica else 'SIN_ANCLA_OFICIAL')


def listar_empresas(db, usuario_id):
    from app.models.empresa_gestionada import EmpresaGestionada
    actor = _actor(db, usuario_id)
    filas = db.scalars(select(EmpresaGestionada).where(EmpresaGestionada.tenant_id == actor.tenant_id, EmpresaGestionada.activo.is_(True)).order_by(EmpresaGestionada.id)).all()
    return [dict(id=e.id, nombre=e.nombre, ruc=e.ruc, razon_social=e.razon_social, tipo=e.tipo) for e in filas]


def estado(db, usuario_id, empresa_id):
    """Everything the panel shows, metadata only. Readable by GRE operators; configuration actions need the ADMIN role."""
    from app.services.permission import resolver_rol_efectivo
    from app.models.authorization import Tenant
    actor = _actor(db, usuario_id); empresa = _empresa(db, actor, empresa_id)
    tenant = db.get(Tenant, actor.tenant_id)
    faltan = [n for n, v in (('RUC', empresa.ruc and ruc_valido(empresa.ruc)), ('razón social legal', (empresa.razon_social or '').strip()),
                             ('domicilio fiscal', (empresa.domicilio_fiscal or '').strip())) if not v]
    from app.models.almacen import Almacen
    almacenes = db.execute(select(Almacen.codigo, Almacen.nombre, Almacen.direccion, Almacen.ubigeo).where(Almacen.tenant_id == actor.tenant_id, Almacen.activo.is_(True))).all()
    credenciales = dict(estado='SIN_CONFIGURAR', revision_vigente=None, revisiones=[], custodia=None)
    certificado = None
    try:
        prov = proveedor(); credenciales['custodia'] = prov.entorno
        if empresa.ruc and ruc_valido(empresa.ruc):
            e = prov.estado(actor.tenant_id, empresa.id, empresa.ruc); ref = _vigente(prov, actor, empresa)
            credenciales.update(estado='ACTIVA' if ref else ('REVOCADA' if e['revisiones'] else 'SIN_CONFIGURAR'), revision_vigente=e['vigente'],
                                revisiones=[dict(revision=k, creada=v.get('creada'),
                                                 estado='VIGENTE' if k == e['vigente'] else ('REVOCADA' if v.get('estado') == 'REVOCADA' else 'DISPONIBLE'),
                                                 certificado=prov._ruta(Referencia(actor.tenant_id, empresa.id, empresa.ruc, k), 'CERTIFICADO').exists())   # presence only, never decrypted here
                                            for k, v in sorted(e['revisiones'].items(), reverse=True)][:20])
            cert = _certificado_actual(prov, ref)
            if cert is not None:
                from cryptography.hazmat.primitives.serialization import pkcs12
                _, c, _ = pkcs12.load_key_and_certificates(cert.pkcs12, cert.clave); certificado = _resumen(c); cert = None
    except HTTPException as x:
        credenciales['custodia_error'] = x.detail
    oficial = _oficial(actor, empresa)
    verificacion = _ultima_verificacion(db, actor, empresa)
    series = _series(db, actor, empresa)
    pasos = dict(datos_fiscales=not faltan, credenciales=credenciales['estado'] == 'ACTIVA', verificacion=bool(verificacion and verificacion['resultado'] == 'AUTENTICACION_CORRECTA'),
                 certificado=bool(certificado and not certificado['vencido']), serie=any(s['activo'] for s in series), confianza_cdr=oficial['confianza_cdr'] == 'ANCLA_OFICIAL_REGISTRADA',
                 emision_real=oficial['emision_real'] == 'AUTORIZADA')
    return dict(modo=modo(), puede_configurar=resolver_rol_efectivo(db, actor) == 'ADMIN',
                empresa=dict(organizacion=tenant.nombre if tenant else None, tenant_id=actor.tenant_id, empresa_id=empresa.id, nombre=empresa.nombre, ruc=empresa.ruc,
                             razon_social=empresa.razon_social, domicilio_fiscal=empresa.domicilio_fiscal, tipo=empresa.tipo, faltantes=faltan,
                             puntos_de_partida=[dict(codigo=a[0], nombre=a[1], direccion=a[2], ubigeo=a[3]) for a in almacenes]),
                credenciales=credenciales, certificado=certificado, series=series, verificacion=verificacion, **oficial, pasos=pasos)
