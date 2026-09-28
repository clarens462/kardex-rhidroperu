$ErrorActionPreference = 'Stop'
$Root = (Get-Location).Path
if (-not (Test-Path (Join-Path $Root 'app'))) { throw 'Ejecuta este script desde C:\Proyectos\kardex-rhidroperu\backend' }
$testsDir = Join-Path $Root 'tests\e2e'
$scriptsDir = Join-Path $Root 'scripts'
New-Item -ItemType Directory -Force -Path $testsDir | Out-Null
New-Item -ItemType Directory -Force -Path $scriptsDir | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)
$runner = @'
#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$BaseUrl = "http://localhost:8000"
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    throw "No existe el Python del entorno virtual: $Python"
}

function Get-PasswordEnv {
    param(
        [Parameter(Mandatory=$true)]
        [string]$Name,

        [Parameter(Mandatory=$true)]
        [string]$Prompt
    )

    $current = [Environment]::GetEnvironmentVariable($Name)

    if ($current) {
        return $current
    }

    $secure = Read-Host $Prompt -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)

    try {
        $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
        [Environment]::SetEnvironmentVariable($Name, $plain, "Process")
        return $plain
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

Write-Host ""
Write-Host "============================================================"
Write-Host " RHIDROPERU - E2E REGRESSION SUITE"
Write-Host "============================================================"
Write-Host ""
Write-Host "Backend : $BaseUrl"
Write-Host "Python  : $Python"
Write-Host ""

$env:E2E_BASE_URL = $BaseUrl

if (-not $env:E2E_ADMIN_USER) {
    $env:E2E_ADMIN_USER = "admin"
}

if (-not $env:E2E_ADMIN_PASSWORD) {
    [void](Get-PasswordEnv -Name "E2E_ADMIN_PASSWORD" -Prompt "Password ADMIN")
}

if (-not $env:E2E_CONSULTA_USER) {
    $env:E2E_CONSULTA_USER = "e2e_consulta_20260927"
}

if (-not $env:E2E_CONSULTA_PASSWORD) {
    [void](Get-PasswordEnv -Name "E2E_CONSULTA_PASSWORD" -Prompt "Password CONSULTA")
}

if (-not $env:E2E_PROVIDER_USER) {
    $env:E2E_PROVIDER_USER = "alfaco_test"
}

if (-not $env:E2E_PROVIDER_PASSWORD) {
    [void](Get-PasswordEnv -Name "E2E_PROVIDER_PASSWORD" -Prompt "Password PROVEEDOR")
}

$defaults = @{
    E2E_WORKER_ID          = "217"
    E2E_OC_ID              = "12"
    E2E_COTIZACION_ID      = "24"
    E2E_PAGO8_ID           = "8"
    E2E_PAGO9_ID           = "9"
    E2E_COMPRA8_ID         = "6318"
    E2E_COMPRA9_ID         = "6297"
    E2E_EPP_DUPLICADO_ID   = "2"
    E2E_EPP_CASCO_ID       = "20"
    E2E_EPP_STOCK_CERO_ID  = "46"
    E2E_PRODUCTO_BAR_ID    = "340"
    E2E_PRODUCTO_GUA_ID    = "372"
    E2E_EXPECT_BAR_STOCK   = "7.0000"
    E2E_EXPECT_GUA_STOCK   = "0.0000"
}

foreach ($key in $defaults.Keys) {
    if (-not [Environment]::GetEnvironmentVariable($key)) {
        [Environment]::SetEnvironmentVariable($key, $defaults[$key], "Process")
    }
}

Write-Host "===== COMPROBANDO PYTEST ====="

& $Python -m pytest --version 2>$null

if ($LASTEXITCODE -ne 0) {
    Write-Host "Pytest no esta instalado. Instalando dependencia de pruebas..."
    & $Python -m pip install pytest

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo instalar pytest."
    }
}

& $Python -m pytest `
    -q `
    tests\e2e\test_regression.py `
    --tb=short `
    -rA

