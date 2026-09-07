[CmdletBinding()]
param(
    [ValidateSet("user", "project", "local")]
    [string]$Scope = "user"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$marketplaceName = "cognine-plugin-marketplace"
$claudeCommand = Get-Command claude -ErrorAction SilentlyContinue
if (-not $claudeCommand) {
    throw "Claude Code CLI was not found."
}

$pluginIds = @(
    "dj@$marketplaceName",
    "fa@$marketplaceName",
    "python-django-coding-standards-best-practices@$marketplaceName",
    "python-fastapi-coding-standards-best-practices@$marketplaceName",
    "fapi@$marketplaceName"
)

$installedOutput = & $claudeCommand.Source plugin list --json 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Unable to list installed Claude Code plugins."
}
$installedText = $installedOutput | Out-String

foreach ($pluginId in $pluginIds) {
    $pluginName = ($pluginId -split "@", 2)[0]
    $hasFullId = $installedText.Contains($pluginId)
    $hasNameAndMarketplace = (
        ($installedText -match ('"' + [regex]::Escape($pluginName) + '"')) -and
        ($installedText -match ('"' + [regex]::Escape($marketplaceName) + '"'))
    )
    if ($hasFullId -or $hasNameAndMarketplace) {
        & $claudeCommand.Source plugin uninstall $pluginId --scope $Scope
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to uninstall $pluginId from scope '$Scope'."
        }
        Write-Host "Removed $pluginId from scope '$Scope'."
    }
    else {
        Write-Host "Skipped $pluginId because it is not installed in scope '$Scope'."
    }
}

Write-Host "The marketplace was kept because it may also contain other plugins."
