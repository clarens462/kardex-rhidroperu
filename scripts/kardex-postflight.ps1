param(
    [string]$ProjectRoot = (Get-Location).Path,
    [string[]]$ChangedFile = @()
)

$ErrorActionPreference = 'Stop'

Write-Host "===================================================================="
Write-Host " KARDEX RHIDROPERU - POSTFLIGHT"
Write-Host "===================================================================="

$ProjectRoot = (Resolve-Path $ProjectRoot).Path

if ($ChangedFile.Count -gt 0) {
    $encodingScript = Join-Path $ProjectRoot "scripts\kardex-encoding-check.ps1"
    $textCandidates = @()

    foreach ($file in $ChangedFile) {
        $candidate = if ([System.IO.Path]::IsPathRooted($file)) {
            $file
        } else {
            Join-Path $ProjectRoot $file
        }

        if (-not (Test-Path $candidate -PathType Leaf)) {
            throw "CHANGED_FILE_NOT_FOUND: $candidate"
        }

        $ext = [System.IO.Path]::GetExtension($candidate).ToLowerInvariant()
        if ($ext -in @(".py",".ps1",".js",".jsx",".ts",".tsx",".json",".yaml",".yml",".toml",".sql",".html",".css",".scss",".md",".txt",".dart")) {
            $textCandidates += $candidate
        }
    }

    if ($textCandidates.Count -gt 0 -and (Test-Path $encodingScript)) {
        & $encodingScript -Path $textCandidates
    }
}

try {
    Write-Host ""
    Write-Host "GIT DIFF --STAT"
    git -C $ProjectRoot diff --stat
    Write-Host ""
    Write-Host "GIT STATUS"
    git -C $ProjectRoot status --short
} catch {
    Write-Host "GIT DIFF/STATUS : NOT VERIFIED"
}

Write-Host ""
Write-Host "RESULT = PASS (structural checks only)"
Write-Host "Run project-specific tests/analyzers before declaring implementation PASS."
