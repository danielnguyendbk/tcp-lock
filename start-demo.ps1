[CmdletBinding()]
param(
    [string]$BrokerHostName,
    [string]$BrokerCaFile,
    [ValidateRange(1, 65535)][int]$BrokerPort = 8883,
    [uri]$WokwiUrl = 'https://wokwi.com/projects/305457271083631168',
    [switch]$LocalBroker,
    [switch]$Hardware,
    [switch]$Build,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$project = $PSScriptRoot
$envFile = Join-Path $project '.env'
$dotenv = @{}
if (Test-Path -LiteralPath $envFile) {
    foreach ($line in Get-Content -LiteralPath $envFile) {
        if ($line -match '^\s*#') { continue }
        if ($line -match '^\s*([A-Za-z0-9_]+)=(.*)\s*$') {
            $dotenv[$matches[1]] = $matches[2].Trim()
        }
    }
}

$target = if ($Hardware) { 'hardware-esp32' } else { 'wokwi-esp32' }
$mergedBin = Join-Path $project "tcp-lock-Firmware\.pio\build\$target\firmware.merged.bin"
if ($Build -or !(Test-Path -LiteralPath $mergedBin)) {
    & (Join-Path $project 'tcp-lock-Firmware\build.ps1') -Target $target
    if ($LASTEXITCODE) { throw "Firmware build failed for target $target." }
}

if (!$LocalBroker) {
    if (!$BrokerHostName -and $dotenv.ContainsKey('TCP_LOCK_MQTT_HOST')) {
        $BrokerHostName = $dotenv['TCP_LOCK_MQTT_HOST']
    }
    if (!$BrokerCaFile -and $dotenv.ContainsKey('TCP_LOCK_MQTT_CA_FILE')) {
        $BrokerCaFile = $dotenv['TCP_LOCK_MQTT_CA_FILE']
    }
    if ($PSBoundParameters.ContainsKey('BrokerPort') -eq $false -and $dotenv.ContainsKey('TCP_LOCK_MQTT_PORT') -and $dotenv['TCP_LOCK_MQTT_PORT']) {
        $BrokerPort = [int]$dotenv['TCP_LOCK_MQTT_PORT']
    }
    if (!$BrokerHostName -or !$BrokerCaFile) {
        throw 'Cloud TLS mode requires TCP_LOCK_MQTT_HOST and TCP_LOCK_MQTT_CA_FILE in .env (or -BrokerHostName/-BrokerCaFile), or pass -LocalBroker for loopback Mosquitto.'
    }
    if (!(Split-Path -Path $BrokerCaFile -IsAbsolute)) {
        $BrokerCaFile = Join-Path $project $BrokerCaFile
    }
}

$invokeArgs = @{
    WokwiUrl  = $WokwiUrl
    NoBrowser = [bool]$NoBrowser
    Hardware  = [bool]$Hardware
}
if (!$LocalBroker) {
    $invokeArgs['BrokerHostName'] = $BrokerHostName
    $invokeArgs['BrokerCaFile'] = $BrokerCaFile
    $invokeArgs['BrokerPort'] = $BrokerPort
}

& (Join-Path $project 'tcp-lock-Infra\scripts\start-wokwi-demo.ps1') @invokeArgs

Write-Output "Web App:  http://127.0.0.1:5175/"
if (!$Hardware) {
    Write-Output "Wokwi:    $($WokwiUrl.AbsoluteUri)"
    Write-Output "Diagram:  tcp-lock-Firmware/diagram.json"
    Write-Output "Firmware: tcp-lock-Firmware/.pio/build/$target/firmware.merged.bin"
    if (!$LocalBroker) {
        Write-Output "Wokwi Serial provision: provision <TCP_LOCK_WOKWI_MQTT_DEVICE_PASSWORD> <TCP_LOCK_WOKWI_MQTT_POLICY_KEY> mqtts://${BrokerHostName}:$BrokerPort"
    } else {
        Write-Output "Wokwi Serial provision: provision <TCP_LOCK_WOKWI_MQTT_DEVICE_PASSWORD> <TCP_LOCK_WOKWI_MQTT_POLICY_KEY>"
    }
}
