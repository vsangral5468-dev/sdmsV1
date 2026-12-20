
$ErrorActionPreference = "Stop"

$file = Join-Path (Get-Location) "backend\app\config.py"
if (-not (Test-Path $file)) {
    throw "Cannot find backend\app\config.py. Run this from E:\SmartDMS."
}

$source = Get-Content $file -Raw
$anchor = '    app_name: str = "SmartDMS"'
$addition = @'
    app_name: str = "SmartDMS"

    # JWT authentication
    smartdms_jwt_secret: str = Field(
        default="",
        validation_alias=AliasChoices("SMARTDMS_JWT_SECRET"),
    )
'@

if ($source.Contains("smartdms_jwt_secret")) {
    Write-Host "JWT setting already exists. No changes made." -ForegroundColor Yellow
    exit 0
}

if (-not $source.Contains($anchor)) {
    throw "Expected config section not found. No changes made."
}

$backup = "$file.bak_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
Copy-Item $file $backup

try {
    $updated = $source.Replace($anchor, $addition)
    Set-Content -Path $file -Value $updated -Encoding UTF8

    python -m py_compile $file
    if ($LASTEXITCODE -ne 0) {
        throw "Python syntax validation failed."
    }

    Write-Host "JWT config patch applied." -ForegroundColor Green
    Write-Host "Backup: $backup"
}
catch {
    Copy-Item $backup $file -Force
    throw
}
