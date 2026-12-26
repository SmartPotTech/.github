<#
.SYNOPSIS
Ejecuta la suite de verificación formal TLA+/TLC en Windows PowerShell 5.1.
#>
[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$RunnerArgs
)

$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$runner = Join-Path $scriptDir 'run_tlc.py'

if (-not $RunnerArgs -or $RunnerArgs.Count -eq 0) {
    $RunnerArgs = @('--suite', (Join-Path $scriptDir 'suite.json'))
}

& python $runner @RunnerArgs
exit $LASTEXITCODE
