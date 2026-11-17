"""Unit: a natural person's certificate (RUC 10 + DNI) can sign; any other identity stays refused."""
import pytest
from app.services.gre_firma import vinculado_al_ruc

RUC_PN = '10710792157'      # persona natural: 10 + DNI 71079215 + dígito verificador
RUC_PJ = '20000000001'


@pytest.mark.parametrize('serial', [RUC_PN, 'RUC 10710792157', 'RUC:10710792157', 'DNI 71079215', 'PNOPE-71079215', 'IDCPE-71079215'])
def test_persona_natural_aceptada(serial):
    assert vinculado_al_ruc(serial, RUC_PN)


@pytest.mark.parametrize('serial', ['DNI 71079216', 'DNI 7107921', 'DNI 710792150', '71079215 10710792157', 'RUC 107107921570', 'RUC 0710792157', '', None, 71079215])
def test_persona_natural_rechazada(serial):
    assert not vinculado_al_ruc(serial, RUC_PN)


@pytest.mark.parametrize('serial,esperado', [(RUC_PJ, True), ('RUC 20000000001', True), ('DNI 00000000', False), ('DNI 00000001', False)])
def test_persona_juridica_sin_dni(serial, esperado):
    assert vinculado_al_ruc(serial, RUC_PJ) is esperado
