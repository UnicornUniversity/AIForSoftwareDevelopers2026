[CmdletBinding()]
param(
    [string]$Destination = (Join-Path $PSScriptRoot '..\samples')
)

$ErrorActionPreference = 'Stop'
$source = Join-Path $env:WINDIR 'System32\findstr.exe'
$destinationFull = [System.IO.Path]::GetFullPath($Destination)

if (-not (Test-Path $source -PathType Leaf)) {
    throw "Windows findstr.exe not found: $source"
}

New-Item -ItemType Directory -Force -Path $destinationFull | Out-Null
$target = Join-Path $destinationFull 'findstr.exe'
Copy-Item -LiteralPath $source -Destination $target -Force

Write-Host "Copied: $source" -ForegroundColor Green
Write-Host "To:     $target" -ForegroundColor Green
Get-FileHash -LiteralPath $target -Algorithm SHA256
Write-Host 'The original Windows system file was not modified.'
