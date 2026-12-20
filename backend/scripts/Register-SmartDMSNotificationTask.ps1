param(
    [Parameter(Mandatory = $true)]
    [ValidateScript({ Test-Path $_ -PathType Container })]
    [string]$BackendPath,

    [string]$PythonPath,

    [string]$TaskName = "SmartDMS Notification Worker"
)

$ErrorActionPreference = "Stop"
$BackendPath = (Resolve-Path $BackendPath).Path
if ([string]::IsNullOrWhiteSpace($PythonPath)) {
    $PythonPath = Join-Path $BackendPath ".venv\Scripts\python.exe"
}
$WorkerModule = Join-Path $BackendPath "app\notification_worker.py"

if (-not (Test-Path $WorkerModule -PathType Leaf)) {
    throw "Notification worker not found: $WorkerModule"
}
if (-not (Test-Path $PythonPath -PathType Leaf)) {
    throw "Python executable not found: $PythonPath"
}

$action = New-ScheduledTaskAction -Execute $PythonPath -Argument "-m app.notification_worker --once" -WorkingDirectory $BackendPath
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description "Generate idempotent SmartDMS in-app task and DAK reminders every 15 minutes." -Force | Out-Null

Write-Host "Registered '$TaskName'. It runs every 15 minutes while this user is signed in."
Write-Host "Run it once now with: Start-ScheduledTask -TaskName '$TaskName'"
