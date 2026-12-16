param([ValidateSet('wokwi-esp32', 'wokwi-as608', 'hardware-esp32')][string]$Target = 'wokwi-esp32')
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
$tcpLockGeneratedConfig = Join-Path $tcpLockStage "sdkconfig.$Target"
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
    & $tcpLockPython -m platformio run -e $Target
    if ($LASTEXITCODE -ne 0) { throw 'ESP32 firmware build failed.' }
    $tcpLockImages = ".pio/build/$Target"
    $tcpLockLayout = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'wokwi/flasher_args.json') | ConvertFrom-Json
    $tcpLockMergeArgs = foreach ($entry in $tcpLockLayout.flash_files.PSObject.Properties) {
        $entry.Name
        Join-Path $tcpLockImages ([IO.Path]::GetFileName($entry.Value))
    }
    & $tcpLockPython -m platformio pkg exec -p tool-esptoolpy -- esptool.py --chip esp32 merge_bin -o "$tcpLockImages/firmware.merged.bin" --flash_mode dio --flash_size 4MB @tcpLockMergeArgs
    if ($LASTEXITCODE -ne 0) { throw 'Merging the Wokwi Web flash image failed.' }
} finally {
    Pop-Location
}
$tcpLockBuildOutput = Join-Path $tcpLockStage ".pio/build/$Target"
$tcpLockOutput = Join-Path $PSScriptRoot ".pio/build/$Target"
New-Item -ItemType Directory -Force -Path $tcpLockOutput | Out-Null
foreach ($file in @('firmware.bin', 'firmware.merged.bin', 'firmware.elf', 'bootloader.bin', 'partitions.bin')) {
    Copy-Item -LiteralPath (Join-Path $tcpLockBuildOutput $file) -Destination $tcpLockOutput -Force
}
if ($Target -eq 'wokwi-as608') {
    $wokwiCli = Join-Path $tcpLockBuild 'tools/wokwi-cli.exe'
    if (-not (Test-Path -LiteralPath $wokwiCli)) {
        $cmd = Get-Command wokwi-cli -ErrorAction SilentlyContinue
        if ($cmd) { $wokwiCli = $cmd.Source }
    }
    if (-not (Test-Path -LiteralPath $wokwiCli)) {
        throw 'wokwi-cli is required to compile the AS608 Wokwi custom chip.'
    }
    $chipSource = Join-Path $PSScriptRoot 'wokwi/as608/as608.chip.c'
    $chipOutput = Join-Path $tcpLockOutput 'as608.chip.wasm'
    & $wokwiCli chip compile $chipSource -o $chipOutput
    if ($LASTEXITCODE -ne 0) { throw 'Compiling AS608 Wokwi custom chip failed.' }
}
Write-Output "Wokwi artifacts copied to $tcpLockOutput"
