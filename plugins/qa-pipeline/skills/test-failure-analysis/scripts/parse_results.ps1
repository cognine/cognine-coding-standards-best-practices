<#
  Reads Playwright / Allure / JUnit results and lists every failure, flaky and skipped test with a SUGGESTED classification.
  This is only an entry point: ONE shared engine (scripts\parse_junit.py in the plugin) does the parsing and the classification for every format, so the same failure gets the same class
  whatever the format. The suggestion is a starting point; the skill must confirm each one with evidence.
  Usage: powershell -NoProfile -File parse_results.ps1 [-AllureDir allure-results] [-PwJson report.json] [-Junit results.xml|folder] [-Map traceability\automation-traceability.csv] [-Out failures.json]
  Playwright JSON: run with  --reporter=json  (PLAYWRIGHT_JSON_OUTPUT_NAME=report.json).
  Classes: application-defect-or-spec-mismatch | automation-defect | environment-issue | test-data-problem | unclassified   (+ flaky: true)
  Exit code 0 = results read (see "outcome" in the JSON), 1 = no result files found, 3 = -Out exists (never overwritten), 4 = a result file is unreadable, 5 = results contain zero tests.
#>
param([string]$AllureDir = '', [string]$PwJson = '', [string]$Junit = '', [string]$Map = '', [string]$Out = '')
$ErrorActionPreference = 'Stop'
$engine = Join-Path $PSScriptRoot '..\..\..\scripts\parse_junit.py'
if (-not (Test-Path $engine)) { Write-Error "shared engine not found: $engine"; exit 2 }
$py = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $py) { $py = (Get-Command py -ErrorAction SilentlyContinue) }
if (-not $py) { Write-Error 'Python was not found on PATH; install Python 3 or run parse_junit.py directly.'; exit 2 }
if (-not $AllureDir -and -not $PwJson -and -not $Junit) { $AllureDir = 'allure-results' }
$argv = @($engine)
if ($Junit) { $argv += $Junit }
if ($AllureDir) { $argv += @('--allure', $AllureDir) }
if ($PwJson) { $argv += @('--pwjson', $PwJson) }
if ($Map) { $argv += @('--map', $Map) }
if ($Out) { $argv += @('--out', $Out) }
& $py.Source @argv
exit $LASTEXITCODE
