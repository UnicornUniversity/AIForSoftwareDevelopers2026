#requires -Version 5.1
<#
.SYNOPSIS
    MyParcel task runner: setup, seed, test, lint, dev, reset-demo.

.DESCRIPTION
    Run from anywhere. Paths are resolved from this script, not the current
    directory. `reset-demo` is destructive and refuses to run without -Yes.
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet("setup", "seed", "test", "lint", "dev", "reset-demo")]
    [string]$Task,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Web = Join-Path $Root "web"
$Mobile = Join-Path $Root "mobile"
$Assistant = Join-Path $Root "private_assistant"

function Write-Step {
    [CmdletBinding()]
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Get-Python {
    [CmdletBinding()]
    param([Parameter(Mandatory = $true)][string]$ProjectRoot)
    $venv = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (Test-Path $venv) {
        return $venv
    }
    $command = Get-Command python -ErrorAction SilentlyContinue
    if (-not $command) {
        throw "Python is not available. Install Python 3.11+ and run setup."
    }
    return $command.Source
}

function Invoke-Native {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string]$WorkingDirectory
    )
    Push-Location $WorkingDirectory
    try {
        & $FilePath @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "$FilePath failed with exit code $LASTEXITCODE."
        }
    }
    finally {
        Pop-Location
    }
}

function Ensure-Venv {
    param([string]$Name, [string]$Directory)
    $python = Join-Path $Directory ".venv\Scripts\python.exe"
    if (-not (Test-Path $python)) {
        Write-Step "Creating $Name virtual environment"
        $base = Get-Command python -ErrorAction SilentlyContinue
        if (-not $base) {
            throw "Python is not available. Install Python 3.11+."
        }
        Invoke-Native -FilePath $base.Source -Arguments @("-m", "venv", ".venv") `
            -WorkingDirectory $Directory
    }
    return (Join-Path $Directory ".venv\Scripts\python.exe")
}

function Invoke-Setup {
    Write-Step "Checking prerequisites"
    $node = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $node) {
        throw "npm is not available. Install Node.js 20+."
    }

    $backendPython = Ensure-Venv -Name "backend" -Directory $Backend
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "pip", "install", "-r", "requirements.txt") `
        -WorkingDirectory $Backend

    $assistantPython = Ensure-Venv -Name "Private Assistant" -Directory $Assistant
    Invoke-Native -FilePath $assistantPython `
        -Arguments @("-m", "pip", "install", "-r", "requirements.txt") `
        -WorkingDirectory $Assistant

    Write-Step "Installing web dependencies"
    Invoke-Native -FilePath "npm.cmd" -Arguments @("install") -WorkingDirectory $Web

    Write-Step "Installing mobile dependencies"
    Invoke-Native -FilePath "npm.cmd" -Arguments @("install") -WorkingDirectory $Mobile

    Write-Host ""
    Write-Host "Setup complete. Copy .env.example to .env only if you need overrides." `
        -ForegroundColor Green
    Write-Host "Next: scripts\seed.ps1"
}

function Invoke-Seed {
    $python = Get-Python -ProjectRoot $Backend
    $previousEnv = $env:APP_ENV
    $env:APP_ENV = "development"
    try {
        Invoke-Native -FilePath $python -Arguments @("seed.py") `
            -WorkingDirectory $Backend
    }
    finally {
        $env:APP_ENV = $previousEnv
    }
}

function Invoke-ResetDemo {
    if (-not $Yes) {
        Write-Host "reset-demo is destructive. It will:" -ForegroundColor Yellow
        Write-Host "  1. Drop every demo table in the configured SQLite database."
        Write-Host "  2. Recreate the schema."
        Write-Host "  3. Reload fixtures/seed/seed.json."
        Write-Host "The default database is backend/myparcel.db."
        Write-Host ""
        Write-Host "Nothing was changed. Re-run with -Yes to confirm:" -ForegroundColor Yellow
        Write-Host "  scripts\reset-demo.ps1 -Yes"
        exit 1
    }
    $python = Get-Python -ProjectRoot $Backend
    $previousEnv = $env:APP_ENV
    $env:APP_ENV = "development"
    try {
        Write-Step "Dropping and reseeding the demo database"
        Invoke-Native -FilePath $python -Arguments @("seed.py", "--reset") `
            -WorkingDirectory $Backend
    }
    finally {
        $env:APP_ENV = $previousEnv
    }
}

function Invoke-Tests {
    $backendPython = Get-Python -ProjectRoot $Backend
    $assistantPython = Get-Python -ProjectRoot $Assistant

    Write-Step "Backend and Partner Scout tests"
    Invoke-Native -FilePath $backendPython -Arguments @("-m", "pytest", "-q") `
        -WorkingDirectory $Backend
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "pytest", "partner_scout\tests", "-q") `
        -WorkingDirectory $Root

    Write-Step "Observability tests"
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "pytest", "observability\tests", "-q") `
        -WorkingDirectory $Root

    Write-Step "MyParcelOps MCP server and Owner Agent tests"
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "pytest", "mcp_server\tests", "-q") `
        -WorkingDirectory $Root
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "pytest", "owner_agent\tests", "-q") `
        -WorkingDirectory $Root
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "pytest", "intake_agent\tests", "-q") `
        -WorkingDirectory $Root

    Write-Step "Private Assistant tests"
    Invoke-Native -FilePath $assistantPython -Arguments @("-m", "pytest", "-q") `
        -WorkingDirectory $Assistant

    Write-Step "Web tests"
    Invoke-Native -FilePath "npm.cmd" -Arguments @("test") -WorkingDirectory $Web

    Write-Step "Mobile tests"
    Invoke-Native -FilePath "npm.cmd" -Arguments @("test") -WorkingDirectory $Mobile

    Write-Host ""
    Write-Host "All task-runner test suites passed." -ForegroundColor Green
}

