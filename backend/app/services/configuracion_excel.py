"""Professional OOXML templates over the same bounded, non-executable reader."""
from io import BytesIO
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.workbook.defined_name import DefinedName

PRODUCT_HEADERS=['CODIGO','DESCRIPCION','MARCA','UNIDAD','CANTIDAD_INICIAL','COSTO_UNITARIO','FECHA_APERTURA']
WORKER_HEADERS=['DOCUMENTO','NOMBRE_COMPLETO','CARGO','AREA','TELEFONO','FECHA_INGRESO','OBSERVACION']


def plantilla_profesional(tenant, *, almacen=None, unidades=(), cargos=()):
    workers=almacen is None
    main='TRABAJADORES' if workers else 'PRODUCTOS_INICIALES'
    headers=WORKER_HEADERS if workers else PRODUCT_HEADERS
    cat_name='CARGOS' if workers else 'CATALOGOS'
    cat_headers=['CARGO','DESCRIPCION'] if workers else ['ALMACEN_CODIGO','ALMACEN_NOMBRE','UNIDAD']
    layout={main:headers,cat_name:cat_headers,'INSTRUCCIONES':['CAMPO','OBLIGATORIEDAD','INDICACION']}
    wb=Workbook();wb.remove(wb.active)
    title=f'{tenant} · '+('Maestro compartido de trabajadores' if workers else f"{almacen.codigo} · {almacen.nombre}")
    for name,cols in layout.items():
        ws=wb.create_sheet(name);ws.sheet_view.showGridLines=False
        ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=len(cols));ws.cell(1,1,title)
        ws.cell(1,1).font=Font(size=15,bold=True,color='FFFFFF');ws.cell(1,1).fill=PatternFill('solid',fgColor='20245C');ws.row_dimensions[1].height=32
        ws.merge_cells(start_row=2,start_column=1,end_row=2,end_column=len(cols))
        ws.cell(2,1,'Completa solo las filas debajo del encabezado. Consulta INSTRUCCIONES antes de confirmar.');ws.cell(2,1).alignment=Alignment(wrap_text=True);ws.row_dimensions[2].height=30
        for j,col in enumerate(cols,1):
            cell=ws.cell(4,j,col);cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='20245C')
            ws.column_dimensions[cell.column_letter].width=40 if col in ('DESCRIPCION','NOMBRE_COMPLETO','INDICACION') else 26
        ws.freeze_panes='A5'
        # The main sheet's Table owns its filter. A worksheet autoFilter on
        # the same range makes Excel LTSC reject the workbook on normal open.
        if name != main:ws.auto_filter.ref=f'A4:{ws.cell(4,len(cols)).column_letter}24'
    ws=wb[main]
    for row in ws.iter_rows(min_row=5,max_row=24,max_col=len(headers)):
        for cell in row:cell.number_format='@'
    for i in range(5,25):ws.cell(i,6 if workers else 7).number_format='yyyy-mm-dd'
    table=Table(displayName='DatosIniciales',ref=f'A4:{ws.cell(4,len(headers)).column_letter}24')
    table.tableStyleInfo=TableStyleInfo(name='TableStyleMedium2',showRowStripes=True);ws.add_table(table)
    catalogue=wb[cat_name]
    if workers:
        for i,cargo in enumerate(cargos,5):catalogue.cell(i,1,cargo.nombre);catalogue.cell(i,2,cargo.descripcion)
        instructions=[('DOCUMENTO','Opcional','Texto; conserva ceros. No se fusionan personas por nombre. Sin documento, cualquier coincidencia de nombre requiere revisión manual.'),('NOMBRE_COMPLETO','Obligatorio','Usa el nombre completo, tal como lo administra HSE.'),('CARGO','Obligatorio','Debe existir y estar activo. Si falta, créalo manualmente en Maestros → Cargos y vuelve a validar.'),('AREA / TELEFONO / FECHA_INGRESO / OBSERVACION','Opcionales','Datos del maestro HSE; fecha AAAA-MM-DD. No se crean cuentas, roles ni asignaciones a obras.'),('Duplicados','Revisión','Documento existente con datos diferentes bloquea la fila; no se actualizan referencias históricas.'),('Ejemplo ficticio (no importar)','Ejemplo','QA-0001 | Persona de ejemplo | Cargo previamente creado')]
        count=len(cargos);target='C';source='A'
    else:
        for i in range(max(len(unidades),1)):
            catalogue.cell(i+5,1,almacen.codigo);catalogue.cell(i+5,2,almacen.nombre)
            if i<len(unidades):catalogue.cell(i+5,3,unidades[i])
        instructions=[('CODIGO','Opcional con generación automática','Texto, conserva ceros iniciales. Si queda vacío activa generación automática al subir; revisarás el código antes de confirmar.'),('DESCRIPCION / UNIDAD','Obligatorios','Identidad del producto compartida por tenant. Usa una unidad del catálogo, sin conversiones.'),('MARCA','Opcional','Una coincidencia requiere identidad completa exacta, no nombres parecidos. Ante ambigüedad selecciona el código existente.'),('CANTIDAD_INICIAL','Opcional','Vacía: solo catálogo. UND/PAR requieren enteros; otras unidades hasta dos decimales.'),('COSTO_UNITARIO / FECHA_APERTURA','Requeridos solo con cantidad','Costo no negativo, hasta seis decimales; fecha AAAA-MM-DD no futura. Costos cero requieren aceptación explícita.'),('Destino y permisos','Importante','Este archivo se procesa solo para el almacén seleccionado en Kardex; CATALOGOS no concede permisos. Sin elegibilidad puedes crear catálogo, pero no APERTURA.'),('Confirmaciones','Independientes','Primero catálogo, después APERTURA completa. No se crean compras ni ajustes. Corrige errores en Excel y vuelve a validar.'),('Ejemplo ficticio (no importar)','Ejemplo','(vacío) | Producto de ejemplo | Marca ejemplo | unidad del catálogo | (sin cantidad para catálogo)')]
        count=len(unidades);target='D';source='C'
        for col in ('E','F'):
            for i in range(5,25):ws[f'{col}{i}'].number_format='0.00' if col=='E' else '0.000000'
    instructions.extend([('Seguridad','Obligatorio','Solo .xlsx, máximo 10 MiB y 1.000 filas. Sin fórmulas, macros ni enlaces externos.'),('Correcciones','Procedimiento','Revisa hoja, fila y campo en la previsualización. No se confirmará una operación con errores bloqueantes.')])
    for i,values in enumerate(instructions,5):
        for j,value in enumerate(values,1):wb['INSTRUCCIONES'].cell(i,j,value).alignment=Alignment(wrap_text=True,vertical='top')
        wb['INSTRUCCIONES'].row_dimensions[i].height=60
    wb['INSTRUCCIONES'].column_dimensions['C'].width=100
    for i,col in enumerate(headers,1):ws.cell(4,i).comment=Comment('Consulta INSTRUCCIONES para obligatoriedad y reglas de '+col,'Kardex')
    if count:
        # A named range keeps Excel's normal Save from rewriting a direct
        # cross-sheet list into an x14 extension with an xm:f element, which
        # the bounded importer deliberately rejects as executable content.
        catalog_range='CargosAutorizados' if workers else 'UnidadesAutorizadas'
        wb.defined_names.add(DefinedName(catalog_range,attr_text=f"'{cat_name}'!${source}$5:${source}${count+4}"))
        validation=DataValidation(type='list',formula1=catalog_range,allow_blank=False)
        validation.errorTitle='Valor no autorizado';validation.error='Selecciona un valor del catálogo.';validation.showErrorMessage=True
        ws.add_data_validation(validation);validation.add(f'{target}5:{target}1004')
    output=BytesIO();wb.save(output)
    return output.getvalue(),layout
