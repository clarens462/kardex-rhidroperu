"""UAT-005: autocompletado de la GRE simulada desde los maestros de Kardex (almacenes, proyectos, empresas, conductores, vehículos,
proveedores de transporte y productos). Propone datos; no autoriza nada ni mueve stock. Corre dentro de sin_red() (lo llama gre_simulada).

Al emitir, el servidor vuelve a leer cada maestro y decide el origen de cada dato: un valor igual al del maestro queda «desde <maestro>» y
uno distinto, «ingresado manualmente» junto con el valor del maestro. El navegador solo indica qué registro eligió; nunca atribuye un dato
a un maestro. La matriz de campos (OBLIGATORIO, OPCIONAL, NO_APLICA) sale del catálogo 20 oficial y de las reglas del XSL de la GRE
remitente (filas citadas en MATRIZ_GENERAL); el formulario muestra exactamente la misma.
"""
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy import select

from app.models.almacen import Almacen
from app.models.empresa_gestionada import EmpresaGestionada
from app.models.gre import Conductor, Vehiculo
from app.models.producto import Producto
from app.models.proveedor import Proveedor, ProveedorCategoriaOferta
from app.models.proyecto import Proyecto

VERSION = 'GRE_SIM_AUTOCOMPLETADO_V1'
# UAT-008: las guías emitidas desde aquí se imprimen con la estructura de la vista previa; las anteriores conservan su PDF byte a byte.
DOCUMENTO = 'GRE_SIM_DOC_V2'
NO_PROPIAS = ('OBRA_CLIENTE', 'PUNTO_OPERATIVO', 'OTRO')
FACTOR_KG = {'KGM': Decimal(1), 'TNE': Decimal(1000)}
MILESIMA = Decimal('0.001')
ACCESO_TRANSPORTE = ('transporte.ver', 'transporte.gestionar', 'gre.preparar')
FUENTES = {'ALMACEN': 'Desde almacén', 'PROYECTO': 'Desde proyecto', 'EMPRESA': 'Desde empresa emisora', 'MAESTRO_TRANSPORTE': 'Desde maestro de transporte',
           'PROVEEDOR': 'Desde proveedores de transporte', 'PRODUCTOS': 'Desde productos', 'ENTREGA': 'Desde la entrega', 'MANUAL': 'Ingresado manualmente'}
ETIQUETAS = {'motivo_descripcion': 'La descripción del motivo', 'comprador': 'El comprador', 'proveedor': 'El proveedor', 'llegada': 'El punto de llegada',
             'partida_establecimiento': 'El código de establecimiento de partida', 'llegada_establecimiento': 'El código de establecimiento de llegada',
             'transportista': 'El transportista', 'vehiculo': 'El vehículo', 'conductor': 'El conductor'}

# Campo GRE | clase | condición y sustento (catálogo 20 GRE_EXT_CATALOGO_V1 y XSL ValidaExprRegGreRemitente-2.0.1, filas indicadas).
MATRIZ_GENERAL = [
    ('motivo', 'OBLIGATORIO', 'Siempre. 08, 09 y 19 fuera de alcance; solo motivos que sustentan una salida.'),
    ('motivo_descripcion', 'CONDICIONAL', 'Obligatoria en 13 (Otros); opcional en los demás.'),
    ('destinatario', 'OBLIGATORIO', 'Siempre. 04 y 18: la propia empresa emisora; 01, 03, 05, 06, 14 y 17: distinto del remitente.'),
    ('comprador', 'CONDICIONAL', 'Obligatorio en 03 (XSL 4378); opcional en 13; no aplica en los demás (XSL 4377).'),
    ('proveedor', 'CONDICIONAL', 'Opcional en 13; no aplica en los motivos de salida (XSL 4054). 02 y 07 no sustentan salida.'),
    ('partida', 'OBLIGATORIO', 'Ubigeo INEI y dirección de partida (XSL 2775/3363).'),
    ('partida_establecimiento', 'CONDICIONAL', 'Obligatorio solo en 04 (XSL 3365, fila 421); opcional en los demás. Nunca 0000 por defecto.'),
    ('llegada', 'CONDICIONAL', 'Obligatoria salvo en 18 (XSL 2775, fila 433).'),
    ('llegada_establecimiento', 'CONDICIONAL', 'Obligatorio solo en 04; opcional en los demás; no aplica sin llegada.'),
    ('peso_bruto', 'OBLIGATORIO', 'Peso bruto total con unidad KGM o TNE (XSL 2880/2523).'),
    ('fecha_traslado', 'OBLIGATORIO', 'Fecha de inicio del traslado; la de la entrega.'),
    ('modalidad', 'OBLIGATORIO', '01 transporte público o 02 transporte privado.'),
    ('indicador_m1_l', 'OPCIONAL', 'Solo si el traslado se hace en vehículo M1 o L. Con él no se consignan vehículo ni conductor (XSL 3453/3455).'),
    ('transportista', 'CONDICIONAL', 'Obligatorio en 01 sin indicador M1/L (XSL 2561); opcional en 01 con M1/L; no aplica en 02.'),
    ('vehiculo', 'CONDICIONAL', 'Obligatorio en 02 sin indicador M1/L (XSL 2566); no aplica en 01 ni con M1/L.'),
    ('conductor', 'CONDICIONAL', 'Obligatorio en 02 sin indicador M1/L (XSL 3357/2572); no aplica en 01 ni con M1/L.'),
    ('documentos_relacionados', 'OPCIONAL', 'Catálogo 61 admitido; los aduaneros acompañan a motivos fuera de alcance.'),
]