$exitCode = $LASTEXITCODE

Write-Host ""
Write-Host "============================================================"

if ($exitCode -eq 0) {
    Write-Host " E2E REGRESSION: OK"
}
else {
    Write-Host " E2E REGRESSION: FALLIDO"
}

Write-Host "============================================================"

exit $exitCode

'@
$test = @'
import json
import os
import uuid
from dataclasses import dataclass
from urllib import error, parse, request


@dataclass
class ApiResponse:
    status: int
    data: object
    raw: str


class ApiClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        body: object | None = None,
        query: dict | None = None,
        headers: dict | None = None,
        raw_body: bytes | None = None,
        content_type: str | None = None,
    ) -> ApiResponse:
        url = self.base_url + path

        if query:
            url += "?" + parse.urlencode(query)

        request_headers = {
            "Accept": "application/json",
        }

        if token:
            request_headers["Authorization"] = f"Bearer {token}"

        if headers:
            request_headers.update(headers)

        payload = raw_body

        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            request_headers["Content-Type"] = "application/json"

        if content_type:
            request_headers["Content-Type"] = content_type

        req = request.Request(
            url=url,
            data=payload,
            headers=request_headers,
            method=method.upper(),
        )

        try:
            with request.urlopen(req, timeout=20) as response:
                raw = response.read().decode("utf-8", errors="replace")
                return ApiResponse(
                    status=response.status,
                    data=_parse_json(raw),
                    raw=raw,
                )

        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")

            return ApiResponse(
                status=exc.code,
                data=_parse_json(raw),
                raw=raw,
            )

        except error.URLError as exc:
            raise AssertionError(
                f"No se pudo conectar con {url}: {exc}"
            ) from exc


def _parse_json(raw: str):
    if not raw:
        return None

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def multipart(fields: dict[str, str], files: dict[str, tuple[str, bytes, str]]):
    boundary = "----RHIDROPERU-E2E-" + uuid.uuid4().hex
    chunks: list[bytes] = []

    for name, value in fields.items():
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            (
                f'Content-Disposition: form-data; '
                f'name="{name}"\r\n\r\n'
            ).encode(),
            str(value).encode(),
            b"\r\n",
        ])

    for name, (filename, content, mime) in files.items():
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            (
                f'Content-Disposition: form-data; '
                f'name="{name}"; filename="{filename}"\r\n'
            ).encode(),
            f"Content-Type: {mime}\r\n\r\n".encode(),
            content,
            b"\r\n",
        ])

    chunks.append(f"--{boundary}--\r\n".encode())

    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def login(client: ApiClient, username: str, password: str) -> str:
    response = client.request(
        "POST",
        "/api/auth/login",
        body={"username": username, "password": password},
    )

    assert response.status == 200, (
        f"Login {username} fallo: {response.status} {response.raw}"
    )

    token = response.data.get("access_token")
    assert token, f"Login {username} no devolvio access_token."

    return token


def env_int(name: str) -> int:
    return int(os.environ[name])


def env_decimal(name: str) -> float:
    return float(os.environ[name])


BASE_URL = os.getenv("E2E_BASE_URL", "http://localhost:8000")
client = ApiClient(BASE_URL)

WORKER_ID = env_int("E2E_WORKER_ID")
OC_ID = env_int("E2E_OC_ID")
COTIZACION_ID = env_int("E2E_COTIZACION_ID")
PAGO8_ID = env_int("E2E_PAGO8_ID")
PAGO9_ID = env_int("E2E_PAGO9_ID")
COMPRA8_ID = env_int("E2E_COMPRA8_ID")
COMPRA9_ID = env_int("E2E_COMPRA9_ID")
EPP_DUPLICADO_ID = env_int("E2E_EPP_DUPLICADO_ID")
EPP_CASCO_ID = env_int("E2E_EPP_CASCO_ID")
EPP_STOCK_CERO_ID = env_int("E2E_EPP_STOCK_CERO_ID")
PRODUCTO_BAR_ID = env_int("E2E_PRODUCTO_BAR_ID")
PRODUCTO_GUA_ID = env_int("E2E_PRODUCTO_GUA_ID")
EXPECTED_BAR_STOCK = env_decimal("E2E_EXPECT_BAR_STOCK")
EXPECTED_GUA_STOCK = env_decimal("E2E_EXPECT_GUA_STOCK")


