$ErrorActionPreference = 'Stop'
$tcpLockBuild = Join-Path $env:LOCALAPPDATA 'TcpLockM5'
if ($tcpLockBuild -match '\s') { throw 'The ESP-IDF build path requires a directory without spaces.' }
$tcpLockStage = Join-Path $tcpLockBuild 'project'
$tcpLockPython = Join-Path $tcpLockBuild 'venv/Scripts/python.exe'

New-Item -ItemType Directory -Force -Path $tcpLockStage | Out-Null
if (-not (Test-Path -LiteralPath $tcpLockPython)) {
    python -m venv (Join-Path $tcpLockBuild 'venv')
    if ($LASTEXITCODE -ne 0) { throw 'Creating the firmware build environment failed.' }
}
& $tcpLockPython -m pip install -r (Join-Path $PSScriptRoot 'requirements.lock')
if ($LASTEXITCODE -ne 0) { throw 'Installing PlatformIO failed.' }
$tcpLockStagedDefaults = Join-Path $tcpLockStage 'sdkconfig.defaults'
$tcpLockGeneratedConfig = Join-Path $tcpLockStage 'sdkconfig.wokwi-esp32'
if ((Test-Path -LiteralPath $tcpLockStagedDefaults) -and (Test-Path -LiteralPath $tcpLockGeneratedConfig) -and
    ((Get-FileHash -LiteralPath $tcpLockStagedDefaults).Hash -ne (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'sdkconfig.defaults')).Hash)) {
    Remove-Item -LiteralPath $tcpLockGeneratedConfig
}
foreach ($file in @('platformio.ini', 'partitions.csv', 'sdkconfig.defaults', 'CMakeLists.txt')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination $tcpLockStage -Force
}
foreach ($directory in @('src', 'include')) {
    $source = Join-Path $PSScriptRoot $directory
    $destination = Join-Path $tcpLockStage $directory
    New-Item -ItemType Directory -Force -Path $destination | Out-Null
    Get-ChildItem -LiteralPath $source -File | Where-Object Name -ne '.gitkeep' | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $destination -Force
    }
}

Push-Location $tcpLockStage
try {
    & $tcpLockPython -m platformio run -e wokwi-esp32
    if ($LASTEXITCODE -ne 0) { throw 'ESP32 firmware build failed.' }
} finally {
    Pop-Location
}
$tcpLockBuildOutput = Join-Path $tcpLockStage '.pio/build/wokwi-esp32'
$tcpLockOutput = Join-Path $PSScriptRoot '.pio/build/wokwi-esp32'
New-Item -ItemType Directory -Force -Path $tcpLockOutput | Out-Null
foreach ($file in @('firmware.bin', 'firmware.elf', 'bootloader.bin', 'partitions.bin')) {
    Copy-Item -LiteralPath (Join-Path $tcpLockBuildOutput $file) -Destination $tcpLockOutput -Force
}
Write-Output "Wokwi artifacts copied to $tcpLockOutput"