def matriz(regla, modalidad, m1l) -> dict:
    """Clase concreta de cada campo para un motivo, una modalidad y el indicador M1/L: OBLIGATORIO, OPCIONAL o NO_APLICA."""
    m1l = bool(m1l)
    partes = {'ESPERADO': 'OBLIGATORIO', 'OPCIONAL': 'OPCIONAL'}
    llegada = 'OBLIGATORIO' if regla['llegada'] else 'NO_APLICA'
    vehiculo = 'OBLIGATORIO' if modalidad == '02' and not m1l else 'NO_APLICA'
    return dict(motivo='OBLIGATORIO', motivo_descripcion='OBLIGATORIO' if regla['requiere_descripcion'] else 'OPCIONAL', destinatario='OBLIGATORIO',
                comprador=partes.get(regla['comprador'], 'NO_APLICA'), proveedor=partes.get(regla['proveedor'], 'NO_APLICA'),
                partida='OBLIGATORIO', partida_establecimiento='OBLIGATORIO' if regla['establecimientos'] else 'OPCIONAL', llegada=llegada,
                llegada_establecimiento='NO_APLICA' if llegada == 'NO_APLICA' else 'OBLIGATORIO' if regla['establecimientos'] else 'OPCIONAL',
                peso_bruto='OBLIGATORIO', fecha_traslado='OBLIGATORIO', modalidad='OBLIGATORIO', indicador_m1_l='OPCIONAL',
                transportista=('OPCIONAL' if m1l else 'OBLIGATORIO') if modalidad == '01' else 'NO_APLICA', vehiculo=vehiculo, conductor=vehiculo,
                documentos_relacionados='OPCIONAL')


def matrices(motivos) -> dict:
    """Todas las combinaciones que el formulario puede mostrar, para que pantalla y servidor apliquen la misma regla."""
    return {f"{m['codigo']}|{mod}|{int(m1l)}": matriz(m, mod, m1l) for m in motivos if m['registro'] and m['salida'] for mod in ('01', '02') for m1l in (False, True)}


def exigir_matriz(t, regla):
    """Rechaza un dato obligatorio ausente o uno que no corresponde. Se suma a la validación oficial de gre_externa._traslado."""
    estados = matriz(regla, t.modalidad, t.vehiculo_m1_l)
    presentes = dict(motivo_descripcion=bool((t.motivo_descripcion or '').strip()), comprador=t.comprador is not None, proveedor=t.proveedor is not None,
                     llegada=t.llegada is not None, partida_establecimiento=bool(t.partida.establecimiento),
                     llegada_establecimiento=bool(t.llegada is not None and t.llegada.establecimiento),
                     transportista=t.transportista is not None, vehiculo=t.vehiculo is not None, conductor=t.conductor is not None)
    modo = f"motivo {t.motivo}, modalidad {t.modalidad}{' con indicador M1/L' if t.vehiculo_m1_l else ''}"
    for campo, presente in presentes.items():
        if estados[campo] == 'OBLIGATORIO' and not presente:
            raise HTTPException(422, f'{ETIQUETAS[campo]} es obligatorio en este traslado ({modo}). No se generó la GRE simulada.')
        if estados[campo] == 'NO_APLICA' and presente:
            raise HTTPException(422, f'{ETIQUETAS[campo]} no corresponde en este traslado ({modo}). No se generó la GRE simulada.')
    return estados


