"""Local certificate-policy regressions; no transport, secrets or database."""
from datetime import timedelta

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.x509.oid import NameOID

from app.services.gre5e.cdr_real import verificar_cdr
from test_gre_sunat_real import NOW, IDN, ca, cdr, issue, key, kpem, pem, sunat_pki


def certificate(subject, issuer, public_key, signing_key, *, is_ca=None, cert_sign=False, digital=True):
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
               .public_key(public_key).serial_number(x509.random_serial_number())
               .not_valid_before(NOW - timedelta(days=1)).not_valid_after(NOW + timedelta(days=1)))
    if is_ca is not None:
        builder = builder.add_extension(x509.BasicConstraints(ca=is_ca, path_length=None), critical=True)
    builder = builder.add_extension(x509.KeyUsage(
        digital_signature=digital, content_commitment=False, key_encipherment=False,
        data_encipherment=False, key_agreement=False, key_cert_sign=cert_sign,
        crl_sign=False, encipher_only=None, decipher_only=None), critical=True)
    return builder.sign(signing_key, hashes.SHA256())


@pytest.mark.parametrize('is_ca,cert_sign', [(False, True), (None, True), (True, False)])
def test_cdr_issuer_must_be_authorized_to_sign_certificates(is_ca, cert_sign):
    issuer_key = key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'SYNTHETIC INVALID ISSUER')])
    issuer = certificate(name, name, issuer_key.public_key(), issuer_key,
                         is_ca=is_ca, cert_sign=cert_sign)
    signer_key, signer = issue(issuer_key, issuer, x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, 'SYNTHETIC CDR SIGNER')]))
    data = cdr(dict(key=kpem(signer_key), cert=pem(signer)))
    result = verificar_cdr(data, IDN, anclas_pem=(pem(issuer),))
    assert not result.confiable and result.estado == 'NO_VERIFICADA'


@pytest.mark.parametrize('is_ca,digital', [(True, True), (False, False)])
def test_cdr_signer_must_be_an_end_entity_allowed_to_sign(is_ca, digital):
    issuer_key, issuer = ca('SYNTHETIC VALID ISSUER')
    signer_key = key()
    signer = certificate(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'SYNTHETIC SIGNER')]),
                         issuer.subject, signer_key.public_key(), issuer_key,
                         is_ca=is_ca, digital=digital)
    result = verificar_cdr(cdr(dict(key=kpem(signer_key), cert=pem(signer))), IDN,
                           anclas_pem=(pem(issuer),))
    assert not result.confiable and result.estado == 'NO_VERIFICADA'


def test_malformed_anchor_fails_closed_without_crashing(sunat_pki):
    result = verificar_cdr(cdr(sunat_pki), IDN, anclas_pem=(b'invalid PEM',))
    assert not result.confiable and result.estado == 'NO_VERIFICADA'
