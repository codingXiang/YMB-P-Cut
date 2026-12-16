# Rejoin YMB-P-Cut-Portable-windows-x64-gpu.zip.NNN and check SHA256SUMS.txt.
param(
    [switch]$VerifyOnly
)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
if (-not $root) { $root = (Get-Location).Path }
Set-Location -LiteralPath $root
$outName = "YMB-P-Cut-Portable-windows-x64-gpu.zip"
$parts = @(Get-ChildItem -LiteralPath $root -File -Filter "$outName.*" | Sort-Object Name)
if ($parts.Count -eq 0) { throw "No split parts found for $outName" }
$dest = Join-Path $root $outName
if (-not $VerifyOnly) {
    if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Force }
    $output = [System.IO.File]::Create($dest)
    try {
        foreach ($part in $parts) {
            $inputStream = [System.IO.File]::OpenRead($part.FullName)
            try { $inputStream.CopyTo($output) } finally { $inputStream.Dispose() }
        }
    } finally {
        $output.Dispose()
    }
}
if (-not (Test-Path -LiteralPath $dest)) { throw "Missing $outName" }
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $dest).Hash.ToLower()
$sums = Join-Path $root "SHA256SUMS.txt"
if (-not (Test-Path -LiteralPath $sums)) { throw "Missing SHA256SUMS.txt" }
$expected = $null
foreach ($line in Get-Content -LiteralPath $sums) {
    if ($line -match '^([0-9a-fA-F]{64})\s+(.+)$') {
        if ($Matches[2].Trim() -eq $outName) { $expected = $Matches[1].ToLower() }
    }
}
if (-not $expected) { throw "SHA256SUMS.txt has no entry for $outName" }
if ($hash -ne $expected) { throw "SHA256 mismatch: $hash != $expected" }
Write-Host "SHA256 OK $hash"