# ---------------------------------------------------------------- lectura de maestros
def _texto(valor):
    return ' '.join((valor or '').split())


def _lugar(codigo):
    from app.services import gre_externa_catalogo
    return gre_externa_catalogo.ubigeo(codigo) if codigo else None


def _empresa_sugerida(db, tenant_id, proyecto, empresas):
    raiz = proyecto
    if proyecto.padre_id:
        raiz = db.scalar(select(Proyecto).where(Proyecto.id == proyecto.padre_id, Proyecto.tenant_id == tenant_id)) or proyecto
    empresa_id = proyecto.empresa_id or raiz.empresa_id
    if empresa_id is not None:
        e = next((x for x in empresas if x.id == empresa_id), None)
        return (e, 'PROYECTO') if e is not None else (None, None)
    return (empresas[0], 'UNICA') if len(empresas) == 1 else (None, None)


def _punto_almacen(a, principal_id):
    faltan = [] if a.ubigeo else ['dirección y ubigeo']
    return dict(almacen_id=a.id, codigo=a.codigo, nombre=a.nombre, principal=a.id == principal_id, direccion=a.direccion, ubigeo=a.ubigeo,
                lugar=_lugar(a.ubigeo), establecimiento=a.codigo_establecimiento_sunat, faltantes=faltan)


def _nodos_recepcion(db, tenant_id, proyecto):
    """El proyecto de la entrega y, si es principal, sus torres, frentes o etapas activas con ubicación propia (varios puntos de recepción)."""
    nodos = [proyecto]
    if proyecto.padre_id is None:
        nodos += db.scalars(select(Proyecto).where(Proyecto.tenant_id == tenant_id, Proyecto.padre_id == proyecto.id, Proyecto.estado == 'ACTIVO',
                                                   Proyecto.ubigeo.is_not(None)).order_by(Proyecto.nombre)).all()
    return nodos


def _punto_proyecto(db, nodo):
    """Ubicación propia o heredada; el código de establecimiento solo viene del nodo dueño de esa ubicación y solo si está registrado."""
    from app.services.proyecto import ubicacion_efectiva
    ef = ubicacion_efectiva(db, nodo)
    if ef is None:
        return dict(proyecto_id=nodo.id, nombre=nodo.nombre, tipo=nodo.tipo, direccion=None, ubigeo=None, lugar=None, heredada_de=None,
                    establecimiento=None, clasificacion=nodo.clasificacion_ubicacion, punto_recepcion=nodo.punto_recepcion, faltantes=['dirección y ubigeo'])
    duenio = nodo if ef['origen_proyecto_id'] == nodo.id else db.get(Proyecto, ef['origen_proyecto_id'])
    # UAT-008: la condición fiscal es la del lugar (el dueño de la ubicación); solo un lugar propio o aún sin clasificar aporta código.
    clase = duenio.clasificacion_ubicacion
    return dict(proyecto_id=nodo.id, nombre=nodo.nombre, tipo=nodo.tipo, direccion=ef['direccion'], ubigeo=ef['ubigeo'], lugar=_lugar(ef['ubigeo']),
                heredada_de=duenio.nombre if ef['heredada'] else None, establecimiento=duenio.codigo_establecimiento_sunat if clase in (None, 'ESTABLECIMIENTO_PROPIO') else None,
                clasificacion=clase, punto_recepcion=nodo.punto_recepcion, faltantes=[])


def _acceso_transporte(db, actor):
    """El maestro de transporte pertenece al módulo GRE oficial. Sin ese módulo, solo dentro de la instancia de ensayo autorizada (cada ruta del
    simulador ya la exige) lo usan ADMIN y ALMACEN: mismas tablas, mismas validaciones; no habilita ninguna ruta de la GRE oficial."""
    from app.services.gre import permitido
    from app.services.permission import resolver_rol_efectivo
    return any(permitido(db, actor, c) for c in ACCESO_TRANSPORTE) or resolver_rol_efectivo(db, actor) in ('ADMIN', 'ALMACEN')


