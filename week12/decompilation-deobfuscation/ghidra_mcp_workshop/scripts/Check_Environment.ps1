[CmdletBinding()]
param(
    [string]$GhidraPath = 'C:\ReverseEngineering\ghidra_12.2_PUBLIC'
)

$ErrorActionPreference = 'Continue'
Write-Host '=== Ghidra MCP workshop: environment preflight ===' -ForegroundColor Cyan

Write-Host "`n[Java]"
if (Get-Command java -ErrorAction SilentlyContinue) {
    java -version
    Write-Host ("java path: " + (Get-Command java).Source)
} else { Write-Warning 'java not found in PATH' }

Write-Host "`n[Python]"
if (Get-Command python -ErrorAction SilentlyContinue) { python --version } else { Write-Warning 'python not found in PATH' }

Write-Host "`n[uv]"
if (Get-Command uv -ErrorAction SilentlyContinue) { uv --version } else { Write-Warning 'uv not found in PATH' }

Write-Host "`n[Ghidra]"
$launcher = Join-Path $GhidraPath 'ghidraRun.bat'
if (Test-Path $launcher) { Write-Host "Found: $launcher" -ForegroundColor Green }
else { Write-Warning "Ghidra launcher not found at $launcher; pass -GhidraPath with the actual directory." }

Write-Host "`n[findstr]"
$findstr = Join-Path $env:WINDIR 'System32\findstr.exe'
if (Test-Path $findstr) {
    Get-Item $findstr | Select-Object FullName, Length, LastWriteTime | Format-List
    Get-FileHash $findstr -Algorithm SHA256
} else { Write-Warning "Not found: $findstr" }

Write-Host "`n[HTTP health check]"
try {
    Invoke-RestMethod 'http://127.0.0.1:8089/check_connection' -TimeoutSec 3
} catch {
    Write-Warning 'GhidraMCP HTTP endpoint did not respond. Start CodeBrowser and Tools > GhidraMCP > Start MCP Server first.'
}
