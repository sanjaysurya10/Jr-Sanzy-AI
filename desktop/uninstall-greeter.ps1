# Removes the scheduled task and the stored key (FR-DESK-6).
Unregister-ScheduledTask -TaskName 'Jr Sanzy Greeter' -Confirm:$false -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:APPDATA 'JrSanzy\key.xml') -ErrorAction SilentlyContinue
Write-Host 'Removed. Revoke the API key in Settings too.'