def _licencia_gre(licencia):
    from app.services.gre_externa import LICENCIA
    return bool(LICENCIA.match((licencia or '').upper()))


def _placa_gre(placa):
    from app.services.gre_externa import PLACA
    return bool(PLACA.match((placa or '').upper()))


def _conductor_vista(c):
    faltan = [] if _licencia_gre(c.licencia) else ['licencia con formato GRE (9 a 10 letras y números)']
    return dict(id=c.id, tipo_documento=c.tipo_documento, documento=c.numero_documento, nombre=f'{_texto(c.nombres)} {_texto(c.apellidos)}',
                nombres=_texto(c.nombres), apellidos=_texto(c.apellidos), licencia=c.licencia.upper(), faltantes=faltan)


def _transportistas(db, tenant_id):
    from app.services.gre_catalogos import ruc_valido
    filas = db.scalars(select(Proveedor).join(ProveedorCategoriaOferta, (ProveedorCategoriaOferta.tenant_id == Proveedor.tenant_id)
                                              & (ProveedorCategoriaOferta.proveedor_id == Proveedor.id))
                       .where(Proveedor.tenant_id == tenant_id, ProveedorCategoriaOferta.categoria == 'TRANSPORTE', Proveedor.estado == 'ACTIVO')
                       .order_by(Proveedor.razon_social)).all()
    return [dict(id=p.id, ruc=p.ruc, razon_social=_texto(p.razon_social), faltantes=[] if p.ruc and ruc_valido(p.ruc) else ['RUC válido']) for p in filas]


def peso(db, tenant_id, detalles) -> dict:
    """Peso bruto desde el maestro de productos: suma de cantidad × peso bruto unitario, convertido a kilogramos. Sin peso fiable en una
    línea, no hay cálculo: se pide el peso declarado. Nunca se deduce del nombre ni de la unidad comercial (KG, M3, BLS…)."""
    ids = {int(d['producto_id']) for d in detalles}
    productos = {p.id: p for p in db.scalars(select(Producto).where(Producto.id.in_(ids), Producto.tenant_id == tenant_id)).all()}
    lineas, faltan, total = [], [], Decimal(0)
    for d in detalles:
        p, cantidad = productos.get(int(d['producto_id'])), Decimal(str(d['cantidad']))
        if p is None or p.peso_bruto_unitario is None:
            faltan.append(dict(producto_id=int(d['producto_id']), codigo=getattr(p, 'codigo', None), descripcion=getattr(p, 'descripcion', None),
                               unidad=getattr(p, 'unidad', None)))
            continue
        kg = cantidad * p.peso_bruto_unitario * FACTOR_KG[p.unidad_peso_bruto]
        total += kg
        lineas.append(dict(producto_id=p.id, codigo=p.codigo, unidad=p.unidad, cantidad=format(cantidad, 'f'), peso_unitario=format(p.peso_bruto_unitario.normalize(), 'f'),
                           unidad_peso=p.unidad_peso_bruto, subtotal_kgm=format(kg.quantize(MILESIMA, ROUND_HALF_UP), 'f')))
    totales = {u: (total / f).quantize(MILESIMA, ROUND_HALF_UP) for u, f in FACTOR_KG.items()}
    return dict(calculable=not faltan and totales['KGM'] > 0, totales={u: format(v, 'f') for u, v in totales.items() if v > 0} if not faltan else {},
                lineas=lineas, faltantes=faltan)


