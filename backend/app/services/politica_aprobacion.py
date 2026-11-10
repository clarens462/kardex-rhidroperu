"""UAT-007: política de aprobación interna de las salidas de almacén, por organización. La decide y la aplica el servidor.

- APROBACION_OBLIGATORIA (predeterminada, también sin fila): quien prepara no aprueba y quien aprueba no ejecuta (UAT-004).
- SIN_APROBACION_ADICIONAL: solo se registra y solo rige en una instancia de ensayo autorizada (recibo firmado del simulador). Quita la
  aprobación interna; no quita permisos, validación documental, stock, FIFO, idempotencia, aislamiento, guardián ni auditoría. Fuera de esa
  instancia se aplica la obligatoria aunque exista la fila (copia restaurada, recibo vencido o inválido).

Reglas ante un cambio (sin cambios retroactivos silenciosos):
1. Cada GRE simulada guarda al emitirse la política efectiva (instantánea inmutable). Las anteriores a UAT-007 no la tienen: obligatoria.
2. Al aprobar y al confirmar la salida rige la más estricta entre la instantánea y la efectiva actual. Un cambio a «sin aprobación» no libera
   operaciones emitidas antes; un cambio a «obligatoria» hace que las pendientes vuelvan a exigir aprobación. Nada se aprueba solo.
3. Una salida ya registrada o en cola conserva la política con la que se evaluó (entrega_operaciones). Las aprobaciones históricas no cambian.
Aplica a la salida con GRE simulada (UAT-004/005). La GRE externa conserva su aprobación propia, ligada a la habilitación tributaria.
No es la aceptación de SUNAT: es un control interno de la organización.
"""
from fastapi import HTTPException
from sqlalchemy import func, select

from app.models.gre_simulada import GreSimulada
from app.models.politica_aprobacion import OBLIGATORIA, POLITICAS, SIN_ADICIONAL, PoliticaAprobacionEntrega
from app.models.usuario import Usuario
from app.services.auditoria import registrar_auditoria
from app.services.gre_simulada_guardia import auditar_rechazo, motivo_rechazo_simulador, simulador_habilitado

TEXTOS = {OBLIGATORIA: 'Aprobación obligatoria', SIN_ADICIONAL: 'Sin aprobación interna adicional (solo ensayo)'}
DESCRIPCIONES = {
    OBLIGATORIA: 'Quien prepara la entrega no la aprueba. Un responsable autorizado aprueba y otra persona confirma la salida.',
    SIN_ADICIONAL: 'Quien tiene el permiso de entregas confirma la salida tras superar la validación documental y de inventario. '
                   'Solo en instalaciones sintéticas autorizadas; no autoriza despachos reales.',
}
SOLO_ENSAYO = 'El modo sin aprobación adicional solo puede ensayarse en una instancia sintética autorizada. No se cambió la política.'


def vigente(db, tenant_id) -> PoliticaAprobacionEntrega | None:
    return db.scalar(select(PoliticaAprobacionEntrega).where(PoliticaAprobacionEntrega.tenant_id == tenant_id)
                     .order_by(PoliticaAprobacionEntrega.version.desc()).limit(1))


def efectiva(db, tenant_id) -> tuple[str, int]:
    """(política, versión) que el servidor aplica hoy. Versión 0 = predeterminada, sin cambios registrados."""
    fila = vigente(db, tenant_id)
    if fila is None:
        return OBLIGATORIA, 0
    if fila.politica == SIN_ADICIONAL and not simulador_habilitado(db):
        return OBLIGATORIA, fila.version
    return fila.politica, fila.version


def requiere_aprobacion(gre, actual: str) -> bool:
    """Regla 2: la más estricta entre la instantánea de la GRE y la política efectiva actual."""
    return (gre.politica_aprobacion or OBLIGATORIA) == OBLIGATORIA or actual == OBLIGATORIA


# ---------------------------------------------------------------- administración
def _rol(db, usuario):
    from app.services.permission import resolver_rol_efectivo
    return resolver_rol_efectivo(db, usuario)


def _puede_editar(db, actor) -> bool:
    # Misma autoridad compuesta que el perfil empresarial: rol ADMIN y tenant.perfil.editar con alcance restringido a la organización.
    from app.api.tenant_profile import _puede_editar as autoridad_organizacion
    return autoridad_organizacion(db, actor)


def _exigir_lectura(db, actor):
    if actor.tenant_id is None or _rol(db, actor) != 'ADMIN':
        raise HTTPException(403, 'La configuración de entregas pertenece a la administración de la organización.')


def _responsables(db, tenant_id) -> list[Usuario]:
    usuarios = db.scalars(select(Usuario).where(Usuario.tenant_id == tenant_id, Usuario.activo.is_(True)).order_by(Usuario.nombre)).all()
    return [u for u in usuarios if _rol(db, u) == 'ADMIN']


def _vista_version(f, nombres) -> dict:
    return dict(version=f.version, politica=f.politica, politica_texto=TEXTOS[f.politica], politica_anterior=f.politica_anterior,
                politica_anterior_texto=TEXTOS[f.politica_anterior], ambito=f.ambito, motivo=f.motivo, vigente_desde=f.vigente_desde.isoformat(),
                establecida_por_id=f.establecida_por_id, establecida_por_nombre=nombres.get(f.establecida_por_id),
                responsable_id=f.responsable_id, responsable_nombre=nombres.get(f.responsable_id))


