param(
    [string]$ProjectRoot = (Get-Location).Path,
    [string[]]$TargetFile = @()
)

$ErrorActionPreference = 'Stop'

function Write-Section([string]$Title) {
    Write-Host ""
    Write-Host "===================================================================="
    Write-Host " $Title"
    Write-Host "===================================================================="
}

Write-Section "KARDEX RHIDROPERU - PREFLIGHT"

$ProjectRoot = (Resolve-Path $ProjectRoot).Path
Write-Host "PROJECT ROOT : $ProjectRoot"
Write-Host "POWERSHELL   : $($PSVersionTable.PSVersion)"

if ($PSVersionTable.PSVersion.ToString() -ne "7.6.6") {
    Write-Host "WARNING      : Expected PowerShell 7.6.6"
}

try {
    $branch = git -C $ProjectRoot branch --show-current
    $commit = git -C $ProjectRoot rev-parse HEAD
    $status = @(git -C $ProjectRoot status --short)

    Write-Host "GIT BRANCH   : $branch"
    Write-Host "GIT COMMIT   : $commit"
    Write-Host "WORKTREE     : $(if ($status.Count -eq 0) { 'CLEAN' } else { 'DIRTY' })"
} catch {
    Write-Host "GIT          : NOT VERIFIED"
}

if ($TargetFile.Count -gt 0) {
    Write-Host ""
    Write-Host "TARGET FILES"
    foreach ($target in $TargetFile) {
        $candidate = if ([System.IO.Path]::IsPathRooted($target)) {
            $target
        } else {
            Join-Path $ProjectRoot $target
        }

        if (Test-Path $candidate -PathType Leaf) {
            Write-Host "PASS  $candidate"
        } else {
            throw "TARGET_FILE_NOT_FOUND: $candidate"
        }
    }
}

Write-Host ""
Write-Host "RESULT = PASS"
