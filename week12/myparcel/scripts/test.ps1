[CmdletBinding()]
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest = @())

$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "task.ps1") -Task "test" @Rest
if (-not $?) {
    exit 1
}
exit $LASTEXITCODE
