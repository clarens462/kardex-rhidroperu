"""Bounded OOXML transport; no business writes or formula evaluation."""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
import time
import zipfile
from defusedxml import ElementTree as SafeXML
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.datavalidation import DataValidation

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 1000
HEADERS = {
    'PRODUCTOS': ['CODIGO','DESCRIPCION','UNIDAD','MARCA'],
    'EXISTENCIAS_INICIALES': ['CODIGO_PRODUCTO','ALMACEN_CODIGO','CANTIDAD','COSTO_UNITARIO','FECHA_APERTURA'],
    'CATALOGOS': ['ALMACEN_CODIGO','ALMACEN_NOMBRE','UNIDAD'],
}


def plantilla(almacenes, unidades):
    wb = Workbook()
    wb.remove(wb.active)
    for name, headers in HEADERS.items():
        ws = wb.create_sheet(name)
        ws.append(headers)
        ws.freeze_panes = 'A2'
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 27
        for row in ws.iter_rows(min_row=2, max_row=MAX_ROWS+1, max_col=len(headers)):
            for cell in row:
                cell.number_format = '@'
    cat = wb['CATALOGOS']
    for i in range(max(len(almacenes), len(unidades))):
        for j, value in enumerate([
            almacenes[i]['codigo'] if i < len(almacenes) else '',
            almacenes[i]['nombre'] if i < len(almacenes) else '',
            unidades[i] if i < len(unidades) else '',
        ], 1):
            cell = cat.cell(i+2, j, value)
            cell.data_type = 's'
    for sheet, col, catalog_col, count in [('PRODUCTOS','C','C',len(unidades)), ('EXISTENCIAS_INICIALES','B','A',len(almacenes))]:
        if count:
            validation = DataValidation(type='list', formula1=f"'CATALOGOS'!${catalog_col}$2:${catalog_col}${count+1}")
            validation.errorTitle = 'Valor no autorizado'
            validation.error = 'Selecciona un valor del catálogo.'
            validation.showErrorMessage = True
            wb[sheet].add_data_validation(validation)
            validation.add(f'{col}2:{col}{MAX_ROWS+1}')
    output = BytesIO()
    wb.save(output)
    return output.getvalue()


def leer_xlsx(contenido, *, layout=None, header_row=1, numeric_fields=None):
    layout = HEADERS if layout is None else layout
    numeric_fields = {('EXISTENCIAS_INICIALES', 'CANTIDAD'), ('EXISTENCIAS_INICIALES', 'COSTO_UNITARIO')} if numeric_fields is None else numeric_fields
    if not contenido or len(contenido) > MAX_BYTES:
        raise HTTPException(413, 'El archivo debe ser .xlsx y no superar 10 MiB.')
    started = time.monotonic()
    numeric_cells = {}
    try:
        with zipfile.ZipFile(BytesIO(contenido)) as package:
            parts = package.infolist()
            if len(parts) > 1000 or sum(p.file_size for p in parts) > 50*1024*1024:
                raise ValueError('El contenido descomprimido supera los límites.')
            if len({p.filename for p in parts}) != len(parts):
                raise ValueError('El archivo contiene entradas duplicadas.')
            for part in parts:
                name = part.filename.lower()
                if part.flag_bits & 1 or '..' in name.split('/') or name.startswith('/') or '\\' in name:
                    raise ValueError('Contenedor no permitido.')
                if part.file_size > max(part.compress_size, 1)*100:
                    raise ValueError('Expansión ZIP no permitida.')
                if any(x in name for x in ('vbaproject','embeddings/','externallinks/','activex/','connections.xml')):
                    raise ValueError('No se admite contenido activo ni enlaces externos.')
                if name.endswith(('.xml','.rels')):
                    root = SafeXML.fromstring(package.read(part))
                    if name.startswith('xl/worksheets/'):
                        numeric_cells[name] = {
                            node.attrib.get('r'): next((child.text for child in node if child.tag.rsplit('}',1)[-1]=='v'), None)
                            for node in root.iter() if node.tag.rsplit('}',1)[-1]=='c' and node.attrib.get('t','n')=='n'
                        }
                    for node in root.iter():
                        if node.tag.rsplit('}',1)[-1] == 'f' or node.attrib.get('TargetMode') == 'External':
                            raise ValueError('No se admiten fórmulas ni relaciones externas.')
                        if 'macroenabled' in node.attrib.get('ContentType','').lower():
                            raise ValueError('No se admiten macros.')
                if time.monotonic()-started > 10:
                    raise ValueError('Se excedió el tiempo de lectura.')
        wb = load_workbook(BytesIO(contenido), read_only=True, data_only=False, keep_links=False)
        try:
            if wb.sheetnames != list(layout):
                raise ValueError('Utiliza las tres hojas de la plantilla Kardex, en su orden original.')
            result = {}
            for name, headers in layout.items():
                ws = wb[name]
                if ws.max_row > MAX_ROWS+header_row or ws.max_column > len(headers):
                    raise ValueError(f'{name}: máximo {MAX_ROWS} filas y {len(headers)} columnas.')
                iterator = ws.iter_rows(values_only=True)
                for _ in range(header_row - 1):
                    next(iterator, ())
                if list(next(iterator, ())) != headers:
                    raise ValueError(f'{name}: encabezados incorrectos.')
                rows = []
                for number, values in enumerate(iterator, header_row + 1):
                    if number > MAX_ROWS+header_row or time.monotonic()-started > 10:
                        raise ValueError('Se excedió el límite de filas o tiempo.')
                    if not any(v is not None and v != '' for v in values):
                        continue
                    cells = {}
                    for column, (key, value) in enumerate(zip(headers, values), 1):
                        if (name, key) in numeric_fields:
                            # Read the exact numeric OOXML lexical value. The
                            # library's float conversion must not round costs.
                            original = numeric_cells.get(ws._worksheet_path.lower(),{}).get(f'{chr(64+column)}{number}')
                            if original is not None:
                                value = original
                        if isinstance(value, (datetime,date)):
                            value = value.date().isoformat() if isinstance(value,datetime) else value.isoformat()
                        # No floating-point arithmetic: decimal lexical input is
                        # revalidated against precision/range before any write.
                        if isinstance(value, (float,Decimal)):
                            value = str(value)
                        cells[key] = value
                    rows.append(dict(fila=number, datos=cells))
                result[name] = rows
            return result
        finally:
            wb.close()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, 'Excel inválido: '+str(exc)[:250]) from exc
