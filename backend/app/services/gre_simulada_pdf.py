"""UAT-004: PDF de una GRE simulada. Se genera en el servidor desde los datos guardados, sin red, sin firma digital, sin CDR, sin QR ni
hash de SUNAT. Cada página repite las tres leyendas obligatorias y una marca diagonal; el formato es deliberadamente distinto de una
representación impresa oficial. Determinista (invariant): el mismo estado produce exactamente los mismos bytes."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

LEYENDAS = ('DOCUMENTO SIMULADO — SIN VALIDEZ TRIBUTARIA', 'NO EMITIDO POR SUNAT', 'NO AUTORIZA TRASLADO REAL')
ROJO = colors.HexColor('#9b1c1c'); GRIS = colors.HexColor('#4b5563'); FONDO = colors.HexColor('#f3f4f6'); LINEA = colors.HexColor('#d1d5db')
NORMAL = ParagraphStyle('sim_normal', fontName='Helvetica', fontSize=8.4, leading=10.6)
PEQUENO = ParagraphStyle('sim_pequeno', parent=NORMAL, fontSize=7.4, leading=9.2, textColor=GRIS)
NEGRITA = ParagraphStyle('sim_negrita', parent=NORMAL, fontName='Helvetica-Bold')
TITULO = ParagraphStyle('sim_titulo', parent=NORMAL, fontName='Helvetica-Bold', fontSize=13, leading=16)
SECCION = ParagraphStyle('sim_seccion', parent=NORMAL, fontName='Helvetica-Bold', fontSize=9.2, leading=12, textColor=ROJO, spaceBefore=6, spaceAfter=3)


def _p(texto, estilo=NORMAL):
    return Paragraph(escape(str(texto if texto not in (None, '') else '—')), estilo)


def _pagina(canvas, doc):
    ancho, alto = A4
    canvas.saveState()
    # Marca diagonal en toda la página.
    canvas.setFillColor(colors.Color(.75, .1, .1, alpha=.10)); canvas.setFont('Helvetica-Bold', 54)
    canvas.translate(ancho / 2, alto / 2); canvas.rotate(35)
    canvas.drawCentredString(0, 18, 'SIMULACIÓN'); canvas.drawCentredString(0, -44, 'SIN VALIDEZ')
    canvas.restoreState()
    canvas.saveState()
    # Banda superior con la leyenda principal y las dos secundarias.
    canvas.setFillColor(ROJO); canvas.rect(0, alto - 17 * mm, ancho, 17 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.white); canvas.setFont('Helvetica-Bold', 12.5)
    canvas.drawCentredString(ancho / 2, alto - 8.2 * mm, LEYENDAS[0])
    canvas.setFont('Helvetica-Bold', 9.5)
    canvas.drawCentredString(ancho / 2, alto - 13.6 * mm, f'{LEYENDAS[1]}   ·   {LEYENDAS[2]}')
    # Pie: las tres leyendas otra vez y el origen local.
    canvas.setFillColor(ROJO); canvas.setFont('Helvetica-Bold', 7.6)
    canvas.drawCentredString(ancho / 2, 11 * mm, '   ·   '.join(LEYENDAS))
    canvas.setFillColor(GRIS); canvas.setFont('Helvetica', 6.8)
    canvas.drawCentredString(ancho / 2, 7 * mm, f'Generado localmente por el simulador de Kardex en una instancia de ensayo. Sin firma digital, sin CDR, sin QR ni hash de SUNAT. Página {doc.page}.')
    canvas.restoreState()


def _tabla(filas, anchos, cabecera=False):
    t = Table(filas, colWidths=anchos, hAlign='LEFT')
    estilo = [('VALIGN', (0, 0), (-1, -1), 'TOP'), ('GRID', (0, 0), (-1, -1), .4, LINEA), ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4)]
    if cabecera:
        estilo += [('BACKGROUND', (0, 0), (-1, 0), FONDO)]
    else:
        estilo += [('BACKGROUND', (0, 0), (0, -1), FONDO)]
    t.setStyle(TableStyle(estilo)); return t


def _persona(p):
    return f"{p.get('nombre')} ({p.get('tipo_documento')}-{p.get('documento')})" if p else None


def _punto(p):
    if not p:
        return None
    lugar = p.get('lugar') or {}
    zona = ', '.join(x for x in (lugar.get('distrito'), lugar.get('provincia'), lugar.get('departamento')) if x)
    anexo = f" · establecimiento {p['establecimiento']}" if p.get('establecimiento') else ''
    return f"{p.get('direccion')} — ubigeo {p.get('ubigeo')}{' (' + zona + ')' if zona else ''}{anexo}"


CLASIFICACION = {'ESTABLECIMIENTO_PROPIO': 'Establecimiento fiscal propio', 'OBRA_CLIENTE': 'Obra o ubicación de cliente',
                 'PUNTO_OPERATIVO': 'Punto operativo / recepción', 'OTRO': 'Otro punto físico'}
CAJA = ParagraphStyle('sim_caja', parent=NORMAL, fontName='Helvetica-Bold', fontSize=10.5, leading=13, alignment=1)
CAJA_PEQ = ParagraphStyle('sim_caja_peq', parent=PEQUENO, alignment=1)
ETIQUETA = ParagraphStyle('sim_etiqueta', parent=PEQUENO, fontName='Helvetica-Bold', textColor=GRIS)


def generar(vista: dict) -> bytes:
    """`vista` es la vista pública de la GRE simulada (gre_simulada.vista); no se consulta nada más. UAT-008: las guías emitidas con la
    estructura nueva (origen_datos.documento = GRE_SIM_DOC_V2) se imprimen ordenadas como la vista previa; las anteriores, igual que siempre."""
    if ((vista.get('traslado') or {}).get('origen_datos') or {}).get('documento') == 'GRE_SIM_DOC_V2':
        return _generar_v2(vista)
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=23 * mm, bottomMargin=17 * mm,
                            title=f"{vista['numero']} — DOCUMENTO SIMULADO", author='Simulador local de Kardex (ensayo)',
                            subject=' / '.join(LEYENDAS), creator='Kardex UAT-004', invariant=1)
    t = vista['traslado']; r = vista['remitente']; ancho = A4[0] - 28 * mm
    h = [Paragraph('Ensayo de guía de remisión · simulación local de Kardex', TITULO),
         _p(f"Número de ensayo: {vista['numero']}. No es una serie ni un correlativo de SUNAT y no puede usarse como tal.", NEGRITA),
         _p(f"Estado de la simulación: {vista['estado_texto']}. Ningún estado de este documento es una respuesta de SUNAT.", NORMAL), Spacer(1, 4)]
    h += [Paragraph('Datos del ensayo', SECCION), _tabla([
        [_p('Emisor de ensayo', NEGRITA), _p(f"{r.get('razon_social') or r.get('nombre')} · RUC {r.get('ruc')} (dato de la instancia de ensayo)")],
        [_p('Proyecto', NEGRITA), _p(vista.get('proyecto_nombre'))],
        [_p('Almacén de origen', NEGRITA), _p(vista.get('almacen_codigo'))],
        [_p('Fecha de emisión del ensayo', NEGRITA), _p(vista['fecha_emision'])],
        [_p('Fecha de inicio del traslado', NEGRITA), _p(vista['fecha_traslado'])],
        [_p('Motivo de traslado', NEGRITA), _p(f"{t['motivo']} — {t.get('motivo_nombre')}" + (f" ({t['motivo_descripcion']})" if t.get('motivo_descripcion') else ''))],
        [_p('Destinatario', NEGRITA), _p(_persona(t.get('destinatario')))],
        *([[_p('Proveedor', NEGRITA), _p(_persona(t['proveedor']))]] if t.get('proveedor') else []),
        *([[_p('Comprador', NEGRITA), _p(_persona(t['comprador']))]] if t.get('comprador') else []),
        [_p('Punto de partida', NEGRITA), _p(_punto(t.get('partida')))],
        [_p('Punto de llegada', NEGRITA), _p(_punto(t.get('llegada')))],
    ], [46 * mm, ancho - 46 * mm])]
    transporte = [[_p('Modalidad', NEGRITA), _p(f"{t['modalidad']} — {t.get('modalidad_nombre')}")]]
    if t.get('transportista'):
        transporte.append([_p('Transportista', NEGRITA), _p(f"{t['transportista']['razon_social']} (RUC {t['transportista']['ruc']})")])
    if t.get('vehiculo_placa'):
        transporte.append([_p('Vehículo', NEGRITA), _p(t['vehiculo_placa'])])
    if t.get('conductor'):
        c = t['conductor']; transporte.append([_p('Conductor', NEGRITA), _p(f"{c['nombre']} ({c['tipo_documento']}-{c['documento']}) · licencia {c['licencia']}")])
    if t.get('vehiculo_m1_l'):
        transporte.append([_p('Vehículo M1/L', NEGRITA), _p('Sí')])
    # UAT-005: trazabilidad del peso declarado (las guías anteriores, sin instantánea de origen, se imprimen igual que antes).
    pe = ((t.get('origen_datos') or {}).get('campos') or {}).get('peso') or {}
    origen_peso = (' · calculado desde el peso bruto unitario de los productos' if pe.get('fuente') == 'PRODUCTOS'
                   else ' · declarado y confirmado por quien emitió' if pe.get('confirmado_por_id') else '')
    transporte.append([_p('Peso bruto', NEGRITA), _p(f"{t['peso_bruto']} {t['unidad_peso']}{origen_peso}")])
    h += [Paragraph('Transporte', SECCION), _tabla(transporte, [46 * mm, ancho - 46 * mm])]
    bienes = [[_p('Código', NEGRITA), _p('Descripción', NEGRITA), _p('Unidad', NEGRITA), _p('Cantidad', NEGRITA)]]
    bienes += [[_p(m.get('codigo')), _p(m.get('descripcion')), _p(m.get('unidad')), _p(m['cantidad'])] for m in vista['materiales_detalle']]
    h += [Paragraph('Bienes del ensayo', SECCION), _tabla(bienes, [30 * mm, ancho - 80 * mm, 22 * mm, 28 * mm], cabecera=True)]
    if vista.get('observacion'):
        h += [Paragraph('Observaciones', SECCION), _p(vista['observacion'])]
    respuestas = [[_p('Fecha', NEGRITA), _p('Respuesta simulada', NEGRITA), _p('Detalle', NEGRITA)]]
    respuestas += [[_p(x['creado_en'][:19].replace('T', ' ')), _p(x['escenario_texto']), _p(f"{x['codigo']}: {x['mensaje']}")] for x in vista['respuestas']]
    if len(respuestas) == 1:
        respuestas.append([_p('—'), _p('Sin respuesta simulada todavía'), _p('—')])
    h += [Paragraph('Respuestas generadas por el simulador local', SECCION), _tabla(respuestas, [34 * mm, 42 * mm, ancho - 76 * mm], cabecera=True),
          Spacer(1, 6), _p('Este documento es una simulación de ensayo generada por Kardex sin contacto con SUNAT. No sustenta el traslado de bienes, '
                           'no tiene validez tributaria y no puede convertirse en una guía oficial. Sus respuestas las generó el simulador local, no SUNAT.', PEQUENO)]
    doc.build(h, onFirstPage=_pagina, onLaterPages=_pagina)
    return buf.getvalue()


DOCUMENTO = {'1': 'DNI', '4': 'Carné de extranjería', '6': 'RUC', '7': 'Pasaporte'}
NEGRO = colors.HexColor('#111827'); BORDE = colors.HexColor('#9ca3af')
CAJA_RUC = ParagraphStyle('sim_caja_ruc', parent=CAJA, fontSize=14, leading=18)
CAJA_ROJA = ParagraphStyle('sim_caja_roja', parent=CAJA, fontSize=9, leading=12, textColor=ROJO)
EMISOR = ParagraphStyle('sim_emisor', parent=TITULO, fontSize=14, leading=17, spaceAfter=3)
LINEA_VALOR = ParagraphStyle('sim_linea_valor', parent=NORMAL, fontSize=8.2)
TITULO_CAJA = ParagraphStyle('sim_titulo_caja', parent=NEGRITA, fontSize=8, alignment=1)
DERECHA = ParagraphStyle('sim_derecha', parent=NORMAL, alignment=2)
DERECHA_N = ParagraphStyle('sim_derecha_n', parent=NEGRITA, alignment=2)
TOTAL = ParagraphStyle('sim_total', parent=NEGRITA, fontSize=7.6, leading=10.6)


def _tipo_doc(p):
    return DOCUMENTO.get((p or {}).get('tipo_documento'), 'Documento')


def _punto_v2(p, campo=None):
    """Dirección en mayúsculas, como el formulario impreso; la zona, el código y la condición del lugar en texto secundario."""
    if not p:
        return escape('No aplica en este motivo')
    lugar = p.get('lugar') or {}
    zona = ' - '.join(x for x in (lugar.get('departamento'), lugar.get('provincia'), lugar.get('distrito')) if x)
    extra = [zona, f"ubigeo {p.get('ubigeo')}"]
    if p.get('establecimiento'):
        extra.append(f"código de establecimiento {p['establecimiento']}")
    campo = campo or {}
    if campo.get('clasificacion'):
        extra.append(CLASIFICACION.get(campo['clasificacion'], campo['clasificacion']))
    if campo.get('punto_recepcion'):
        extra.append(f"Recepción: {campo['punto_recepcion']}")
    return f"{escape(str(p.get('direccion') or '').upper())} <font color='#4b5563'>· {escape(' · '.join(x for x in extra if x).upper())}</font>"


def _caja(titulo, filas, ancho):
    """Recuadro con título gris centrado y pares etiqueta | valor, como los bloques de destinatario y transporte de una guía impresa."""
    datos = [[Paragraph(escape(titulo.upper()), TITULO_CAJA), '']] + [[_p(e, PEQUENO), _p(v)] for e, v in filas]
    t = Table(datos, colWidths=[ancho * .4, ancho * .6], hAlign='LEFT')
    t.setStyle(TableStyle([('SPAN', (0, 0), (1, 0)), ('BACKGROUND', (0, 0), (1, 0), FONDO), ('GRID', (0, 0), (-1, -1), .5, BORDE), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                           ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4), ('TOPPADDING', (0, 0), (-1, -1), 2.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)]))
    return t


def _generar_v2(vista: dict) -> bytes:
    """UAT-008: misma distribución que la vista previa de la pantalla (GreSimuladaDocumento), con la estructura de una guía impresa: cabecera con
    emisor y recuadro del documento, fechas y puntos, destinatario y transporte, bienes, observaciones, pie con motivo y totales, y el aviso de
    ensayo donde una guía real lleva el QR. Conserva banda, marca diagonal y leyendas de UAT-004 en cada página; sin QR, hash ni serie oficial."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=23 * mm, bottomMargin=17 * mm,
                            title=f"{vista['numero']} — DOCUMENTO SIMULADO", author='Simulador local de Kardex (ensayo)',
                            subject=' / '.join(LEYENDAS), creator='Kardex UAT-008', invariant=1)
    t = vista['traslado']; r = vista['remitente']; ancho = A4[0] - 28 * mm
    campos = (t.get('origen_datos') or {}).get('campos') or {}
    emisor = [Paragraph(escape(str(r.get('razon_social') or r.get('nombre') or '').upper()), EMISOR), _p(f"RUC {r.get('ruc')} · emisor de la instancia de ensayo", PEQUENO),
              _p(f"Almacén de origen: {vista.get('almacen_codigo') or '—'}", PEQUENO), _p(f"Proyecto: {vista.get('proyecto_nombre') or '—'}", PEQUENO)]
    caja = [Paragraph(f"R.U.C. {escape(str(r.get('ruc')))}", CAJA_RUC), Paragraph('GUÍA DE REMISIÓN REMITENTE', CAJA), Paragraph('ENSAYO · SIMULADA', CAJA_ROJA),
            Paragraph(escape(vista['numero']), CAJA), Paragraph(f"Estado: {escape(vista['estado_texto'])}", CAJA_PEQ)]
    cab = Table([[emisor, caja]], colWidths=[ancho - 72 * mm, 72 * mm], hAlign='LEFT')
    cab.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('BOX', (1, 0), (1, 0), 1.2, NEGRO), ('LEFTPADDING', (0, 0), (-1, -1), 4),
                             ('TOPPADDING', (1, 0), (1, 0), 6), ('BOTTOMPADDING', (1, 0), (1, 0), 6)]))
    h = [cab, Spacer(1, 9)]
    # Fechas y puntos: «Etiqueta : valor» con línea inferior.
    e, dos = 36 * mm, 3 * mm; mitad = (ancho - 2 * (e + dos)) / 2
    lineas = Table([[_p('Fecha de emisión', PEQUENO), ':', _p(vista['fecha_emision'], LINEA_VALOR), _p('Fecha de inicio del traslado', PEQUENO), ':', _p(vista['fecha_traslado'], LINEA_VALOR)],
                    [_p('Punto de partida', PEQUENO), ':', Paragraph(_punto_v2(t.get('partida')), LINEA_VALOR), '', '', ''],
                    [_p('Punto de llegada', PEQUENO), ':', Paragraph(_punto_v2(t.get('llegada'), campos.get('llegada')), LINEA_VALOR), '', '', '']],
                   colWidths=[e, dos, mitad, e, dos, mitad], hAlign='LEFT')
    lineas.setStyle(TableStyle([('SPAN', (2, 1), (5, 1)), ('SPAN', (2, 2), (5, 2)), ('LINEBELOW', (2, 0), (2, 0), .5, BORDE), ('LINEBELOW', (5, 0), (5, 0), .5, BORDE),
                                ('LINEBELOW', (2, 1), (5, 2), .5, BORDE), ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('FONTSIZE', (0, 0), (-1, -1), 8),
                                ('LEFTPADDING', (0, 0), (-1, -1), 2), ('TOPPADDING', (0, 0), (-1, -1), 2.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)]))
    h += [lineas, Spacer(1, 8)]
    # Destinatario (y comprador o proveedor) y empresa de transportes | unidad de transporte y conductor.
    col = (ancho - 6 * mm) / 2
    izq = [_caja('Destinatario', [('Razón social o nombre', (t.get('destinatario') or {}).get('nombre')), (_tipo_doc(t.get('destinatario')), (t.get('destinatario') or {}).get('documento'))], col)]
    for clave, titulo in (('comprador', 'Comprador'), ('proveedor', 'Proveedor')):
        if t.get(clave):
            izq += [Spacer(1, 5), _caja(titulo, [('Razón social o nombre', t[clave].get('nombre')), (_tipo_doc(t[clave]), t[clave].get('documento'))], col)]
    tr = t.get('transportista')
    izq += [Spacer(1, 5), _caja('Empresa de transportes', [('Razón social', tr['razon_social']), ('RUC', tr['ruc'])] if tr else [('Razón social', 'No aplica: transporte privado')], col)]
    c = t.get('conductor') or {}
    if t.get('vehiculo_m1_l'):
        unidad = [('Vehículo M1 o L', 'Sí: no se consignan vehículo ni conductor')]
    elif tr and not t.get('vehiculo_placa'):
        unidad = [('Vehículo y conductor', 'Los registra el transportista')]
    else:
        unidad = [('Placa del vehículo', t.get('vehiculo_placa')), ('Conductor', c.get('nombre')), (_tipo_doc(c), c.get('documento')), ('Licencia de conducir', c.get('licencia'))]
    partes = Table([[izq, [_caja('Unidad de transporte y conductor', unidad, col)]]], colWidths=[col + 3 * mm, col + 3 * mm], hAlign='LEFT')
    partes.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (0, 0), 3 * mm),
                                ('LEFTPADDING', (1, 0), (1, 0), 3 * mm), ('RIGHTPADDING', (1, 0), (1, 0), 0), ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 0)]))
    ref = Table([[_p('Referencia interna:', PEQUENO), _p(f"Entrega del almacén {vista.get('almacen_codigo') or '—'} al proyecto {vista.get('proyecto_nombre') or '—'}")]],
                colWidths=[36 * mm, ancho - 36 * mm], hAlign='LEFT')
    ref.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), .5, BORDE), ('LINEAFTER', (0, 0), (0, 0), .5, BORDE), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                             ('LEFTPADDING', (0, 0), (-1, -1), 4), ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]))
    h += [partes, Spacer(1, 7), ref, Spacer(1, 8)]
    bienes = [[_p('N.º', DERECHA_N), _p('CÓDIGO', NEGRITA), _p('DESCRIPCIÓN', NEGRITA), _p('CANTIDAD', DERECHA_N), _p('U.M.', NEGRITA)]]
    bienes += [[_p(i, DERECHA), _p(m.get('codigo')), _p(m.get('descripcion')), _p(m['cantidad'], DERECHA), _p(m.get('unidad'))] for i, m in enumerate(vista['materiales_detalle'], 1)]
    tb = Table(bienes, colWidths=[10 * mm, 30 * mm, ancho - 82 * mm, 24 * mm, 18 * mm], hAlign='LEFT', repeatRows=1)
    tb.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), .5, BORDE), ('BACKGROUND', (0, 0), (-1, 0), FONDO), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                            ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4), ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]))
    h += [tb, Spacer(1, 6), Paragraph(f"<b>Observaciones:</b> {escape(vista.get('observacion') or 'Sin observaciones.')}", NORMAL), Spacer(1, 10)]
    # Pie: motivo a la izquierda; peso, ítems y modalidad a la derecha.
    pe = campos.get('peso') or {}
    origen_peso = (' · calculado desde los productos' if pe.get('fuente') == 'PRODUCTOS' else ' · declarado y confirmado' if pe.get('confirmado_por_id') else '')
    motivo = [_p('MOTIVO DEL TRASLADO', NEGRITA), _p(f"{t['motivo']} — {t.get('motivo_nombre')}")]
    if t.get('motivo_descripcion'):
        motivo.append(_p(f"Sustento: {t['motivo_descripcion']}", PEQUENO))
    peso = [_p(f"{t['peso_bruto']} {t['unidad_peso']}")] + ([_p(origen_peso[3:], PEQUENO)] if origen_peso else [])
    totales = Table([[_p('PESO BRUTO TOTAL:', TOTAL), peso], [_p('N.º DE ÍTEMS:', TOTAL), _p(len(vista['materiales_detalle']))],
                     [_p('MODALIDAD DE TRASLADO:', TOTAL), _p(f"{t['modalidad']} — {t.get('modalidad_nombre')}")]], colWidths=[41 * mm, ancho * .5 - 41 * mm - 10], hAlign='LEFT')
    totales.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('TOPPADDING', (0, 0), (-1, -1), 1.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5)]))
    pie = Table([[motivo, totales]], colWidths=[ancho * .5, ancho * .5], hAlign='LEFT')
    pie.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), .8, NEGRO), ('LINEAFTER', (0, 0), (0, 0), .8, NEGRO), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                             ('LEFTPADDING', (0, 0), (-1, -1), 8), ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 8)]))
    respuestas = [[_p('Fecha', NEGRITA), _p('Respuesta simulada', NEGRITA), _p('Detalle', NEGRITA)]]
    respuestas += [[_p(x['creado_en'][:19].replace('T', ' ')), _p(x['escenario_texto']), _p(f"{x['codigo']}: {x['mensaje']}")] for x in vista['respuestas']]
    if len(respuestas) == 1:
        respuestas.append([_p('—'), _p('Sin respuesta simulada todavía'), _p('—')])
    aviso = Table([[_p('Representación de ensayo generada por el simulador local de Kardex sin contacto con SUNAT: sin QR, sin hash, sin firma digital ni CDR. '
                       'No se envía a SUNAT, no tiene validez tributaria, no autoriza un traslado real y no puede convertirse en una guía oficial. '
                       'Sus respuestas las generó el simulador local.', NEGRITA)]], colWidths=[ancho], hAlign='LEFT')
    aviso.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), 1.4, ROJO), ('LEFTPADDING', (0, 0), (-1, -1), 6), ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
    h += [pie, Paragraph('Respuestas generadas por el simulador local', SECCION), _tabla(respuestas, [34 * mm, 42 * mm, ancho - 76 * mm], cabecera=True), Spacer(1, 8), aviso]
    doc.build(h, onFirstPage=_pagina, onLaterPages=_pagina)
    return buf.getvalue()
