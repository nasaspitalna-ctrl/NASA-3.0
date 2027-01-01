[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$ModuleRoot = $PSScriptRoot
$ManifestPath = Join-Path $ModuleRoot "manifest.json"
$DistPath = Join-Path $ModuleRoot "dist"
$StagePath = Join-Path ([System.IO.Path]::GetTempPath()) ("nasa-steam-helper-" + [guid]::NewGuid().ToString("N"))
$ZipPath = Join-Path $DistPath "NASA-Steam-Helper-1.2.0.zip"

$PackageFiles = @(
    "manifest.json",
    "popup.html",
    "popup.css",
    "popup.js",
    "audit_content.js"
)

if (-not (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) {
    throw "manifest.json not found: $ManifestPath"
}

$Manifest = Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
if ($Manifest.name -ne "NASA Steam Helper") {
    throw "Unexpected extension name in manifest."
}

New-Item -ItemType Directory -Path $DistPath -Force | Out-Null
if ((Test-Path -LiteralPath $ZipPath) -and -not $Force) {
    throw "Output already exists: $ZipPath . Use -Force to replace it."
}

try {
    New-Item -ItemType Directory -Path $StagePath -Force | Out-Null
    foreach ($File in $PackageFiles) {
        $Source = Join-Path $ModuleRoot $File
        if (-not (Test-Path -LiteralPath $Source -PathType Leaf)) {
            throw "Required package file is missing: $Source"
        }
        Copy-Item -LiteralPath $Source -Destination (Join-Path $StagePath $File)
    }

    $TempZip = Join-Path $DistPath ("NASA-Steam-Helper-" + [guid]::NewGuid().ToString("N") + ".zip")
    Compress-Archive -Path (Join-Path $StagePath "*") -DestinationPath $TempZip -CompressionLevel Optimal

    if (Test-Path -LiteralPath $ZipPath) {
        Remove-Item -LiteralPath $ZipPath -Force
    }
    Move-Item -LiteralPath $TempZip -Destination $ZipPath

    Write-Host "Firefox extension package created:"
    Write-Host $ZipPath
    Write-Host ""
    Write-Host "Included files:"
    $PackageFiles | ForEach-Object { Write-Host "  $_" }
    Write-Host ""
    Write-Host "The Python companion is intentionally excluded from the Firefox ZIP."
}
finally {
    if (Test-Path -LiteralPath $StagePath) {
        Remove-Item -LiteralPath $StagePath -Recurse -Force
    }
}