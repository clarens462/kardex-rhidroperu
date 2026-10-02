param(
    [Parameter(Mandatory = $true)]
    [string[]]$Path
)

$ErrorActionPreference = 'Stop'
$utf8Strict = [System.Text.UTF8Encoding]::new($false, $true)
$failed = $false

Write-Host "===================================================================="
Write-Host " KARDEX - UTF-8 CHECK"
Write-Host "===================================================================="

foreach ($item in $Path) {
    $resolved = Resolve-Path $item
    $bytes = [System.IO.File]::ReadAllBytes($resolved.Path)

    try {
        [void]$utf8Strict.GetString($bytes)

        $bom = (
            $bytes.Length -ge 3 -and
            $bytes[0] -eq 0xEF -and
            $bytes[1] -eq 0xBB -and
            $bytes[2] -eq 0xBF
        )

        $bomText = if ($bom) { "UTF8-BOM" } else { "UTF8-NO-BOM/ASCII" }
        Write-Host "PASS  $($resolved.Path)  [$bomText]"
    } catch {
        Write-Host "FAIL  $($resolved.Path)  [INVALID UTF-8]"
        $failed = $true
    }
}

if ($failed) {
    throw "UTF8_CHECK_FAILED"
}

Write-Host ""
Write-Host "RESULT = PASS"