def admin_token() -> str:
    return login(
        client,
        os.environ["E2E_ADMIN_USER"],
        os.environ["E2E_ADMIN_PASSWORD"],
    )


def consulta_token() -> str:
    return login(
        client,
        os.environ["E2E_CONSULTA_USER"],
        os.environ["E2E_CONSULTA_PASSWORD"],
    )


def provider_token() -> str:
    return login(
        client,
        os.environ["E2E_PROVIDER_USER"],
        os.environ["E2E_PROVIDER_PASSWORD"],
    )


def epp_payload(*, producto_epp_id: int, motivo: str, fecha: str, justificacion: str | None = None):
    detalle = {
        "producto_epp_id": producto_epp_id,
        "cantidad": 1,
        "motivo_entrega": motivo,
    }

    if justificacion is not None:
        detalle["justificacion"] = justificacion

    return {
        "tipo_documento": "FICHA_EPP",
        "trabajador_id": WORKER_ID,
        "fecha": fecha,
        "detalles": [detalle],
        "observacion": "E2E regression automatizado.",
    }


def stock(producto_id: int, token: str, almacen: str):
    response = client.request(
        "GET",
        f"/api/stock/{producto_id}",
        token=token,
        query={"almacen": almacen},
    )

    assert response.status == 200, (
        f"Stock {producto_id} fallo: {response.status} {response.raw}"
    )

    return response.data


def historial(token: str):
    response = client.request(
        "GET",
        f"/api/epp/trabajadores/{WORKER_ID}/historial",
        token=token,
    )

    assert response.status == 200, (
        f"Historial EPP fallo: {response.status} {response.raw}"
    )

    return response.data


def test_01_api_health():
    response = client.request("GET", "/api/estado")

    assert response.status == 200
    assert response.data["estado"] == "ok"
    assert response.data["base_datos"] == "conectada"


def test_02_login_roles():
    assert admin_token()
    assert consulta_token()
    assert provider_token()


def test_03_consulta_lee_stock():
    token = consulta_token()

    data = stock(PRODUCTO_BAR_ID, token, "HSE-EPP")

    assert data["codigo"] == "RHP-BAR-001"
    assert float(data["cantidad"]) == EXPECTED_BAR_STOCK
    assert float(data["disponible"]) == EXPECTED_BAR_STOCK


def test_04_epp_historial_actual():
    token = admin_token()

    data = historial(token)

    assert data["trabajador_id"] == WORKER_ID
    assert int(data["total_entregas"]) >= 5
    assert int(data["total_detalles"]) >= 9


def test_05_consulta_no_puede_entregar():
    token = consulta_token()
    admin = admin_token()

    before_history = historial(admin)
    before_stock = stock(PRODUCTO_BAR_ID, admin, "HSE-EPP")

    response = client.request(
        "POST",
        "/api/epp/entregas",
        token=token,
        body=epp_payload(
            producto_epp_id=EPP_DUPLICADO_ID,
            motivo="REPOSICION_ANTICIPADA",
            fecha="2026-09-27",
            justificacion="E2E authorization regression.",
        ),
    )

    after_history = historial(admin)
    after_stock = stock(PRODUCTO_BAR_ID, admin, "HSE-EPP")

    assert response.status == 403
    assert before_history["total_entregas"] == after_history["total_entregas"]
    assert before_history["total_detalles"] == after_history["total_detalles"]
    assert before_stock["cantidad"] == after_stock["cantidad"]


