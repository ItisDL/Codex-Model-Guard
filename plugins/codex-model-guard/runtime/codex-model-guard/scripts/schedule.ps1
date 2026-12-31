[CmdletBinding()]
param([ValidateSet('Install','Status','Stop','Remove','Start','Panel')][string]$Action='Status')
$ErrorActionPreference = 'Stop'
$taskName = 'Codex-Sol-Astra-Guard'
$scriptFile = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'guard.py')).Path
$python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
$pythonw = (Resolve-Path -LiteralPath (Join-Path (Split-Path -Parent $python) 'pythonw.exe')).Path
$arguments = '-I -B -X utf8 "' + $scriptFile + '" tick'
function Invoke-GuardCommand([string]$Operation) {
    & $python -I -B -X utf8 $scriptFile $Operation
    if ($LASTEXITCODE -ne 0) { throw "Guard failed ($Operation)" }
}
function Get-GuardTask {
    $task = Get-ScheduledTask -TaskPath '\' -TaskName $taskName -ErrorAction SilentlyContinue
    if ($task -and ($task.Actions.Count -ne 1 -or $task.Actions[0].Execute -ne $pythonw -or $task.Actions[0].Arguments -ne $arguments)) {
        throw 'A task with this name belongs to another installation.'
    }
    return $task
}
$panelName = 'Codex-Sol-Astra-Guard-Panel'
$panelScript = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'dashboard_server.py')).Path
$panelArgs = '-I -B -X utf8 "' + $panelScript + '" serve'
function Get-GuardPanel {
    $panel = Get-ScheduledTask -TaskPath '\' -TaskName $panelName -ErrorAction SilentlyContinue
    if ($panel -and ($panel.Actions.Count -ne 1 -or $panel.Actions[0].Execute -ne $pythonw -or $panel.Actions[0].Arguments -ne $panelArgs)) {
        throw 'Panel task belongs to another installation.'
    }
    return $panel
}
function Start-GuardPanel {
    $panel = Get-GuardPanel
    if (-not $panel) {
        $account = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $cmd = New-ScheduledTaskAction -Execute $pythonw -Argument $panelArgs -WorkingDirectory $PSScriptRoot
        $login = New-ScheduledTaskTrigger -AtLogOn -User $account
        $owner = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Limited
        $opts = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
        Register-ScheduledTask -TaskPath '\' -TaskName $panelName -Action $cmd -Trigger $login -Principal $owner -Settings $opts -Description 'Loopback dashboard for the local Codex model guard. No inference.' | Out-Null
    }
    if (-not $panel -or $panel.State -ne 'Running') {
        Enable-ScheduledTask -TaskPath '\' -TaskName $panelName | Out-Null
        Start-ScheduledTask -TaskPath '\' -TaskName $panelName
    }
    Invoke-GuardCommand dashboard
}
$current = Get-GuardTask
switch ($Action) {
    'Panel' { Start-GuardPanel }
    'Install' {
        $currentHome = [Environment]::GetFolderPath('UserProfile')
        if ($env:CODEX_HOME -and ([System.IO.Path]::GetFullPath($env:CODEX_HOME) -ne (Join-Path $currentHome '.codex'))) {
            throw 'The scheduled runner needs the same default CODEX_HOME as this user.'
        }
        Invoke-GuardCommand prepare
        $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
        if (-not $current) {
            $cmd = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $PSScriptRoot
            $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
            $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 29)
            Register-ScheduledTask -TaskPath '\' -TaskName $taskName -Action $cmd -Trigger $trigger -Settings $settings -Principal $principal -Description 'Check due Sol/Astra conversations using local panel settings.' | Out-Null
        }
        else {
            Set-ScheduledTask -TaskPath '\' -TaskName $taskName -Trigger $trigger | Out-Null
        }
        Invoke-GuardCommand enable
        Start-GuardPanel
        Enable-ScheduledTask -TaskPath '\' -TaskName $taskName | Out-Null
        if (-not $current) { Start-ScheduledTask -TaskPath '\' -TaskName $taskName }
    }
    'Stop' {
        Invoke-GuardCommand disable
        if ($current) { Disable-ScheduledTask -TaskPath '\' -TaskName $taskName | Out-Null }
    }
    'Remove' {
        $panel = Get-GuardPanel
        Invoke-GuardCommand remove
        if ($panel) {
            Stop-ScheduledTask -TaskPath '\' -TaskName $panelName
            Unregister-ScheduledTask -TaskPath '\' -TaskName $panelName -Confirm:$false
        }
        if ($current) { Unregister-ScheduledTask -TaskPath '\' -TaskName $taskName -Confirm:$false }
    }
    'Start' {
        if (-not $current) { throw 'Install the schedule first.' }
        Start-GuardPanel
        Invoke-GuardCommand enable
        Enable-ScheduledTask -TaskPath '\' -TaskName $taskName | Out-Null
    }
}
$current = Get-GuardTask
if ($current) {
    $info = Get-ScheduledTaskInfo -TaskPath '\' -TaskName $taskName
    [pscustomobject]@{
        Name = $taskName
        State = $current.State
        Interval = $current.Triggers[0].Repetition.Interval
        LastRun = $info.LastRunTime
        LastResult = $info.LastTaskResult
        NextRun = $info.NextRunTime
    } | Format-List
} else { 'No scheduled task.' }
if ($Action -eq 'Status') { Invoke-GuardCommand status }
