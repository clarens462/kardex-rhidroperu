param(
    [string]$ProjectRoot = (Get-Location).Path
)

$ErrorActionPreference = 'Stop'

function Write-Section([string]$Title) {
    Write-Host ""
    Write-Host ("=" * 68)
    Write-Host " $Title"
    Write-Host ("=" * 68)
}

Write-Section "KARDEX RHIDROPERU - CONTEXT SNAPSHOT"

$ProjectRoot = (Resolve-Path $ProjectRoot).Path
$AiDir = Join-Path $ProjectRoot ".kardex-ai"
$ContextDir = Join-Path $AiDir "context"
New-Item -ItemType Directory -Force -Path $ContextDir | Out-Null

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$workDir = Join-Path $ContextDir "work-$stamp"
$outZip = Join-Path $ContextDir "KARDEX_CONTEXT_$stamp.zip"
New-Item -ItemType Directory -Force -Path $workDir | Out-Null

$excludeDirs = @(
    ".git", ".venv", "venv", "node_modules", "build", ".dart_tool",
    ".gradle", ".idea", ".vscode", "__pycache__", "dist", "coverage"
)

$excludeNames = @(
    ".env", ".env.local", ".env.production", ".env.development"
)

$allowedExt = @(
    ".py", ".ps1", ".psm1", ".psd1", ".js", ".jsx", ".ts", ".tsx",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".sql",
    ".html", ".css", ".scss", ".md", ".txt", ".csv",
    ".dart", ".xml", ".properties"
)

function Test-IsExcludedPath([string]$FullName) {
    $relative = $FullName.Substring($ProjectRoot.Length).TrimStart('\')

    # KARDEX_CONTEXT_INTERNAL_EXCLUSION
    # Never package previous generated context/work directories.
    if ($relative -match '^(?i)\.kardex-ai[\\/]+context([\\/]|$)') {
        return $true
    }

    $parts = $relative -split '[\\/]'
    foreach ($part in $parts) {
        if ($excludeDirs -contains $part) { return $true }
    }

    $name = [System.IO.Path]::GetFileName($FullName)
    if ($excludeNames -contains $name) { return $true }
    if ($name -match '(?i)(secret|credential|token|private[-_]?key)') { return $true }
    if ($name -match '(?i)\.(pem|key|p12|pfx|jks|keystore|db|sqlite|sqlite3|apk|exe|dll)$') { return $true }

    return $false
}

$files = Get-ChildItem -Path $ProjectRoot -Recurse -File -Force |
    Where-Object {
        (-not (Test-IsExcludedPath $_.FullName)) -and
        (
            $allowedExt -contains $_.Extension.ToLowerInvariant() -or
            $_.Name -in @("Dockerfile", "Makefile", "requirements.txt", "requirements-dev.txt")
        )
    }

foreach ($file in $files) {
    $relative = $file.FullName.Substring($ProjectRoot.Length).TrimStart('\')
    $dest = Join-Path $workDir $relative
    $destDir = Split-Path -Parent $dest
    if ($destDir) {
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    }
    Copy-Item $file.FullName $dest
}

$meta = [ordered]@{
    generated_at = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss zzz")
    project_root = $ProjectRoot
    powershell = $PSVersionTable.PSVersion.ToString()
}

try {
    $meta.git_branch = (git -C $ProjectRoot branch --show-current 2>$null)
    $meta.git_commit = (git -C $ProjectRoot rev-parse HEAD 2>$null)
    $meta.git_status = @(git -C $ProjectRoot status --short 2>$null)
} catch {
    $meta.git_error = $_.Exception.Message
}

$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
$metaPath = Join-Path $workDir "_context_metadata.json"
[System.IO.File]::WriteAllText(
    $metaPath,
    ($meta | ConvertTo-Json -Depth 6),
    $utf8NoBom
)

if (Test-Path $outZip) {
    Remove-Item $outZip -Force
}

Compress-Archive -Path (Join-Path $workDir "*") -DestinationPath $outZip -CompressionLevel Optimal

$count = (Get-ChildItem $workDir -Recurse -File).Count

Write-Host "PROJECT ROOT   : $ProjectRoot"
Write-Host "WORK DIR       : $workDir"
Write-Host "FILES PACKAGED : $count"
Write-Host "OUTPUT         : $outZip"
Write-Host ""
Write-Host "RESULT = PASS"
Write-Host "Review the ZIP contents before uploading it to a chat."