def test_06_duplicidad_dotacion_inicial():
    token = admin_token()

    before = historial(token)

    response = client.request(
        "POST",
        "/api/epp/entregas",
        token=token,
        body=epp_payload(
            producto_epp_id=EPP_DUPLICADO_ID,
            motivo="DOTACION_INICIAL",
            fecha="2026-09-27",
        ),
    )

    after = historial(token)

    assert response.status == 409
    assert "DOTACION_INICIAL" in response.data.get("detail", "")
    assert before["total_entregas"] == after["total_entregas"]
    assert before["total_detalles"] == after["total_detalles"]


def test_07_reposicion_anticipada_sin_justificacion():
    token = admin_token()

    before = historial(token)

    response = client.request(
        "POST",
        "/api/epp/entregas",
        token=token,
        body=epp_payload(
            producto_epp_id=EPP_CASCO_ID,
            motivo="REPOSICION_ANTICIPADA",
            fecha="2026-09-27",
        ),
    )

    after = historial(token)

    assert response.status == 400
    assert "justificacion" in response.data.get("detail", "").lower()
    assert before["total_entregas"] == after["total_entregas"]
    assert before["total_detalles"] == after["total_detalles"]


def test_08_reposicion_programada_antes_vencimiento():
    token = admin_token()

    before = historial(token)

    response = client.request(
        "POST",
        "/api/epp/entregas",
        token=token,
        body=epp_payload(
            producto_epp_id=EPP_CASCO_ID,
            motivo="REPOSICION_PROGRAMADA",
            fecha="2026-09-27",
        ),
    )

    after = historial(token)

    assert response.status == 409
    assert "todavia no ha vencido" in response.data.get("detail", "").lower()
    assert before["total_entregas"] == after["total_entregas"]
    assert before["total_detalles"] == after["total_detalles"]


def test_09_fecha_futura_bloqueada():
    token = admin_token()

    before = historial(token)
    before_stock = stock(PRODUCTO_BAR_ID, token, "HSE-EPP")

    response = client.request(
        "POST",
        "/api/epp/entregas",
        token=token,
        body=epp_payload(
            producto_epp_id=EPP_DUPLICADO_ID,
            motivo="REPOSICION_ANTICIPADA",
            fecha="2099-01-01",
            justificacion="E2E future-date regression.",
        ),
    )

    after = historial(token)
    after_stock = stock(PRODUCTO_BAR_ID, token, "HSE-EPP")

    assert response.status == 400
    assert "fecha de entrega no puede ser futura" in response.data.get("detail", "").lower()
    assert before["total_entregas"] == after["total_entregas"]
    assert before["total_detalles"] == after["total_detalles"]
    assert before_stock["cantidad"] == after_stock["cantidad"]


def test_10_stock_insuficiente_epp():
    token = admin_token()

    before = stock(PRODUCTO_GUA_ID, token, "HSE-EPP")

    response = client.request(
        "POST",
        "/api/epp/entregas",
        token=token,
        body=epp_payload(
            producto_epp_id=EPP_STOCK_CERO_ID,
            motivo="REPOSICION_ANTICIPADA",
            fecha="2026-09-27",
            justificacion="E2E - prueba de stock insuficiente.",
        ),
    )

    after = stock(PRODUCTO_GUA_ID, token, "HSE-EPP")

    assert response.status == 409
    assert "stock insuficiente" in response.data.get("detail", "").lower()
    assert before["cantidad"] == after["cantidad"]


def test_11_auditoria_epp():
    token = admin_token()

    response = client.request(
        "GET",
        "/api/auditoria",
        token=token,
        query={"buscar": "EPP", "limite": 100},
    )

    assert response.status == 200

    entregas = [
        item for item in response.data["items"]
        if item.get("accion") == "REGISTRAR_ENTREGA_EPP"
    ]

    assert len(entregas) >= 5