def autocompletar(db, actor, proyecto_id, detalles) -> dict:
    """Lo que Kardex ya sabe para esta entrega. La pantalla lo precarga; la emisión lo vuelve a comprobar."""
    from app.services import gre_externa_catalogo
    from app.services.almacen_operativo import almacen_por_rol
    proyecto = db.scalar(select(Proyecto).where(Proyecto.id == proyecto_id, Proyecto.tenant_id == actor.tenant_id))
    if proyecto is None or proyecto.estado != 'ACTIVO':
        raise HTTPException(422, 'Selecciona un proyecto activo de tu empresa.')
    empresas = db.scalars(select(EmpresaGestionada).where(EmpresaGestionada.tenant_id == actor.tenant_id, EmpresaGestionada.activo.is_(True),
                                                          EmpresaGestionada.ruc.is_not(None)).order_by(EmpresaGestionada.nombre)).all()
    empresa, fuente_empresa = _empresa_sugerida(db, actor.tenant_id, proyecto, empresas)
    principal = almacen_por_rol(db, 'PRINCIPAL')
    almacenes = db.scalars(select(Almacen).where(Almacen.tenant_id == actor.tenant_id, Almacen.activo.is_(True)).order_by(Almacen.codigo)).all()
    origenes = sorted((_punto_almacen(a, principal.id if principal else None) for a in almacenes), key=lambda x: not x['principal'])
    acceso = _acceso_transporte(db, actor)
    conductores = db.scalars(select(Conductor).where(Conductor.tenant_id == actor.tenant_id, Conductor.activo.is_(True)).order_by(Conductor.apellidos, Conductor.nombres)).all() if acceso else []
    vehiculos = db.scalars(select(Vehiculo).where(Vehiculo.tenant_id == actor.tenant_id, Vehiculo.activo.is_(True)).order_by(Vehiculo.placa)).all() if acceso else []
    activos = {c.id for c in conductores}
    from app.services.gre_simulada import _puede
    return dict(version=VERSION, fuentes=FUENTES,
                empresa=dict(id=empresa.id, ruc=empresa.ruc, razon_social=empresa.razon_social or empresa.nombre, fuente=fuente_empresa) if empresa else None,
                almacen_stock=dict(codigo=principal.codigo, nombre=principal.nombre) if principal else None, origenes=origenes,
                destinos=[_punto_proyecto(db, n) for n in _nodos_recepcion(db, actor.tenant_id, proyecto)],
                transporte=dict(acceso=acceso, conductores=[_conductor_vista(c) for c in conductores],
                                vehiculos=[dict(id=v.id, placa=v.placa, descripcion=v.descripcion, faltantes=[] if _placa_gre(v.placa) else ['placa de 6 a 8 letras y números'],
                                                conductor_habitual_id=v.conductor_habitual_id if v.conductor_habitual_id in activos else None) for v in vehiculos],
                                transportistas=_transportistas(db, actor.tenant_id) if acceso else []),
                peso=peso(db, actor.tenant_id, detalles),
                configurar=dict(almacenes=_puede(db, actor, 'almacenes.editar'), proyectos=_puede(db, actor, 'proyectos.editar'),
                                productos=_puede(db, actor, 'catalogos.productos.crear'), transporte=acceso and _transporte_gestion(db, actor)),
                matrices=matrices(gre_externa_catalogo.publico()['motivos']), matriz_general=[dict(campo=c, clase=k, condicion=x) for c, k, x in MATRIZ_GENERAL])


def _transporte_gestion(db, actor):
    from app.services.gre import permitido
    return permitido(db, actor, 'transporte.gestionar')


def registrar_conductor(db, actor, datos) -> dict:
    """Alta en el maestro de conductores desde la GRE simulada (mismo esquema ConductorDatos y misma auditoría que Maestros → Transporte)."""
    from app.services.auditoria import registrar_auditoria
    from app.services.gre import _flush_unico
    if not _acceso_transporte(db, actor):
        raise HTTPException(403, 'No tienes acceso al maestro de transporte.')
    fila = Conductor(tenant_id=actor.tenant_id, **datos.model_dump())
    db.add(fila); _flush_unico(db, 'Ya existe un conductor con ese documento: elígelo de la lista.')
    registrar_auditoria(db=db, usuario_id=actor.id, accion='GUARDAR_CONDUCTOR', entidad='CONDUCTOR', entidad_id=fila.id,
                        detalle=f'documento={fila.tipo_documento}-{fila.numero_documento}; activo={fila.activo}; desde GRE simulada (ensayo)')
    return _conductor_vista(fila)


