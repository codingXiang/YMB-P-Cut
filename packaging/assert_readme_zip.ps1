param(
    [Parameter(Mandatory = $true)][string]$Zip,
    [Parameter(Mandatory = $true)][string]$Folder
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem
$full = (Resolve-Path -LiteralPath $Zip).Path
$archive = [System.IO.Compression.ZipFile]::OpenRead($full)
try {
    $want = "$Folder/README.html"
    $names = @($archive.Entries | ForEach-Object { $_.FullName -replace '\\', '/' })
    $hit = @($names | Where-Object { $_ -eq $want })
    if ($hit.Count -ne 1) {
        $found = @($names | Where-Object { $_ -like '*/README.html' -or $_ -eq 'README.html' }) -join ', '
        throw "Expected zip entry $want in $full. Found: $found"
    }
    Write-Host "zip-entry-ok $want"
}
finally {
    $archive.Dispose()
}