def test_12_oc_12_integridad_financiera():
    token = admin_token()

    response = client.request(
        "GET",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
    )

    assert response.status == 200

    data = response.data

    assert float(data["total_oc"]) == 295.0
    assert float(data["importe_pagado"]) == 295.0
    assert float(data["saldo_pendiente"]) == 0.0
    assert data["estado_pago"] == "PAGADA"
    assert int(data["cantidad_pagos"]) == 2

    pagos = {int(item["id"]): item for item in data["pagos"]}

    assert float(pagos[PAGO8_ID]["monto"]) == 118.0
    assert float(pagos[PAGO9_ID]["monto"]) == 177.0
    assert int(pagos[PAGO8_ID]["compra_movimiento_id"]) == COMPRA8_ID
    assert int(pagos[PAGO9_ID]["compra_movimiento_id"]) == COMPRA9_ID


def test_13_oc_12_detalle():
    token = admin_token()

    response = client.request(
        "GET",
        f"/api/ordenes-compra/{OC_ID}",
        token=token,
    )

    assert response.status == 200

    data = response.data

    assert data["id"] == OC_ID
    assert data["cotizacion_id"] == COTIZACION_ID
    assert data["estado"] == "ACEPTADA_PROVEEDOR"
    assert float(data["subtotal"]) == 250.0
    assert float(data["igv_monto"]) == 45.0
    assert float(data["total"]) == 295.0

    detalles = data["detalles"]

    assert len(detalles) == 1
    assert float(detalles[0]["cantidad_ordenada"]) == 10.0
    assert float(detalles[0]["precio_unitario"]) == 25.0
    assert float(detalles[0]["subtotal"]) == 250.0


def test_14_auditoria_pagos():
    token = admin_token()

    response = client.request(
        "GET",
        "/api/auditoria",
        token=token,
        query={"entidad": "MOVIMIENTO_FINANCIERO", "limite": 100},
    )

    assert response.status == 200

    pagos = [
        item
        for item in response.data["items"]
        if item.get("accion") == "REGISTRAR_PAGO_ORDEN_COMPRA"
        and int(item.get("entidad_id", -1)) in {PAGO8_ID, PAGO9_ID}
    ]

    assert len(pagos) == 2


def _payment_multipart():
    return multipart(
        fields={
            "fecha": "2026-09-27",
            "medio_pago": "TRANSFERENCIA",
            "numero_operacion": "E2E-REGRESSION-NO-USE",
            "numero_documento": "E2E-REGRESSION-NO-USE",
            "observacion": "E2E regression de autorizacion.",
            "detalles_json": json.dumps([
                {"cotizacion_detalle_id": 30, "cantidad": 1}
            ]),
        },
        files={
            "archivo": (
                "e2e.txt",
                b"E2E regression",
                "text/plain",
            ),
        },
    )


def test_15_consulta_no_puede_pagar():
    token = consulta_token()

    body, content_type = _payment_multipart()

    response = client.request(
        "POST",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
        raw_body=body,
        content_type=content_type,
    )

    assert response.status == 403


def test_16_proveedor_no_puede_pagar():
    token = provider_token()

    body, content_type = _payment_multipart()

    response = client.request(
        "POST",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
        raw_body=body,
        content_type=content_type,
    )

    assert response.status == 403


def test_17_pago_oc_ya_pagada_bloqueado():
    token = admin_token()

    before = client.request(
        "GET",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
    )

    body, content_type = _payment_multipart()

    response = client.request(
        "POST",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
        raw_body=body,
        content_type=content_type,
    )

    after = client.request(
        "GET",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
    )

    assert response.status == 409
    assert "totalmente pagada" in response.data.get("detail", "").lower()
    assert before.data["cantidad_pagos"] == after.data["cantidad_pagos"]
    assert before.data["importe_pagado"] == after.data["importe_pagado"]
    assert before.data["saldo_pendiente"] == after.data["saldo_pendiente"]


