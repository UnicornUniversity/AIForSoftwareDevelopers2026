[CmdletBinding()]
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest = @())

$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "task.ps1") -Task "seed" @Rest
if (-not $?) {
    exit 1
}
exit $LASTEXITCODE
