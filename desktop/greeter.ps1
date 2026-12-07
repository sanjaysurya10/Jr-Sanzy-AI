# Jr Sanzy laptop greeting (FR-DESK-5). Windows PowerShell 5.1.
# Run by the "Jr Sanzy Greeter" scheduled task at logon and unlock. It never shows a pop-up.
$ErrorActionPreference = 'Stop'
$dataDir = Join-Path $env:APPDATA 'JrSanzy'
$logPath = Join-Path $dataDir 'greeter.log'

function Write-GreeterLog([string]$message) {
    Add-Content -Path $logPath -Value ('{0} {1}' -f (Get-Date -Format 's'), $message)
}

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $config = Get-Content -Raw -Path (Join-Path $dataDir 'config.json') | ConvertFrom-Json
    if ($config.api_url -notmatch '^https://') { throw 'api_url must start with https://' }
    $secureKey = Import-Clixml -Path (Join-Path $dataDir 'key.xml')
    $key = (New-Object System.Management.Automation.PSCredential('key', $secureKey)).GetNetworkCredential().Password

    # A shell that has only just started means this is a logon rather than an unlock.
    $signal = 'laptop_unlock'
    $shell = Get-Process -Name explorer -ErrorAction SilentlyContinue |
        Sort-Object StartTime | Select-Object -First 1
    if ($shell -and ((Get-Date) - $shell.StartTime).TotalMinutes -lt 2) { $signal = 'laptop_logon' }

    $body = @{ signal_type = $signal; include_greeting = $true } | ConvertTo-Json
    $reply = $null
    for ($attempt = 1; $attempt -le 4; $attempt++) {
        try {
            $reply = Invoke-RestMethod -Method Post -TimeoutSec 30 -ContentType 'application/json' `
                -Uri ($config.api_url.TrimEnd('/') + '/api/v1/wake/signal') `
                -Headers @{ 'X-API-Key' = $key } -Body $body
            break
        }
        catch {
            if ($attempt -eq 4) { throw }
            Start-Sleep -Seconds 20
        }
    }

    if (-not $reply.should_speak) { return }

    Add-Type -AssemblyName System.Speech
    $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $voices = $speaker.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo }
    $voice = $voices | Where-Object { $_.Name -eq $config.voice } | Select-Object -First 1
    if (-not $voice) {
        $voice = $voices | Where-Object { $_.Gender -eq 'Male' -and $_.Culture.Name -like 'en*' } |
            Select-Object -First 1
    }
    if ($voice) { $speaker.SelectVoice($voice.Name) }

    $closing = $reply.briefing_headline
    if (-not $closing) { $closing = 'Your briefing is on the dashboard.' }
    $speaker.Speak("$($reply.greeting_text) $closing")
    $speaker.Dispose()

    if ($reply.dashboard_url -match '^https?://') { Start-Process $reply.dashboard_url }
}
catch {
    # One line, no secrets: the exception message never holds the request headers.
    Write-GreeterLog $_.Exception.Message
}