def registrar_vehiculo(db, actor, datos) -> dict:
    from app.services.auditoria import registrar_auditoria
    from app.services.gre import _flush_unico
    if not _acceso_transporte(db, actor):
        raise HTTPException(403, 'No tienes acceso al maestro de transporte.')
    if datos.conductor_habitual_id is not None and db.scalar(select(Conductor.id).where(Conductor.id == datos.conductor_habitual_id, Conductor.tenant_id == actor.tenant_id,
                                                                                        Conductor.activo.is_(True))) is None:
        raise HTTPException(422, 'Selecciona un conductor activo de tu empresa.')
    fila = Vehiculo(tenant_id=actor.tenant_id, **datos.model_dump())
    db.add(fila); _flush_unico(db, 'Ya existe un vehículo con esa placa: elígelo de la lista.')
    registrar_auditoria(db=db, usuario_id=actor.id, accion='GUARDAR_VEHICULO', entidad='VEHICULO', entidad_id=fila.id,
                        detalle=f'placa={fila.placa}; conductor={fila.conductor_habitual_id}; activo={fila.activo}; desde GRE simulada (ensayo)')
    return dict(id=fila.id, placa=fila.placa, descripcion=fila.descripcion, faltantes=[] if _placa_gre(fila.placa) else ['placa de 6 a 8 letras y números'],
                conductor_habitual_id=fila.conductor_habitual_id)


# ---------------------------------------------------------------- verificación al emitir
def _fuente(igual, maestro, ref, valor_maestro):
    d = dict(fuente=maestro if igual else 'MANUAL', ref=ref)
    if not igual:
        d['valor_maestro'] = valor_maestro  # trazabilidad: qué proponía el maestro y que el usuario lo cambió
    return d


def _destino(db, actor, t, m, proyecto):
    """Punto de recepción del proyecto al que va la guía: el elegido del maestro o, si la llegada se escribió, el que tenga esa misma dirección."""
    if t.llegada is None:
        return None
    nodos = _nodos_recepcion(db, actor.tenant_id, proyecto)
    if m is not None and m.llegada_proyecto_id is not None:
        nodo = next((n for n in nodos if n.id == m.llegada_proyecto_id), None)
        return _punto_proyecto(db, nodo) if nodo is not None else None
    puntos = [_punto_proyecto(db, n) for n in nodos]
    return next((p for p in puntos if p['ubigeo'] == t.llegada.ubigeo and _texto(p['direccion']) == _texto(t.llegada.direccion)), None)


def exigir_destino(t, regla, empresa, p):
    """UAT-008: la condición fiscal del lugar de llegada. Se evalúa antes de la matriz para dar el motivo real del rechazo.
    - 04 solo entre establecimientos de la misma empresa: nunca hacia un lugar clasificado como obra de cliente, punto operativo u otro.
    - Hacia un lugar no propio no se consigna código de establecimiento de llegada (no se inventa ni se asume).
    - 13 (Otros) no sustituye a 04 entre establecimientos propios de la misma empresa, y exige un sustento real.
    Sin clasificar (registros anteriores): mismo comportamiento que UAT-005. Conformidad tributaria final: pendiente de especialista."""
    from app.services.maestros_gre import CLASIFICACIONES, PROPIO
    if regla['requiere_descripcion'] and len(_texto(t.motivo_descripcion)) < 10:
        raise HTTPException(422, f'Describe el sustento del motivo {t.motivo} (al menos 10 caracteres). No se generó la GRE simulada.')
    clase = p['clasificacion'] if p else None
    if clase in NO_PROPIAS:
        lugar = f"«{p['nombre']}» está clasificado como {CLASIFICACIONES[clase].lower()}"
        if regla['establecimientos']:
            raise HTTPException(422, f'El motivo {t.motivo} solo corresponde a traslados entre establecimientos de la misma empresa y {lugar}. '
                                     'Usa un motivo compatible con su sustento. No se generó la GRE simulada.')
        if t.llegada.establecimiento:
            raise HTTPException(422, f'{lugar}: no se consigna código de establecimiento de llegada. No se generó la GRE simulada.')
    if clase == PROPIO and t.motivo == '13' and t.destinatario.tipo_documento == '6' and t.destinatario.documento == empresa.ruc:
        raise HTTPException(422, f'«{p["nombre"]}» es un establecimiento propio y el destinatario es la propia empresa: corresponde el motivo 04, '
                                 f'no {t.motivo} (Otros). No se generó la GRE simulada.')
    return clase


