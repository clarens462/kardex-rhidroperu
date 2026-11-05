"""SUNAT catalogue subsets used by GRE preparation. Codes must be confirmed against the official SUNAT GRE manual
before real emission; until then the guide can be prepared and validated but never emitted."""
ESTADO_CATALOGOS = 'PENDIENTE_VERIFICACION_OFICIAL_SUNAT'

# Catálogo 20 (motivo de traslado) — subset relevant to Kardex deliveries.
MOTIVOS = {
    '01': dict(nombre='Venta', destinos={'TERCERO'}),
    '04': dict(nombre='Traslado entre establecimientos de la misma empresa', destinos={'ALMACEN', 'PROYECTO'}, requiere_establecimientos=True),
    '13': dict(nombre='Otros', destinos={'PROYECTO', 'TERCERO', 'ALMACEN'}, requiere_descripcion=True),
}
# Catálogo 18 (modalidad de transporte).
MODALIDADES = {'01': 'Transporte público', '02': 'Transporte privado'}
# Catálogo 06 (tipo de documento de identidad) — subset.
DOCUMENTOS = {'1': 'DNI', '4': 'Carnet de extranjería', '6': 'RUC', '7': 'Pasaporte', 'A': 'Cédula diplomática'}
UNIDADES_PESO = {'KGM': 'Kilogramos', 'TNE': 'Toneladas'}
MOTIVO_PROPUESTO = {'PROYECTO': '13', 'ALMACEN': '04', 'TERCERO': '01'}


def ruc_valido(ruc: str) -> bool:
    """11 digits, valid prefix and modulo-11 check digit."""
    if not (isinstance(ruc, str) and len(ruc) == 11 and ruc.isdigit() and ruc[:2] in ('10', '15', '16', '17', '20')):
        return False
    resto = sum(int(d) * w for d, w in zip(ruc[:10], (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))) % 11
    return int(ruc[10]) == (11 - resto) % 10


def documento_valido(tipo: str, numero: str) -> bool:
    if tipo == '6':
        return ruc_valido(numero)
    if tipo == '1':
        return len(numero) == 8 and numero.isdigit()
    return tipo in DOCUMENTOS and 1 <= len(numero) <= 15 and numero.isalnum()


def catalogos():
    return dict(estado=ESTADO_CATALOGOS,
                motivos=[dict(codigo=k, nombre=v['nombre'], destinos=sorted(v['destinos']), requiere_descripcion=v.get('requiere_descripcion', False))
                         for k, v in MOTIVOS.items()],
                modalidades=[dict(codigo=k, nombre=v) for k, v in MODALIDADES.items()],
                documentos=[dict(codigo=k, nombre=v) for k, v in DOCUMENTOS.items()],
                unidades_peso=[dict(codigo=k, nombre=v) for k, v in UNIDADES_PESO.items()],
                motivo_propuesto=MOTIVO_PROPUESTO)
