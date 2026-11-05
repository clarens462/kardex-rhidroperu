"""OOXML regression for the two consumers of the professional generator.

Excel LTSC normal-open evidence lives in the focused M07 diagnostic directory.
"""
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile
import xml.etree.ElementTree as ET
import pytest
from openpyxl import load_workbook
from app.services.configuracion_excel import plantilla_profesional


@pytest.mark.parametrize('workers',[False,True])
def test_table_owns_filter_without_overlapping_worksheet_filter(workers):
    args={'cargos':[SimpleNamespace(nombre='Cargo QA',descripcion='Ficticio')]} if workers else {
        'almacen':SimpleNamespace(codigo='000QA',nombre='Almacen ficticio'), 'unidades':['UND','PAR']}
    raw,layout=plantilla_profesional('Tenant QA',**args)
    ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with ZipFile(BytesIO(raw)) as z:
        assert z.testzip() is None
        for name in z.namelist():
            if name.endswith(('.xml','.rels')):ET.fromstring(z.read(name))
        sheet=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
        table=ET.fromstring(z.read('xl/tables/table1.xml'))
        assert sheet.find('m:autoFilter',ns) is None
        assert table.find('m:autoFilter',ns).attrib['ref']=='A4:G24'
        assert sheet.find('m:dataValidations/m:dataValidation',ns) is not None
        assert not any('vba' in name.lower() for name in z.namelist())
    wb=load_workbook(BytesIO(raw));ws=wb.worksheets[0]
    assert wb.sheetnames==list(layout) and ws.freeze_panes=='A5'
    assert [ws.cell(4,i).value for i in range(1,8)]==layout[ws.title]
    assert str(ws.merged_cells)=='A1:G1 A2:G2'
    assert ws['A5'].number_format=='@' and ws['G5' if not workers else 'F5'].number_format=='yyyy-mm-dd'
    assert ws['A4'].font.bold and len(ws.data_validations.dataValidation)==1
    assert ws.tables['DatosIniciales'].tableStyleInfo.name=='TableStyleMedium2'
    range_name='CargosAutorizados' if workers else 'UnidadesAutorizadas'
    assert ws.data_validations.dataValidation[0].formula1==range_name
    assert range_name in wb.defined_names
    if not workers:
        assert wb['CATALOGOS']['A5'].value=='000QA'
        assert ws['E5'].number_format=='0.00' and ws['F5'].number_format=='0.000000'
