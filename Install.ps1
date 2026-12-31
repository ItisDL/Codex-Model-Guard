[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$profileRoot = if ($env:CODEX_HOME) { [IO.Path]::GetFullPath($env:CODEX_HOME) } else { Join-Path $HOME '.codex' }
$market = 'model-guard-local'
$plugin = 'codex-model-guard@model-guard-local'
$target = Join-Path $profileRoot 'model-guard\plugin-source'
$cli = (Get-Command codex -CommandType Application | Select-Object -First 1).Source
$python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
if (-not $cli -or -not $python) { throw 'Codex CLI and Python for Windows are required.' }
& $python -I -B -X utf8 -c "import sys; sys.exit(sys.version_info < (3,10))"
if ($LASTEXITCODE -ne 0) { throw 'Python 3.10+ is required.' }
function Invoke-GuardPluginCli([string[]]$Arguments) {
    $raw = & $cli plugin @Arguments --json
    if ($LASTEXITCODE -ne 0) { throw "Codex plugin command failed: $Arguments" }
    return (($raw -join [Environment]::NewLine) | ConvertFrom-Json)
}
function Get-GuardPackagePath([string]$Root, [string]$Relative) {
    if ($Relative -notmatch '^(\.agents/plugins/marketplace\.json|plugins/codex-model-guard/[a-zA-Z0-9_./-]+)$' -or
        $Relative.Split('/') -contains '..') { throw "Invalid package path: $Relative" }
    return Join-Path $Root $Relative
}
$catalogs = Invoke-GuardPluginCli @('marketplace','list')
foreach ($item in $catalogs.marketplaces) {
    if ($item.name -eq $market -and $item.root.Replace('\\?\','').TrimEnd('\') -ne $target.TrimEnd('\')) {
        throw "A marketplace with the same name already exists at $($item.root)."
    }
}
$index = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'checksums.json') -Raw -Encoding UTF8 | ConvertFrom-Json
. (Join-Path $PSScriptRoot 'plugins\codex-model-guard\scripts\deploy.ps1')
$files = foreach ($file in $index.files) {
    [pscustomobject]@{
        Source=(Get-GuardPackagePath $PSScriptRoot $file.path)
        Target=(Get-GuardPackagePath $target $file.path)
        Path=$file.path
        Hash=$file.sha256
    }
}
Publish-GuardFiles -Items $files -BackupRoot (Join-Path $profileRoot 'model-guard\backups')
$added = Invoke-GuardPluginCli @('marketplace','add',$target)
if ($added.marketplaceName -ne $market) { throw 'Unexpected local marketplace.' }
$install = Invoke-GuardPluginCli @('add',$plugin)
$list = Invoke-GuardPluginCli @('list','--marketplace',$market)
$record = $list.installed | Where-Object { $_.pluginId -eq $plugin }
if (-not $record.installed -or -not $record.enabled) { throw 'Plugin not enabled. Check Codex plugin settings.' }
Write-Output "Installed and enabled: $plugin $($install.version)"
Write-Output 'No scheduled tasks, hook permissions, guard preferences or private records were changed.'
Write-Output 'Use $codex-model-guard:guard-console in a new local chat. Dashboard: http://127.0.0.1:18427/'
Write-Output 'For an existing service run .\Service.ps1 Update. For a new machine use .\Service.ps1 Install.'
