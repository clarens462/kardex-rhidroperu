"""Pure transport checks; no application, engine, tenant or database imports."""
from io import BytesIO
import zipfile
import pytest
from fastapi import HTTPException
from openpyxl import Workbook
from app.services.onboarding_excel import HEADERS, MAX_BYTES, leer_xlsx


def book():
    wb=Workbook();wb.remove(wb.active)
    for name,headers in HEADERS.items():wb.create_sheet(name).append(headers)
    wb['PRODUCTOS'].append(['00001','Producto','KG',None])
    wb['EXISTENCIAS_INICIALES'].append(['00001','ALM-001',1.25,2.125,'2026-10-20'])
    out=BytesIO();wb.save(out)
    return out.getvalue()


def replace_part(data,name,transform):
    result=BytesIO()
    with zipfile.ZipFile(BytesIO(data)) as source,zipfile.ZipFile(result,'w',compression=zipfile.ZIP_DEFLATED) as target:
        for part in source.infolist():
            value=source.read(part)
            target.writestr(part.filename,transform(value) if part.filename==name else value)
    return result.getvalue()


def test_exact_numeric_xml_and_leading_zero_text():
    data=replace_part(book(),'xl/worksheets/sheet2.xml',lambda b:b.replace(b'<v>2.125</v>',b'<v>999999999999.123456</v>'))
    parsed=leer_xlsx(data)
    assert parsed['PRODUCTOS'][0]['datos']['CODIGO']=='00001'
    assert parsed['EXISTENCIAS_INICIALES'][0]['datos']['CANTIDAD']=='1.25'
    assert parsed['EXISTENCIAS_INICIALES'][0]['datos']['COSTO_UNITARIO']=='999999999999.123456'


def test_compressed_upload_size_bound():
    with pytest.raises(HTTPException) as e:leer_xlsx(b'x'*(MAX_BYTES+1))
    assert e.value.status_code==413


def test_expanding_zip_rejected_before_parsing():
    out=BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as target:target.writestr('xl/sharedStrings.xml',b'X'*2_000_000)
    with pytest.raises(HTTPException,match='Expansión ZIP'):leer_xlsx(out.getvalue())


def test_entity_xml_rejected():
    def malicious(content):
        text=content.decode()
        return ('<!DOCTYPE workbook [<!ENTITY xxe SYSTEM "file:///forbidden">]>'+text.replace('</workbook>','&xxe;</workbook>')).encode()
    with pytest.raises(HTTPException):leer_xlsx(replace_part(book(),'xl/workbook.xml',malicious))


def test_external_relationship_rejected():
    data=replace_part(book(),'xl/_rels/workbook.xml.rels',lambda b:b.replace(b'</Relationships>',b'<Relationship Id="external" Type="externalLink" Target="https://example.com" TargetMode="External"/></Relationships>'))
    with pytest.raises(HTTPException,match='relaciones externas'):leer_xlsx(data)


def test_actual_row_limit():
    wb=Workbook();wb.remove(wb.active)
    for name,headers in HEADERS.items():wb.create_sheet(name).append(headers)
    for i in range(1001):wb['PRODUCTOS'].append([f'P{i}','Producto','UND',None])
    out=BytesIO();wb.save(out)
    with pytest.raises(HTTPException,match='máximo 1000'):leer_xlsx(out.getvalue())