def test_18_pago_legacy_bloqueado_por_oc():
    token = admin_token()

    before = client.request(
        "GET",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
    )

    body, content_type = multipart(
        fields={
            "fecha": "2026-09-27",
            "medio_pago": "TRANSFERENCIA",
            "numero_operacion": "E2E-LEGACY-REGRESSION",
            "numero_documento": "E2E-LEGACY-REGRESSION",
            "observacion": "E2E legacy regression.",
            "detalles_json": json.dumps([
                {"cotizacion_detalle_id": 30, "cantidad": 1}
            ]),
        },
        files={
            "archivo": (
                "e2e.txt",
                b"E2E regression",
                "text/plain",
            ),
        },
    )

    response = client.request(
        "POST",
        f"/api/cotizaciones/{COTIZACION_ID}/pago",
        token=token,
        raw_body=body,
        content_type=content_type,
    )

    after = client.request(
        "GET",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
    )

    assert response.status == 409
    assert "ya tiene una orden de compra" in response.data.get("detail", "").lower()
    assert before.data["cantidad_pagos"] == after.data["cantidad_pagos"]
    assert before.data["importe_pagado"] == after.data["importe_pagado"]


def test_19_compra_desde_pago_9_duplicada_bloqueada():
    token = admin_token()

    response = client.request(
        "POST",
        f"/api/compras/desde-pago/{PAGO9_ID}",
        token=token,
        body={
            "tipo_documento": "FACTURA",
            "fecha": "2026-09-27",
            "observacion": "E2E regression duplicado.",
            "documento_pendiente": False,
            "numero_documento": "E2E-REGRESSION-" + uuid.uuid4().hex[:10],
        },
    )

    assert response.status == 409
    assert "vinculado a una compra" in response.data.get("detail", "").lower()


def test_20_integridad_compra_desde_pago_8():
    token = admin_token()

    stock_data = stock(1, token, "ALM-001")

    assert float(stock_data["cantidad"]) >= 676.0

    auditoria = client.request(
        "GET",
        "/api/auditoria",
        token=token,
        query={"entidad": "MOVIMIENTO", "limite": 100},
    )

    assert auditoria.status == 200

    compra8 = [
        item
        for item in auditoria.data["items"]
        if int(item.get("entidad_id", -1)) == COMPRA8_ID
    ]

    acciones = {item.get("accion") for item in compra8}

    assert "REGISTRAR_COMPRA" in acciones
    assert "VINCULAR_COMPRA_PAGO_OC" in acciones


def test_21_resumen_integridad_global():
    token = admin_token()

    pagos = client.request(
        "GET",
        f"/api/ordenes-compra/{OC_ID}/pagos",
        token=token,
    )

    assert pagos.status == 200

    data = pagos.data

    assert float(data["total_oc"]) == 295.0
    assert float(data["importe_pagado"]) == 295.0
    assert float(data["saldo_pendiente"]) == 0.0
    assert data["estado_pago"] == "PAGADA"

    bar = stock(PRODUCTO_BAR_ID, token, "HSE-EPP")
    gua = stock(PRODUCTO_GUA_ID, token, "HSE-EPP")

    assert float(bar["cantidad"]) == EXPECTED_BAR_STOCK
    assert float(gua["cantidad"]) == EXPECTED_GUA_STOCK

'@
$pytest = @'
[pytest]
testpaths = tests
addopts = --strict-markers
markers =
    regression: E2E regression tests against the running API

'@
[System.IO.File]::WriteAllText((Join-Path $scriptsDir 'run-e2e.ps1'), $runner, $utf8)
[System.IO.File]::WriteAllText((Join-Path $testsDir 'test_regression.py'), $test, $utf8)
[System.IO.File]::WriteAllText((Join-Path $Root 'pytest.ini'), $pytest, $utf8)
Set-Content -Path (Join-Path $testsDir '__init__.py') -Value '' -Encoding utf8
Write-Host ''
Write-Host '===== SUITE E2E INSTALADA ====='
Write-Host ('Tests : ' + (Join-Path $testsDir 'test_regression.py'))
Write-Host ('Runner: ' + (Join-Path $scriptsDir 'run-e2e.ps1'))
Write-Host ('Config: ' + (Join-Path $Root 'pytest.ini'))
Write-Host ''
Write-Host 'Siguiente comando:'
Write-Host '.\scripts\run-e2e.ps1'