def consultar(db, actor) -> dict:
    _exigir_lectura(db, actor)
    filas = db.scalars(select(PoliticaAprobacionEntrega).where(PoliticaAprobacionEntrega.tenant_id == actor.tenant_id)
                       .order_by(PoliticaAprobacionEntrega.version.desc())).all()
    ids = {i for f in filas for i in (f.establecida_por_id, f.responsable_id)}
    nombres = dict(db.execute(select(Usuario.id, Usuario.nombre).where(Usuario.id.in_(ids))).all()) if ids else {}
    actual, version = efectiva(db, actor.tenant_id)
    ensayo = simulador_habilitado(db)
    # Operaciones aceptadas que aún esperan aprobación: un cambio de política no las aprueba (regla 2).
    pendientes = db.scalar(select(func.count(GreSimulada.id)).where(GreSimulada.tenant_id == actor.tenant_id, GreSimulada.estado == 'SIMULADA_ACEPTADA',
                                                                   GreSimulada.aprobada_por_id.is_(None), GreSimulada.movimiento_id.is_(None)))
    registrada = filas[0] if filas else None
    return dict(politica=actual, politica_texto=TEXTOS[actual], version=version, predeterminada=registrada is None,
                registrada=_vista_version(registrada, nombres) if registrada else None,
                # La fila dice «sin aprobación», pero esta instancia no está autorizada: el servidor aplica la obligatoria.
                inactiva_fuera_de_ensayo=registrada is not None and registrada.politica != actual,
                ensayo_autorizado=ensayo, puede_editar=_puede_editar(db, actor), pendientes_de_aprobacion=pendientes or 0,
                alcance='Salidas de almacén con GRE simulada (ensayo UAT-004/005). La GRE externa mantiene la aprobación del responsable habilitado.',
                politicas=[dict(codigo=p, texto=TEXTOS[p], descripcion=DESCRIPCIONES[p], solo_ensayo=p == SIN_ADICIONAL, disponible=p == OBLIGATORIA or ensayo)
                           for p in POLITICAS],
                responsables=[dict(id=u.id, nombre=u.nombre) for u in _responsables(db, actor.tenant_id)],
                historial=[_vista_version(f, nombres) for f in filas])


def cambiar(db, actor, datos) -> dict:
    """Agrega una versión. Exige autoridad, confirmación explícita, versión esperada, motivo y un responsable ADMIN de la organización."""
    if actor.tenant_id is None or not _puede_editar(db, actor):
        raise HTTPException(403, 'No tienes permiso para cambiar la política de aprobación de entregas.')
    if datos.confirmo is not True:
        raise HTTPException(422, 'Confirma explícitamente el cambio de política.')
    if datos.politica == SIN_ADICIONAL:
        # Antes de bloquear nada: el rechazo se audita en una transacción propia que inserta con FK a la organización.
        try:
            causa = motivo_rechazo_simulador(db)
        except Exception:
            causa = 'IDENTIDAD_NO_VERIFICABLE'
        if causa is not None:
            auditar_rechazo(db, actor.id, f'politica_aprobacion {SIN_ADICIONAL}; causa={causa}')
            raise HTTPException(409, SOLO_ENSAYO)
    from app.models.authorization import Tenant
    # Serializa los cambios de la organización (el trigger vuelve a comprobar el orden de versiones). FOR NO KEY UPDATE: no bloquea las
    # inserciones que solo referencian a la organización (auditoría y demás FK).
    if db.scalar(select(Tenant.id).where(Tenant.id == actor.tenant_id, Tenant.activo.is_(True)).with_for_update(key_share=True)) is None:
        raise HTTPException(403, 'Tenant no autorizado o inactivo.')
    motivo = datos.motivo.strip()
    previa = db.scalar(select(PoliticaAprobacionEntrega).where(PoliticaAprobacionEntrega.tenant_id == actor.tenant_id,
                                                              PoliticaAprobacionEntrega.clave_idempotencia == datos.clave_idempotencia))
    if previa is not None:
        if (previa.politica, previa.motivo, previa.responsable_id, previa.version - 1) != (datos.politica, motivo, datos.responsable_id, datos.version_esperada):
            raise HTTPException(409, 'Esta solicitud ya se usó con otros datos. No se registró otro cambio.')
        return consultar(db, actor)
    fila = vigente(db, actor.tenant_id)
    version = fila.version if fila else 0
    if datos.version_esperada != version:
        raise HTTPException(409, 'Otra sesión cambió la política. Recarga la configuración antes de guardar.')
    anterior = fila.politica if fila else OBLIGATORIA
    if datos.politica == anterior:
        raise HTTPException(409, f'La política registrada ya es «{TEXTOS[anterior].lower()}». No se registró ningún cambio.')
    responsable = db.scalar(select(Usuario).where(Usuario.id == datos.responsable_id, Usuario.tenant_id == actor.tenant_id, Usuario.activo.is_(True)))
    if responsable is None or _rol(db, responsable) != 'ADMIN':
        raise HTTPException(422, 'El responsable de la configuración debe ser un administrador activo de tu organización.')
    nueva = PoliticaAprobacionEntrega(tenant_id=actor.tenant_id, version=version + 1, politica=datos.politica, politica_anterior=anterior,
                                      ambito='ENSAYO_SINTETICO' if datos.politica == SIN_ADICIONAL else 'GENERAL', motivo=motivo,
                                      establecida_por_id=actor.id, responsable_id=responsable.id, clave_idempotencia=datos.clave_idempotencia)
    db.add(nueva); db.flush()
    registrar_auditoria(db=db, usuario_id=actor.id, accion='CAMBIAR_POLITICA_APROBACION_ENTREGA', entidad='POLITICA_APROBACION_ENTREGA', entidad_id=nueva.id,
                        detalle=f'version={nueva.version}; anterior={anterior}; nueva={nueva.politica}; ambito={nueva.ambito}; responsable={responsable.id}; '
                                f'motivo={motivo}; no modifica aprobaciones históricas ni aprueba operaciones pendientes')
    return consultar(db, actor)
