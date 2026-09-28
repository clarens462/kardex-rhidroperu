[CmdletBinding()]
param(
    [switch]$NoSourceCopy,
    [switch]$NoOpenApi
)

$ErrorActionPreference = "Continue"
Set-StrictMode -Version Latest

function Write-Section {
    param([string]$Title, [string]$Path)
    Add-Content -Path $Path -Value ""
    Add-Content -Path $Path -Value ("=" * 78)
    Add-Content -Path $Path -Value $Title
    Add-Content -Path $Path -Value ("=" * 78)
}

function Invoke-Capture {
    param(
        [scriptblock]$Command,
        [string]$OutputFile,
        [string]$Title
    )
    Write-Section -Title $Title -Path $OutputFile
    try {
        $result = & $Command 2>&1 | Out-String -Width 240
        Add-Content -Path $OutputFile -Value $result
    }
    catch {
        Add-Content -Path $OutputFile -Value ("ERROR: " + $_.Exception.Message)
    }
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent $ScriptDir
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$AiDir = Join-Path $Root ".ai"
$Snapshot = Join-Path $AiDir "snapshot"
$ProjectCopy = Join-Path $Snapshot "project"
$ZipPath = Join-Path $AiDir "CONTEXTO_KARDEX.zip"

Write-Host ""
Write-Host "============================================================"
Write-Host " KARDEX - GENERADOR DE CONTEXTO TECNICO"
Write-Host "============================================================"
Write-Host "Root: $Root"
Write-Host ""

if (-not (Test-Path $AiDir)) {
    New-Item -ItemType Directory -Path $AiDir -Force | Out-Null
}

if (Test-Path $Snapshot) {
    Remove-Item $Snapshot -Recurse -Force
}

New-Item -ItemType Directory -Path $Snapshot -Force | Out-Null
New-Item -ItemType Directory -Path $ProjectCopy -Force | Out-Null

# Evitar que los snapshots técnicos aparezcan como archivos pendientes en Git.
$GitIgnore = Join-Path $Root ".gitignore"
if (-not (Test-Path $GitIgnore)) {
    New-Item -ItemType File -Path $GitIgnore -Force | Out-Null
}
$GitIgnoreLines = @(Get-Content $GitIgnore -ErrorAction SilentlyContinue)
if (-not ($GitIgnoreLines | Where-Object { $_.Trim() -eq ".ai/" })) {
    Add-Content -Path $GitIgnore -Value "`n.ai/" -Encoding UTF8
}

# ---------------------------------------------------------------------------
# 1. Reglas de exclusión
# ---------------------------------------------------------------------------

$ExcludedDirs = @(
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".next",
    "dist",
    "build",
    "coverage",
    ".coverage",
    ".idea"
)

$ExcludedExactFiles = @(
    ".env",
    ".env.local",
    ".env.development",
    ".env.production",
    ".env.test",
    "id_rsa",
    "id_ed25519"
)

$ExcludedNamePatterns = @(
    "*secret*",
    "*credential*",
    "*password*",
    "*private_key*",
    "*.pem",
    "*.pfx",
    "*.p12",
    "*.key",
    "*.crt",
    "*.cer",
    "*.sqlite",
    "*.sqlite3",
    "*.db",
    "*.bak",
    "*.dump"
)

$AllowedExtensions = @(
    ".py", ".pyi",
    ".js", ".jsx", ".ts", ".tsx",
    ".json",
    ".toml", ".ini", ".cfg",
    ".yaml", ".yml",
    ".md", ".txt",
    ".sql",
    ".html", ".css", ".scss",
    ".ps1",
    ".xml",
    ".csv"
)

$AllowedExtensionless = @(
    "Dockerfile",
    "Procfile",
    "Makefile"
)

function Test-IsExcluded {
    param([System.IO.FileInfo]$File)

    $relative = $File.FullName.Substring($Root.Length).TrimStart("\", "/")
    $parts = $relative -split "[\\/]+"

    foreach ($part in $parts) {
        if ($ExcludedDirs -contains $part) {
            return $true
        }
    }

    if ($ExcludedExactFiles -contains $File.Name) {
        return $true
    }

    if ($File.Name -match '^\.env(\.|$)') {
        return $true
    }

    foreach ($pattern in $ExcludedNamePatterns) {
        if ($File.Name -like $pattern) {
            return $true
        }
    }

    return $false
}

function Test-IsSourceFile {
    param([System.IO.FileInfo]$File)

    if (Test-IsExcluded $File) {
        return $false
    }

    if ($AllowedExtensionless -contains $File.Name) {
        return $true
    }

    return ($AllowedExtensions -contains $File.Extension.ToLowerInvariant())
}

# ---------------------------------------------------------------------------
# 2. Árbol del proyecto
# ---------------------------------------------------------------------------

$TreeFile = Join-Path $Snapshot "TREE.txt"
"ROOT: $Root" | Set-Content $TreeFile -Encoding UTF8
"" | Add-Content $TreeFile

Get-ChildItem -Path $Root -Recurse -File -Force -ErrorAction SilentlyContinue |
    Where-Object { -not (Test-IsExcluded $_) } |
    ForEach-Object {
        $_.FullName.Substring($Root.Length).TrimStart("\", "/")
    } |
    Sort-Object |
    Add-Content -Path $TreeFile -Encoding UTF8

# ---------------------------------------------------------------------------
# 3. Estado Git
# ---------------------------------------------------------------------------

$GitFile = Join-Path $Snapshot "GIT_STATE.txt"
"Generated: $(Get-Date -Format o)" | Set-Content $GitFile -Encoding UTF8

if (Get-Command git -ErrorAction SilentlyContinue) {
    Push-Location $Root
    Invoke-Capture { git rev-parse --show-toplevel } $GitFile "REPOSITORY ROOT"
    Invoke-Capture { git branch --show-current } $GitFile "CURRENT BRANCH"
    Invoke-Capture { git status --short --branch } $GitFile "STATUS"
    Invoke-Capture { git log -15 --oneline --decorate } $GitFile "LAST 15 COMMITS"
    Invoke-Capture { git diff --stat } $GitFile "UNSTAGED DIFF STAT"
    Invoke-Capture { git diff --cached --stat } $GitFile "STAGED DIFF STAT"
    Invoke-Capture { git diff --name-status } $GitFile "UNSTAGED CHANGED FILES"
    Invoke-Capture { git diff --cached --name-status } $GitFile "STAGED CHANGED FILES"
    Pop-Location
}
else {
    "Git no encontrado en PATH." | Add-Content $GitFile
}

# ---------------------------------------------------------------------------
# 4. Python / FastAPI / Alembic
# ---------------------------------------------------------------------------

$PythonFile = Join-Path $Snapshot "PYTHON_STATE.txt"
"Generated: $(Get-Date -Format o)" | Set-Content $PythonFile -Encoding UTF8

$PythonCandidates = @(
    (Join-Path $Backend ".venv\Scripts\python.exe"),
    (Join-Path $Root ".venv\Scripts\python.exe")
)

$Python = $null
foreach ($candidate in $PythonCandidates) {
    if (Test-Path $candidate) {
        $Python = $candidate
        break
    }
}

if (-not $Python) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) {
        $Python = $cmd.Source
    }
}

if ($Python) {
    Invoke-Capture { & $Python --version } $PythonFile "PYTHON VERSION"
    Invoke-Capture { & $Python -m pip --version } $PythonFile "PIP VERSION"

    if (Test-Path $Backend) {
        Push-Location $Backend

        Invoke-Capture { & $Python -m alembic current } $PythonFile "ALEMBIC CURRENT"
        Invoke-Capture { & $Python -m alembic heads } $PythonFile "ALEMBIC HEADS"
        Invoke-Capture { & $Python -m alembic branches } $PythonFile "ALEMBIC BRANCHES"

        if (-not $NoOpenApi) {
            $OpenApiFile = Join-Path $Snapshot "API_OPENAPI.json"
            $OpenApiError = Join-Path $Snapshot "OPENAPI_ERROR.txt"
            $env:KARDEX_OPENAPI_OUT = $OpenApiFile

            $pyCode = @"
import json
import os
import traceback

try:
    from app.main import app
    with open(os.environ["KARDEX_OPENAPI_OUT"], "w", encoding="utf-8") as f:
        json.dump(app.openapi(), f, ensure_ascii=False, indent=2)
    print("OPENAPI_EXPORT_OK")
except Exception:
    traceback.print_exc()
    raise
"@

            try {
                $openApiResult = & $Python -c $pyCode 2>&1 | Out-String -Width 240
                if ($LASTEXITCODE -ne 0) {
                    $openApiResult | Set-Content $OpenApiError -Encoding UTF8
                }
            }
            catch {
                $_ | Out-String | Set-Content $OpenApiError -Encoding UTF8
            }
            finally {
                Remove-Item Env:KARDEX_OPENAPI_OUT -ErrorAction SilentlyContinue
            }
        }

        Pop-Location
    }

    # Esquema real de PostgreSQL: solo metadata estructural, nunca datos de filas.
    if (Test-Path $Backend) {
        $DbSchemaFile = Join-Path $Snapshot "DB_SCHEMA.json"
        $DbSchemaError = Join-Path $Snapshot "DB_SCHEMA_ERROR.txt"
        $env:KARDEX_DB_SCHEMA_OUT = $DbSchemaFile

        Push-Location $Backend

        $dbSchemaCode = @"
import json
import os
import traceback

try:
    from sqlalchemy import inspect
    from app.database.connection import engine

    inspector = inspect(engine)
    output = {
        "dialect": engine.dialect.name,
        "tables": {}
    }

    for table in sorted(inspector.get_table_names()):
        columns = []
        for col in inspector.get_columns(table):
            columns.append({
                "name": col.get("name"),
                "type": str(col.get("type")),
                "nullable": col.get("nullable"),
                "default": None if col.get("default") is None else str(col.get("default")),
                "autoincrement": col.get("autoincrement"),
            })

        pk = inspector.get_pk_constraint(table) or {}
        fks = inspector.get_foreign_keys(table) or []
        indexes = inspector.get_indexes(table) or []
        uniques = inspector.get_unique_constraints(table) or []

        output["tables"][table] = {
            "columns": columns,
            "primary_key": pk,
            "foreign_keys": fks,
            "indexes": indexes,
            "unique_constraints": uniques,
        }

    with open(os.environ["KARDEX_DB_SCHEMA_OUT"], "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"DB_SCHEMA_EXPORT_OK tables={len(output['tables'])}")
except Exception:
    traceback.print_exc()
    raise
"@

        try {
            $dbSchemaResult = & $Python -c $dbSchemaCode 2>&1 | Out-String -Width 240
            if ($LASTEXITCODE -ne 0) {
                $dbSchemaResult | Set-Content $DbSchemaError -Encoding UTF8
            }
        }
        catch {
            $_ | Out-String | Set-Content $DbSchemaError -Encoding UTF8
        }
        finally {
            Remove-Item Env:KARDEX_DB_SCHEMA_OUT -ErrorAction SilentlyContinue
            Pop-Location
        }
    }

    Invoke-Capture { & $Python -m pip freeze } $PythonFile "PIP FREEZE"
}
else {
    "Python no encontrado." | Add-Content $PythonFile
}

# ---------------------------------------------------------------------------
# 5. Frontend
# ---------------------------------------------------------------------------

$FrontendFile = Join-Path $Snapshot "FRONTEND_STATE.txt"
"Generated: $(Get-Date -Format o)" | Set-Content $FrontendFile -Encoding UTF8

if (Test-Path $Frontend) {
    if (Get-Command node -ErrorAction SilentlyContinue) {
        Invoke-Capture { node --version } $FrontendFile "NODE VERSION"
    }

    if (Get-Command npm -ErrorAction SilentlyContinue) {
        Invoke-Capture { npm --version } $FrontendFile "NPM VERSION"
    }

    $packageJson = Join-Path $Frontend "package.json"
    if (Test-Path $packageJson) {
        Write-Section -Title "PACKAGE.JSON" -Path $FrontendFile
        Get-Content $packageJson -Raw | Add-Content $FrontendFile
    }
}
else {
    "No se encontró carpeta frontend." | Add-Content $FrontendFile
}

# ---------------------------------------------------------------------------
# 6. Resumen técnico automático
# ---------------------------------------------------------------------------

$StateFile = Join-Path $Snapshot "PROJECT_STATE.md"

$backendExists = Test-Path $Backend
$frontendExists = Test-Path $Frontend

$routerFiles = @()
$modelFiles = @()
$schemaFiles = @()
$serviceFiles = @()
$migrationFiles = @()

if ($backendExists) {
    $routerPath = Join-Path $Backend "app"
    if (Test-Path $routerPath) {
        $routerFiles = Get-ChildItem $routerPath -Recurse -File -Filter "*.py" -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match '[\\/](api|routers?|endpoints?)[\\/]' } |
            ForEach-Object { $_.FullName.Substring($Backend.Length).TrimStart("\", "/") } |
            Sort-Object

        $modelFiles = Get-ChildItem $routerPath -Recurse -File -Filter "*.py" -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match '[\\/]models?[\\/]' } |
            ForEach-Object { $_.FullName.Substring($Backend.Length).TrimStart("\", "/") } |
            Sort-Object

        $schemaFiles = Get-ChildItem $routerPath -Recurse -File -Filter "*.py" -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match '[\\/]schemas?[\\/]' } |
            ForEach-Object { $_.FullName.Substring($Backend.Length).TrimStart("\", "/") } |
            Sort-Object

        $serviceFiles = Get-ChildItem $routerPath -Recurse -File -Filter "*.py" -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match '[\\/]services?[\\/]' } |
            ForEach-Object { $_.FullName.Substring($Backend.Length).TrimStart("\", "/") } |
            Sort-Object
    }

    $migrationCandidates = @(
        (Join-Path $Backend "migrations\versions"),
        (Join-Path $Backend "alembic\versions")
    )

    foreach ($versionsPath in $migrationCandidates) {
        if (Test-Path $versionsPath) {
            $migrationFiles = Get-ChildItem $versionsPath -File -Filter "*.py" -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime |
                ForEach-Object { $_.Name }
            break
        }
    }
}

@"
# KARDEX RHIDROPERU - PROJECT STATE

Generated: $(Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz")

## Repository

Root: $Root

Backend detected: $backendExists
Frontend detected: $frontendExists

## Backend routers / API files

$($routerFiles -join "`n")

## SQLAlchemy model files

$($modelFiles -join "`n")

## Pydantic schema files

$($schemaFiles -join "`n")

## Service files

$($serviceFiles -join "`n")

## Alembic migrations

$($migrationFiles -join "`n")

## Included diagnostics

- TREE.txt
- GIT_STATE.txt
- PYTHON_STATE.txt
- FRONTEND_STATE.txt
- API_OPENAPI.json, when FastAPI can be imported without error
- DB_SCHEMA.json, real PostgreSQL metadata when the database is reachable
- project/, source snapshot with common secrets and generated folders excluded

## Workflow rule for ChatGPT

Use this snapshot as the primary technical source before asking the user to run
individual Get-Content, tree, git, Alembic, endpoint-inspection, model-inspection,
schema-inspection or service-inspection commands.

Ask for an additional local command only when the required runtime state cannot
be inferred from this snapshot, for example a database value, live server error,
browser state, external service response, or behavior that occurred after this
snapshot was generated.
"@ | Set-Content $StateFile -Encoding UTF8

# ---------------------------------------------------------------------------
# 7. Copia segura del código fuente
# ---------------------------------------------------------------------------

$Copied = 0
$SkippedLarge = 0
$MaxFileBytes = 5MB

if (-not $NoSourceCopy) {
    Get-ChildItem -Path $Root -Recurse -File -Force -ErrorAction SilentlyContinue |
        Where-Object { Test-IsSourceFile $_ } |
        ForEach-Object {
            $file = $_

            # No copiar la propia salida .ai/snapshot para evitar recursión.
            if ($file.FullName.StartsWith($Snapshot, [System.StringComparison]::OrdinalIgnoreCase)) {
                return
            }

            if ($file.Length -gt $MaxFileBytes) {
                $SkippedLarge++
                return
            }

            $relative = $file.FullName.Substring($Root.Length).TrimStart("\", "/")
            $dest = Join-Path $ProjectCopy $relative
            $destDir = Split-Path -Parent $dest

            if (-not (Test-Path $destDir)) {
                New-Item -ItemType Directory -Path $destDir -Force | Out-Null
            }

            Copy-Item $file.FullName $dest -Force
            $Copied++
        }
}

# ---------------------------------------------------------------------------
# 8. Manifest / hashes
# ---------------------------------------------------------------------------

$Manifest = Join-Path $Snapshot "MANIFEST_SHA256.txt"
Get-ChildItem $Snapshot -Recurse -File |
    Where-Object { $_.FullName -ne $Manifest } |
    ForEach-Object {
        $hash = Get-FileHash $_.FullName -Algorithm SHA256
        $relative = $_.FullName.Substring($Snapshot.Length).TrimStart("\", "/")
        "$($hash.Hash)  $relative"
    } |
    Sort-Object |
    Set-Content $Manifest -Encoding UTF8

# ---------------------------------------------------------------------------
# 9. ZIP final
# ---------------------------------------------------------------------------

if (Test-Path $ZipPath) {
    Remove-Item $ZipPath -Force
}

Compress-Archive -Path (Join-Path $Snapshot "*") -DestinationPath $ZipPath -CompressionLevel Optimal -Force

$zipInfo = Get-Item $ZipPath
$zipMb = [Math]::Round($zipInfo.Length / 1MB, 2)

Write-Host ""
Write-Host "============================================================"
Write-Host " CONTEXTO GENERADO CORRECTAMENTE"
Write-Host "============================================================"
Write-Host "Archivos fuente copiados : $Copied"
Write-Host "Archivos > 5 MB omitidos : $SkippedLarge"
Write-Host "ZIP                       : $ZipPath"
Write-Host "Tamaño ZIP                : $zipMb MB"
Write-Host ""
Write-Host "Sube CONTEXTO_KARDEX.zip al chat antes del próximo cambio grande."
Write-Host ""
