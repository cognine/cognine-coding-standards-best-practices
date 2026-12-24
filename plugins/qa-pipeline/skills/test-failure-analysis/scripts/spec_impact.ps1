<#
  Finds which test cases and automated tests are affected when the specification changes. Entry point only: spec_impact.py (same folder) does the work over the artifacts the pipeline
  really writes (requirements-analysis_*.json, testcases_*.json, automation-traceability.csv).
  Usage: powershell -NoProfile -File spec_impact.ps1 -OldSpec old.json -NewSpec new.json -Cases testcases.json [-Automation automation-traceability.csv] [-Out impact.json] [-FailOnImpact]
  Exit code 0 = analysed (see "impact" in the JSON). 3 = impact found, only with -FailOnImpact. 4 = -Out exists (never overwritten).
#>
param(
  [Parameter(Mandatory=$true)][string]$OldSpec,
  [Parameter(Mandatory=$true)][string]$NewSpec,
  [Parameter(Mandatory=$true)][string]$Cases,
  [string]$Automation = '',
  [string]$Out = '',
  [switch]$FailOnImpact
)
$ErrorActionPreference = 'Stop'
$py = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $py) { $py = (Get-Command py -ErrorAction SilentlyContinue) }
if (-not $py) { Write-Error 'Python was not found on PATH.'; exit 2 }
$argv = @((Join-Path $PSScriptRoot 'spec_impact.py'), '--old', $OldSpec, '--new', $NewSpec, '--cases', $Cases)
if ($Automation) { $argv += @('--automation', $Automation) }
if ($Out) { $argv += @('--out', $Out) }
if ($FailOnImpact) { $argv += '--fail-on-impact' }
& $py.Source @argv
exit $LASTEXITCODE
