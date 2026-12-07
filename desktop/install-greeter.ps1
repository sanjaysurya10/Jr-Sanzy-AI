# Registers the "Jr Sanzy Greeter" scheduled task for the current user (FR-DESK-6).
$ErrorActionPreference = 'Stop'
$dataDir = Join-Path $env:APPDATA 'JrSanzy'
$keyPath = Join-Path $dataDir 'key.xml'
$configPath = Join-Path $dataDir 'config.json'
$greeter = Join-Path $PSScriptRoot 'greeter.ps1'
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null

if (-not (Test-Path $configPath)) {
    Copy-Item (Join-Path $PSScriptRoot 'config.example.json') $configPath
}
if (-not (Test-Path $keyPath)) {
    # Encrypted with DPAPI: only this Windows user on this PC can read it back.
    Read-Host -AsSecureString -Prompt 'Paste your Jr Sanzy API key (wake signals)' |
        Export-Clixml -Path $keyPath
}

$user = "$env:USERDOMAIN\$env:USERNAME"
$logon = New-ScheduledTaskTrigger -AtLogOn -User $user
$unlockClass = Get-CimClass -Namespace 'Root/Microsoft/Windows/TaskScheduler' `
    -ClassName 'MSFT_TaskSessionStateChangeTrigger'
$unlock = New-CimInstance -CimClass $unlockClass -ClientOnly `
    -Property @{ StateChange = 8; UserId = $user }
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$greeter`""
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName 'Jr Sanzy Greeter' -Trigger $logon, $unlock -Action $action `
    -Settings $settings -Force | Out-Null

Write-Host "Installed. Check api_url in $configPath"