function Invoke-Lint {
    $backendPython = Get-Python -ProjectRoot $Backend
    $assistantPython = Get-Python -ProjectRoot $Assistant

    Write-Step "Python lint"
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "ruff", "check", "app", "tests") `
        -WorkingDirectory $Backend
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "ruff", "check", "partner_scout") `
        -WorkingDirectory $Root
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "ruff", "check", "observability") `
        -WorkingDirectory $Root
    Invoke-Native -FilePath $backendPython `
        -Arguments @("-m", "ruff", "check", "mcp_server", "owner_agent", "intake_agent") `
        -WorkingDirectory $Root
    Invoke-Native -FilePath $assistantPython `
        -Arguments @("-m", "ruff", "check", ".") `
        -WorkingDirectory $Assistant

    Write-Step "Web lint and type-check"
    Invoke-Native -FilePath "npm.cmd" -Arguments @("run", "lint") `
        -WorkingDirectory $Web
    Invoke-Native -FilePath "npm.cmd" -Arguments @("run", "typecheck") `
        -WorkingDirectory $Web

    Write-Step "Mobile type-check"
    Invoke-Native -FilePath "npm.cmd" -Arguments @("run", "typecheck") `
        -WorkingDirectory $Mobile

    Write-Host ""
    Write-Host "All task-runner lint checks passed." -ForegroundColor Green
}

function Invoke-Dev {
    $backendPython = Get-Python -ProjectRoot $Backend
    $port = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8000" }

    Write-Step "Starting backend and web dev servers"
    Write-Host "Backend: http://127.0.0.1:$port/api/health"
    Write-Host "Web:     http://localhost:5173"
    Write-Host "Press Ctrl+C to stop both."
    Write-Host ""

    $jobs = @(
        Start-Job -ScriptBlock {
            param($Directory, $Python, $Port)
            # Uvicorn writes startup logs to stderr. In Windows PowerShell 5.1 a
            # native stderr line can be promoted to a terminating error while
            # the job runs, so keep the job alive and let the state check below
            # report a real exit.
            $ErrorActionPreference = "Continue"
            Set-Location $Directory
            & $Python -m uvicorn app.main:app --reload --host 0.0.0.0 --port $Port
        } -ArgumentList $Backend, $backendPython, $port
        Start-Job -ScriptBlock {
            param($Directory)
            $ErrorActionPreference = "Continue"
            Set-Location $Directory
            & npm.cmd run dev
        } -ArgumentList $Web
    )

    try {
        while ($true) {
            # Native stderr from either server is diagnostic output, not a
            # reason to stop the whole dev session.
            Receive-Job -Job $jobs -ErrorAction Continue
            $failed = @(
                $jobs | Where-Object {
                    $_.State -eq "Failed" -or $_.State -eq "Completed"
                }
            )
            if ($failed.Count -gt 0) {
                throw "A dev server stopped unexpectedly. Check the output above."
            }
            Start-Sleep -Seconds 1
        }
    }
    finally {
        Write-Host ""
        Write-Host "Stopping dev servers..." -ForegroundColor Yellow
        $jobs | Stop-Job
        $jobs | Remove-Job
    }
}

try {
    switch ($Task) {
        "setup" { Invoke-Setup }
        "seed" { Invoke-Seed }
        "test" { Invoke-Tests }
        "lint" { Invoke-Lint }
        "dev" { Invoke-Dev }
        "reset-demo" { Invoke-ResetDemo }
    }
}
catch {
    Write-Host ""
    Write-Host "FAILED: $($_.Exception.Message)" -ForegroundColor Red
    if ($_.ScriptStackTrace) {
        Write-Host $_.ScriptStackTrace -ForegroundColor DarkGray
    }
    exit 1
}
