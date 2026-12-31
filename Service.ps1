[CmdletBinding()]
param([ValidateSet("Status","Install","Panel","Stop","Start","Remove","Stage","Update")][string]$Action = "Status")
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'plugins\codex-model-guard\scripts\service.ps1') $Action
