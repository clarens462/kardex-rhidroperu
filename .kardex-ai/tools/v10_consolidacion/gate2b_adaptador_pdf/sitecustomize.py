"""Adaptador SOLO de datos de prueba (Gate 2B, modo pdf-completo de gate2b_bateria_v10.py). Los PDF sintéticos de la suite histórica
'externa' no tienen la marca final %%EOF y el Gate 2B exige un PDF íntegro; aquí se completa esa marca en el cuerpo multipart dirigido a
/api/gre-externas/{id}/evidencia|verificar. No cambia rutas, permisos, respuestas ni aserciones."""
import re
import urllib.request

_original = urllib.request.urlopen
_RUTA = re.compile(r'/api/gre-externas/[0-9]+/(evidencia|verificar)$')
_CABECERA = b'Content-Type: application/pdf\r\n\r\n'


def _completar(req, *a, **k):
    if isinstance(req, urllib.request.Request) and req.data and _RUTA.search(req.full_url):
        i = req.data.find(_CABECERA)
        if i >= 0:
            j = req.data.find(b'\r\n--', i + len(_CABECERA)); cuerpo = req.data[i + len(_CABECERA):j]
            if cuerpo.startswith(b'%PDF-') and b'%%EOF' not in cuerpo:
                req.data = req.data[:j] + b'\n%%EOF\n' + req.data[j:]
    return _original(req, *a, **k)


urllib.request.urlopen = _completar
