"""Negative controls raise before any external DNS, syscall or child process is issued."""
import _socket
import asyncio
import ctypes
import http.client
import socket
import subprocess
import sys
from contextlib import closing
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

import psycopg
import pytest

from kardex_test_network import SalidaDenegada, exigir_destino, permitir_tcp_local, rechazos


@pytest.mark.parametrize('host,port', [('api-seguridad.sunat.gob.pe',443), ('api-cpe.sunat.gob.pe',443),
                                    ('203.0.113.8',443), ('::ffff:203.0.113.8',443), ('localhost',8080),
                                    ('127.0.0.1',5432), ('127.0.0.1',55460), ('127.0.0.1',12345)])
def test_unregistered_destination_denied_without_resolution(host, port):
    with pytest.raises(SalidaDenegada): exigir_destino(host, port)


def test_dns_denied_before_resolution():
    with pytest.raises(SalidaDenegada): socket.getaddrinfo('api-cpe.sunat.gob.pe',443)
    with pytest.raises(SalidaDenegada): socket.gethostbyname('api-cpe.sunat.gob.pe')


@pytest.mark.parametrize('method', ['connect','connect_ex'])
def test_native_python_socket_entrypoints_are_audited(method):
    # _socket bypasses a monkeypatch of socket.socket; the audit hook still runs before connect.
    with closing(_socket.socket()) as s:
        with pytest.raises(SalidaDenegada): getattr(s,method)(('203.0.113.8',443))


def test_udp_denied_before_send():
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        with pytest.raises(SalidaDenegada): s.sendto(b'not sent',('203.0.113.8',53))


def test_another_http_client_and_external_proxy_denied(monkeypatch):
    with pytest.raises(SalidaDenegada):
        http.client.HTTPConnection('203.0.113.8',8080).request('GET','/')
    opener=build_opener(ProxyHandler({'https':'http://203.0.113.8:8080'}))
    with pytest.raises(URLError) as error: opener.open('https://api-cpe.sunat.gob.pe/',timeout=.1)
    assert isinstance(error.value.reason,SalidaDenegada)
    monkeypatch.setenv('HTTPS_PROXY','http://203.0.113.8:8080')
    count=sum(rechazos.values())
    # A separately constructed urllib opener discovers the proxy from the environment.
    with pytest.raises(URLError) as error:
        build_opener().open('https://api-cpe.sunat.gob.pe/',timeout=.1)
    assert isinstance(error.value.reason,SalidaDenegada)
    assert sum(rechazos.values())>count


def test_local_proxy_is_not_implicitly_allowed():
    with pytest.raises(SalidaDenegada):
        http.client.HTTPConnection('127.0.0.1',12345).request('GET','http://api-cpe.sunat.gob.pe/')


def test_libpq_c_client_is_denied_before_native_connect():
    with pytest.raises(SalidaDenegada):
        psycopg.connect('host=api-cpe.sunat.gob.pe port=443 dbname=unused connect_timeout=1')
    with pytest.raises(SalidaDenegada): psycopg.connect('service=unreviewed')


@pytest.mark.parametrize('command', [['curl','https://api-cpe.sunat.gob.pe/'],
                                   [sys.executable,'-c','import socket'],
                                   ['powershell','-Command','Invoke-WebRequest https://api-cpe.sunat.gob.pe']])
def test_child_http_tools_and_unguarded_python_cannot_start(command):
    with pytest.raises(SalidaDenegada): subprocess.run(command,check=False,capture_output=True)


def test_ad_hoc_native_socket_library_cannot_be_loaded():
    with pytest.raises(SalidaDenegada): ctypes.CDLL('ws2_32.dll' if sys.platform=='win32' else 'libc.so.6')


def test_explicit_local_capability_is_scoped_and_revoked():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen()
        port=listener.getsockname()[1]
        with permitir_tcp_local('127.0.0.1',port):
            with socket.create_connection(('127.0.0.1',port),timeout=1):
                connection,_=listener.accept();connection.close()
        with pytest.raises(SalidaDenegada): socket.create_connection(('127.0.0.1',port),timeout=1)
    assert sum(rechazos.values())>0
