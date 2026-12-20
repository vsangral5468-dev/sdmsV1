param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^https?://')]
    [string]$ApiBaseUrl,
    [string]$ExePath = (Join-Path $PSScriptRoot "SmartDMSOfficeBridge.exe")
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $ExePath -PathType Leaf)) {
    throw "SmartDMSOfficeBridge.exe was not found at '$ExePath'. Download the Windows build artifact and place it beside this script."
}

$installDir = Join-Path $env:LOCALAPPDATA "Programs\SmartDMSOfficeBridge"
$configDir = Join-Path $env:LOCALAPPDATA "SmartDMSOfficeBridge"
New-Item -ItemType Directory -Force -Path $installDir, $configDir | Out-Null
Copy-Item -LiteralPath $ExePath -Destination (Join-Path $installDir "SmartDMSOfficeBridge.exe") -Force

$config = @{ api_base = $ApiBaseUrl.TrimEnd("/") } | ConvertTo-Json
Set-Content -LiteralPath (Join-Path $configDir "config.json") -Value $config -Encoding UTF8

$commandKey = "HKCU:\Software\Classes\smartdms\shell\open\command"
New-Item -Path $commandKey -Force | Out-Null
$exe = Join-Path $installDir "SmartDMSOfficeBridge.exe"
Set-Item -Path $commandKey -Value ('"' + $exe + '" "%1"')
New-Item -Path "HKCU:\Software\Classes\smartdms" -Force | Out-Null
Set-Item -Path "HKCU:\Software\Classes\smartdms" -Value "URL:SmartDMS Office Bridge"
Set-ItemProperty -Path "HKCU:\Software\Classes\smartdms" -Name "URL Protocol" -Value ""

Write-Host "SmartDMS Office Bridge installed for this Windows user."
Write-Host "API: $ApiBaseUrl"
Write-Host "Restart Chrome/Edge if SmartDMS was already open."