def verificar(db, actor, datos, empresa, proyecto, regla) -> dict:
    """Origen de cada dato, leído de nuevo de los maestros. Devuelve la instantánea que se guarda con la GRE simulada."""
    from app.services.almacen_operativo import almacen_por_rol
    t, m = datos.traslado, datos.maestros
    clase = exigir_destino(t, regla, empresa, _destino(db, actor, t, m, proyecto))
    estados = exigir_matriz(t, regla)
    campos = dict(fecha_traslado=dict(fuente='ENTREGA'), materiales=dict(fuente='ENTREGA'))
    principal = almacen_por_rol(db, 'PRINCIPAL')
    if m is None:  # cliente de UAT-004: todo lo escribió el usuario
        return dict(version=VERSION, documento=DOCUMENTO, campos=dict(campos, partida=dict(fuente='MANUAL'), llegada=dict(fuente='MANUAL', clasificacion=clase),
                                                 destinatario=dict(fuente='MANUAL'), transporte=dict(fuente='MANUAL'), peso=dict(fuente='MANUAL')), matriz=estados,
                    almacen_stock=principal.codigo if principal else None)
    # Partida: el almacén elegido (por defecto el principal, del que sale el stock) u otro punto de despacho elegido expresamente.
    if m.partida_almacen_id is not None:
        a = db.scalar(select(Almacen).where(Almacen.id == m.partida_almacen_id, Almacen.tenant_id == actor.tenant_id))
        if a is None or not a.activo:
            raise HTTPException(422, 'Elige un almacén activo de tu organización como punto de partida. No se generó la GRE simulada.')
        if a.ubigeo is None:
            raise HTTPException(422, f'El almacén {a.codigo} no tiene dirección ni ubigeo. Complétalos en Maestros → Almacenes o escribe la partida. No se generó la GRE simulada.')
        ref = dict(almacen_id=a.id, codigo=a.codigo)
        campos['partida'] = _fuente((t.partida.ubigeo, _texto(t.partida.direccion)) == (a.ubigeo, _texto(a.direccion)), 'ALMACEN', ref, dict(ubigeo=a.ubigeo, direccion=a.direccion))
        if t.partida.establecimiento:
            campos['partida_establecimiento'] = _fuente(t.partida.establecimiento == a.codigo_establecimiento_sunat, 'ALMACEN', ref, a.codigo_establecimiento_sunat)
    else:
        campos['partida'] = dict(fuente='MANUAL')
        if t.partida.establecimiento:
            campos['partida_establecimiento'] = dict(fuente='MANUAL')
    # Llegada: el proyecto de la entrega o uno de sus puntos de recepción (torre, frente o etapa con ubicación propia).
    if m.llegada_proyecto_id is not None:
        if t.llegada is None:
            raise HTTPException(422, 'Este motivo no lleva punto de llegada: no elijas un punto de recepción. No se generó la GRE simulada.')
        nodo = next((n for n in _nodos_recepcion(db, actor.tenant_id, proyecto) if n.id == m.llegada_proyecto_id), None)
        if nodo is None:
            raise HTTPException(422, 'El punto de recepción debe ser el proyecto de la entrega o uno de sus puntos activos. No se generó la GRE simulada.')
        p = _punto_proyecto(db, nodo)
        if p['ubigeo'] is None:
            raise HTTPException(422, f'«{nodo.nombre}» no tiene dirección ni ubigeo. Complétalos en Maestros → Proyectos o escribe la llegada. No se generó la GRE simulada.')
        ref = dict(proyecto_id=nodo.id, nombre=nodo.nombre)
        campos['llegada'] = _fuente((t.llegada.ubigeo, _texto(t.llegada.direccion)) == (p['ubigeo'], _texto(p['direccion'])), 'PROYECTO', ref, dict(ubigeo=p['ubigeo'], direccion=p['direccion']))
        campos['llegada'].update(clasificacion=clase, punto_recepcion=p['punto_recepcion'])
        if t.llegada.establecimiento:
            campos['llegada_establecimiento'] = _fuente(t.llegada.establecimiento == p['establecimiento'], 'PROYECTO', ref, p['establecimiento'])
    elif t.llegada is not None:
        campos['llegada'] = dict(fuente='MANUAL', clasificacion=clase)
        if t.llegada.establecimiento:
            campos['llegada_establecimiento'] = dict(fuente='MANUAL')
    d = t.destinatario
    propio = (d.tipo_documento, d.documento, _texto(d.nombre)) == ('6', empresa.ruc, _texto(empresa.razon_social or empresa.nombre))
    campos['destinatario'] = dict(fuente='EMPRESA' if propio else 'MANUAL')
    campos.update(_transporte_verificado(db, actor, t, m, estados))
    campos['peso'] = _peso_verificado(db, actor, datos, m)
    return dict(version=VERSION, documento=DOCUMENTO, campos=campos, matriz=estados, almacen_stock=principal.codigo if principal else None)


