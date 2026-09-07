[CmdletBinding()]
param(
    [ValidateSet("user", "project", "local")]
    [string]$Scope = "user"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$marketplaceName = "cognine-plugin-marketplace"
$repoPath = $PSScriptRoot
$repoParent = Split-Path -Parent $repoPath
$repoName = Split-Path -Leaf $repoPath

$claudeCommand = Get-Command claude -ErrorAction SilentlyContinue
if (-not $claudeCommand) {
    throw "Claude Code CLI was not found. Install or update Claude Code, then run this script again."
}

function Invoke-ClaudeChecked {
    param([Parameter(Mandatory = $true)][string[]]$CommandArgs)

    & $claudeCommand.Source @CommandArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Claude command failed: claude $($CommandArgs -join ' ')"
    }
}

Write-Host "Validating the local marketplace..."
Invoke-ClaudeChecked @("plugin", "validate", $repoPath)

$marketplaceOutput = & $claudeCommand.Source plugin marketplace list 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Unable to list Claude Code marketplaces."
}
$marketplaceExists = (($marketplaceOutput | Out-String) -match [regex]::Escape($marketplaceName))

$pluginIdsToRemove = @(
    "python-django-coding-standards-best-practices@$marketplaceName",
    "python-fastapi-coding-standards-best-practices@$marketplaceName",
    "fapi@$marketplaceName",
    "dj@$marketplaceName",
    "fa@$marketplaceName"
)

Write-Host "Removing prior Python standards plugin installs from scope '$Scope'..."
$installedOutput = & $claudeCommand.Source plugin list --json 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Unable to list installed Claude Code plugins."
}
$installedText = $installedOutput | Out-String
foreach ($pluginId in $pluginIdsToRemove) {
    $pluginName = ($pluginId -split "@", 2)[0]
    $hasFullId = $installedText.Contains($pluginId)
    $hasNameAndMarketplace = (
        ($installedText -match ('"' + [regex]::Escape($pluginName) + '"')) -and
        ($installedText -match ('"' + [regex]::Escape($marketplaceName) + '"'))
    )
    if ($hasFullId -or $hasNameAndMarketplace) {
        Invoke-ClaudeChecked @("plugin", "uninstall", $pluginId, "--scope", $Scope)
    }
}

if ($marketplaceExists) {
    Write-Host "Refreshing marketplace '$marketplaceName'..."
    Invoke-ClaudeChecked @("plugin", "marketplace", "update", $marketplaceName)
}
else {
    Write-Host "Adding the local marketplace..."
    Push-Location $repoParent
    try {
        Invoke-ClaudeChecked @("plugin", "marketplace", "add", "./$repoName", "--scope", $Scope)
    }
    finally {
        Pop-Location
    }
}

Write-Host "Installing dj and fa in scope '$Scope'..."
Invoke-ClaudeChecked @("plugin", "install", "dj@$marketplaceName", "--scope", $Scope)
Invoke-ClaudeChecked @("plugin", "install", "fa@$marketplaceName", "--scope", $Scope)

Write-Host "Installed successfully. In an open Claude Code session, run /reload-plugins."
Write-Host "Try: /dj:a all"
Write-Host "Try: /fa:a all"
