param([switch] $ReadChip)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$private = Join-Path $env:LOCALAPPDATA 'TCP-Lock/FirmwareBackups'
$meta = Get-Content -Raw -LiteralPath (Join-Path $private 'original-20261210-173457-ca71cb48.json') | ConvertFrom-Json
$expected = '518530df80eb2e3a943a9377f0474b3bcd1884f827ae05e55409e89f7cbe1a47'
foreach ($name in @($meta.read1, $meta.read2)) {
    if ($name -ne (Split-Path -Leaf $name)) { throw 'Invalid backup path.' }
    $file = Get-Item -LiteralPath (Join-Path $private $name)
    if ($file.Length -ne 4194304 -or (Get-FileHash -LiteralPath $file.FullName).Hash -ne $expected) {
        throw 'Backup length or hash mismatch.'
    }
}
if ($meta.read1 -eq $meta.read2) { throw 'Expected two distinct backup files.' }

$art = Join-Path $root 'firmware/esp32-arduino/integrated/build/final-artifacts'
$manifest = Get-Content -LiteralPath (Join-Path $art 'SHA256SUMS')
if ($manifest.Count -ne 4) { throw 'Unexpected manifest length.' }
foreach ($name in @('bootloader.bin','partition-table.bin','tcp_lock_integrated.bin','tcp_lock_integrated.elf')) {
    $line = @($manifest | Where-Object { $_ -match ('^[0-9a-f]{64}  ' + [regex]::Escape($name) + '$') })
    if ($line.Count -ne 1 -or (Get-FileHash -LiteralPath (Join-Path $art $name)).Hash -ne $line[0].Substring(0,64)) {
        throw "Artifact hash mismatch: $name"
    }
}
$argsFile = Get-Content -Raw -LiteralPath (Join-Path $art 'flasher_args.json') | ConvertFrom-Json
if ($argsFile.bootloader.offset -ne '0x1000' -or $argsFile.'partition-table'.offset -ne '0x8000' -or
    $argsFile.app.offset -ne '0x10000' -or $argsFile.flash_settings.flash_size -ne '4MB' -or
    $argsFile.flash_settings.flash_mode -ne 'dio' -or $argsFile.flash_settings.flash_freq -ne '40m') {
    throw 'Unexpected flash offsets or settings.'
}
$table = @(Get-Content -LiteralPath (Join-Path $art 'partitions.decoded.txt') | Where-Object { $_ -and $_ -notmatch '^#' })
$expectedTable = @('factory,app,factory,0x10000,1280K,','nvs,data,nvs,0x150000,24K,','iotdata,data,nvs,0x156000,192K,','provision,data,nvs,0x186000,32K,')
if (Compare-Object $table $expectedTable) { throw 'Unexpected decoded table.' }

if ($ReadChip) {
    $pnp = Get-PnpDevice -PresentOnly -Class Ports | Where-Object FriendlyName -Like '*(COM3)*'
    if (@($pnp).Count -ne 1 -or $pnp.Status -ne 'OK' -or $pnp.InstanceId -notmatch 'VID_1A86&PID_7523') {
        throw 'COM3 does not match the hardware profile.'
    }
    $esp = Join-Path $env:LOCALAPPDATA 'Arduino15/packages/esp32/tools/esptool_py/4.5.1/esptool.exe'
    $info = & $esp --chip esp32 --port COM3 --baud 115200 --no-stub flash_id
    if ($LASTEXITCODE -ne 0 -or ($info -join ' ') -notmatch 'ESP32-D0WD-V3.*Manufacturer: 68.*Device: 4016.*Detected flash size: 4MB') {
        throw 'Unexpected ESP32 or flash ID.'
    }
    Write-Output 'Read-only chip check passed.'
}
Write-Output 'Backup and artifact verification passed. No flash or erase performed.'