def _transporte_verificado(db, actor, t, m, estados):
    from app.services.gre_catalogos import ruc_valido
    refs = dict(vehiculo=m.vehiculo_id, conductor=m.conductor_id, transportista=m.transportista_id)
    for campo, ref in refs.items():
        if ref is not None and estados[campo] == 'NO_APLICA':
            raise HTTPException(422, f'{ETIQUETAS[campo]} no corresponde en esta modalidad. No se generó la GRE simulada.')
    if any(v is not None for v in refs.values()) and not _acceso_transporte(db, actor):
        raise HTTPException(403, 'No tienes acceso al maestro de transporte: escribe los datos del traslado. No se generó la GRE simulada.')
    campos = {}
    if t.vehiculo is not None:
        if m.vehiculo_id is None:
            campos['vehiculo'] = dict(fuente='MANUAL')
        else:
            v = db.scalar(select(Vehiculo).where(Vehiculo.id == m.vehiculo_id, Vehiculo.tenant_id == actor.tenant_id))
            if v is None or not v.activo:
                raise HTTPException(422, 'Elige un vehículo activo del maestro de transporte. No se generó la GRE simulada.')
            campos['vehiculo'] = _fuente(t.vehiculo.placa.upper() == v.placa, 'MAESTRO_TRANSPORTE', dict(vehiculo_id=v.id), v.placa)
    if t.conductor is not None:
        if m.conductor_id is None:
            campos['conductor'] = dict(fuente='MANUAL')
        else:
            c = db.scalar(select(Conductor).where(Conductor.id == m.conductor_id, Conductor.tenant_id == actor.tenant_id))
            if c is None or not c.activo:
                raise HTTPException(422, 'Elige un conductor activo del maestro de transporte. No se generó la GRE simulada.')
            vc = _conductor_vista(c)
            igual = (t.conductor.tipo_documento, t.conductor.documento, _texto(t.conductor.nombre), t.conductor.licencia.upper()) == (vc['tipo_documento'], vc['documento'], vc['nombre'], vc['licencia'])
            campos['conductor'] = _fuente(igual, 'MAESTRO_TRANSPORTE', dict(conductor_id=c.id), {k: vc[k] for k in ('tipo_documento', 'documento', 'nombre', 'licencia')})
    if t.transportista is not None:
        if m.transportista_id is None:
            campos['transportista'] = dict(fuente='MANUAL')
        else:
            p = next((x for x in _transportistas(db, actor.tenant_id) if x['id'] == m.transportista_id), None)
            if p is None or not ruc_valido(p['ruc'] or ''):
                raise HTTPException(422, 'Elige un proveedor de transporte activo con RUC válido. No se generó la GRE simulada.')
            igual = (t.transportista.ruc, _texto(t.transportista.razon_social)) == (p['ruc'], p['razon_social'])
            campos['transportista'] = _fuente(igual, 'PROVEEDOR', dict(proveedor_id=p['id']), dict(ruc=p['ruc'], razon_social=p['razon_social']))
    return campos


def _peso_verificado(db, actor, datos, m):
    t = datos.traslado
    calculo = peso(db, actor.tenant_id, [d.model_dump() for d in datos.detalles])
    if m.peso == 'PRODUCTOS':
        esperado = calculo['totales'].get(t.unidad_peso)
        if not calculo['calculable'] or esperado is None:
            raise HTTPException(422, 'El peso no se puede calcular desde los productos: falta el peso bruto de algún producto. Declara el peso y confírmalo. No se generó la GRE simulada.')
        if Decimal(esperado) != t.peso_bruto:
            raise HTTPException(409, f'El peso calculado desde los productos ahora es {esperado} {t.unidad_peso}. Revisa el resumen. No se generó la GRE simulada.')
        return dict(fuente='PRODUCTOS', lineas=calculo['lineas'])
    if not m.peso_confirmado:
        raise HTTPException(422, 'Confirma el peso bruto declarado: no proviene del maestro de productos. No se generó la GRE simulada.')
    return dict(fuente='MANUAL', confirmado_por_id=actor.id, calculable=calculo['calculable'], sin_peso=[x['codigo'] for x in calculo['faltantes']],
                calculado=calculo['totales'].get(t.unidad_peso))
