import hashlib
import uuid

import pytest
from app.services.gre5e.contracts import ErrorConector
from app.services.gre5e.cdr_documentos import documento_cdr
from app.services.gre5e.cdr_real import verificar_cdr
from test_gre_sunat_real import IDN, sunat_pki, cdr


@pytest.fixture
def stored(sunat_pki):
    data=cdr(sunat_pki)
    ticket=str(uuid.uuid4())
    digest=hashlib.sha256(data).hexdigest()
    return dict(tenant_id=IDN.tenant_id,empresa_id=IDN.empresa_id,guia_id=IDN.guia_id,ruc=IDN.ruc,
                serie=IDN.serie,correlativo=IDN.correlativo,simulado=True,ticket=ticket,cdr=data,hash_cdr=digest,
                recibo=dict(origen='SIMULADOR_LOCAL',aceptacion_sunat=False,ticket=ticket,
                            cdr_sha256=digest,codigo_cdr_observado='0'))


def test_synthetic_cdr_download_never_claims_sunat_acceptance(stored):
    doc=documento_cdr(IDN,stored,ticket_consultado=stored['ticket'])
    assert doc.contenido==stored['cdr'] and doc.nombre.startswith('SIMULADO-')
    assert doc.simulado and not doc.aceptacion_sunat and not doc.confiable_sunat
    assert doc.estado=='CDR_SINTETICA_NO_OFICIAL' and doc.codigo_observado=='0'
    assert 'contenido=' not in repr(doc)


@pytest.mark.parametrize('field,value',[('tenant_id',99),('empresa_id',99),('guia_id',99),
                                       ('ruc','20999999991'),('serie','T999'),('correlativo',99)])
def test_foreign_cdr_identity_refused(stored,field,value):
    stored[field]=value
    with pytest.raises(ErrorConector,match='AMBITO'):
        documento_cdr(IDN,stored,ticket_consultado=stored['ticket'])


def test_response_ticket_context_is_immutable(stored):
    with pytest.raises(ErrorConector,match='TICKET'):
        documento_cdr(IDN,stored,ticket_consultado=str(uuid.uuid4()))
    stored['recibo']['ticket']=str(uuid.uuid4())
    with pytest.raises(ErrorConector,match='TICKET'):
        documento_cdr(IDN,stored,ticket_consultado=stored['ticket'])


@pytest.mark.parametrize('field',['hash_cdr','cdr_sha256'])
def test_both_persisted_and_receipt_hashes_must_match(stored,field):
    if field=='hash_cdr':stored[field]='0'*64
    else:stored['recibo'][field]='0'*64
    with pytest.raises(ErrorConector,match='INTEGRIDAD'):
        documento_cdr(IDN,stored,ticket_consultado=stored['ticket'])


def test_official_profile_cannot_be_claimed_from_synthetic_row(stored):
    stored['simulado']=False
    with pytest.raises(ErrorConector,match='OFICIAL_NO_REGISTRADO'):
        documento_cdr(IDN,stored,ticket_consultado=stored['ticket'])


def test_nonzero_code_requires_confirmed_profile_not_a_numeric_range(sunat_pki):
    result=verificar_cdr(cdr(sunat_pki,code='9999'),IDN,anclas_pem=(sunat_pki['ca'],))
    assert not result.confiable and result.motivo=='CODIGO_CDR_NO_CONFIRMADO'


def test_cdr_of_different_document_type_is_not_trusted(sunat_pki):
    result=verificar_cdr(cdr(sunat_pki,doctype='01'),IDN,anclas_pem=(sunat_pki['ca'],))
    assert not result.confiable and result.motivo=='TIPO_DOCUMENTO_CDR_DISCORDANTE'
