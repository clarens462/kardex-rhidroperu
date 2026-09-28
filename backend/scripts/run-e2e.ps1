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
