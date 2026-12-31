[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$profileRoot = if ($env:CODEX_HOME) { [IO.Path]::GetFullPath($env:CODEX_HOME) } else { Join-Path $HOME '.codex' }
$target = Join-Path $profileRoot 'model-guard\plugin-source'
$cli = (Get-Command codex -CommandType Application | Select-Object -First 1).Source
$raw = & $cli plugin marketplace list --json
if ($LASTEXITCODE -ne 0) { throw 'Could not list plugin marketplaces.' }
$entries = (($raw -join [Environment]::NewLine) | ConvertFrom-Json).marketplaces
$item = $entries | Where-Object { $_.name -eq 'model-guard-local' }
if (-not $item) { Write-Output 'Local marketplace already removed.'; return }
if ($item.root.Replace('\\?\','').TrimEnd('\') -ne $target.TrimEnd('\')) { throw 'This marketplace belongs to a different installation.' }
$raw = & $cli plugin list -m model-guard-local --json
if ($LASTEXITCODE -ne 0) { throw 'Could not list the local plugins.' }
$enabled = (($raw -join [Environment]::NewLine) | ConvertFrom-Json).installed
if ($enabled.pluginId -contains 'codex-model-guard@model-guard-local') {
    & $cli plugin remove 'codex-model-guard@model-guard-local'
    if ($LASTEXITCODE -ne 0) { throw 'Could not remove plugin.' }
}
& $cli plugin marketplace remove 'model-guard-local'
if ($LASTEXITCODE -ne 0) { throw 'Could not remove plugin source.' }
Write-Output 'Plugin removed. Existing tasks, hooks, service code, local source and data were preserved.'
