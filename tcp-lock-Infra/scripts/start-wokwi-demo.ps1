[CmdletBinding()]
param(
    [string]$BrokerHostName,
    [string]$BrokerCaFile,
    [ValidateRange(1, 65535)][int]$BrokerPort = 8883,
    [uri]$WokwiUrl = 'https://wokwi.com/projects/305457271083631168',
    [switch]$NoBrowser,
    [switch]$Hardware
)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$backend = Join-Path $project 'tcp-lock-Backend'
$frontend = Join-Path $project 'tcp-lock-Frontend'
$python = Join-Path $backend '.venv/Scripts/python.exe'
$vite = Join-Path $frontend 'node_modules/vite/bin/vite.js'
$apiUrl = 'http://127.0.0.1:18082'
$webUrl = 'http://127.0.0.1:5175'
if (!$WokwiUrl.IsAbsoluteUri -or $WokwiUrl.Scheme -ne 'https' -or
    $WokwiUrl.Host -ne 'wokwi.com' -or $WokwiUrl.AbsolutePath -notmatch '^/projects/\d+$') {
    throw 'WokwiUrl must be an HTTPS Wokwi project URL.'
}
if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $vite)) {
    throw 'Install the backend requirements.lock and run npm ci in tcp-lock-Frontend first.'
}
if ([bool]$BrokerHostName -ne [bool]$BrokerCaFile) {
    throw 'Cloud mode requires BrokerHostName and BrokerCaFile.'
}
if ($Hardware -and !$BrokerHostName) { throw 'Hardware mode requires an authenticated TLS broker.' }
if ($BrokerHostName -and [uri]::CheckHostName($BrokerHostName) -ne [UriHostNameType]::Dns) {
    throw 'Use the DNS hostname from the broker console.'
}
if ($BrokerCaFile) { $BrokerCaFile = (Resolve-Path -LiteralPath $BrokerCaFile).Path }

function Test-LoopbackPort([int]$Port) {
    $socket = [Net.Sockets.TcpClient]::new()
    try { $socket.Connect('127.0.0.1', $Port); return $true }
    catch [Net.Sockets.SocketException] { return $false }
    finally { $socket.Dispose() }
}

function Wait-DemoHealth([string]$Uri, [Diagnostics.Process]$Process) {
    $deadline = [DateTime]::UtcNow.AddSeconds(35)
    do {
        if ($Process.HasExited) { throw "Process $($Process.Id) exited. Check the logs." }
        try {
            $result = Invoke-RestMethod -Uri $Uri -TimeoutSec 2
            if ($result.status -eq 'ok') { return }
        } catch { Start-Sleep -Milliseconds 350 }
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "Timed out waiting for $Uri."
}

foreach ($port in @(18082, 5175)) {
    if (Test-LoopbackPort $port) { throw "Port $port is in use. Close the existing demo instance before starting another." }
}

$names = @('APP_ENV', 'DATABASE_URL', 'TEST_DATABASE_URL', 'TCP_LOCK_ADMIN_PASSWORD',
    'TCP_LOCK_MQTT_HOST', 'TCP_LOCK_MQTT_PORT', 'TCP_LOCK_MQTT_CA_FILE', 'TCP_LOCK_MQTT_DEVICE_ID',
    'TCP_LOCK_MQTT_BACKEND_PASSWORD', 'TCP_LOCK_MQTT_DEVICE_PASSWORD', 'TCP_LOCK_MQTT_POLICY_KEY',
    'TCP_LOCK_MQTT_ENABLED', 'TCP_LOCK_MQTT_TRACE', 'TCP_LOCK_PACKET_SKEW',
    'TCP_LOCK_API_TARGET', 'VITE_TCP_LOCK_DOOR_ID')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$logs = Join-Path $project ('output/playwright/m5-demo/' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$null = New-Item -ItemType Directory -Path $logs -Force
$started = @()
Push-Location $project
try {
    & $python 'tcp-lock-Infra/scripts/init-m4-env.py'
    if ($LASTEXITCODE) { throw 'Could not initialize local credentials.' }
    $services = @('postgres-wokwi')
    if (!$BrokerHostName) { $services += 'mosquitto-wokwi' }
    docker compose --env-file .env -f tcp-lock-Infra/compose.yaml --profile wokwi up -d --wait @services
    if ($LASTEXITCODE) { throw 'Could not start the Wokwi Compose profile. Check Docker Desktop.' }
    . (Join-Path $PSScriptRoot 'mqtt-env.ps1') -Wokwi

    Set-Location $backend
    & $python -m alembic upgrade head
    if ($LASTEXITCODE) { throw 'Wokwi database migration failed.' }
    $registryArgs = @()
    if ($Hardware) { $registryArgs += '--hardware' }
    & $python -m app.mqtt.wokwi_registry @registryArgs
    if ($LASTEXITCODE) { throw 'Wokwi registry initialization failed.' }
    $env:TCP_LOCK_ADMIN_PASSWORD = $TcpLockValues.TCP_LOCK_WOKWI_ADMIN_PASSWORD
    & $python -m app.cli create-admin admin
    if ($LASTEXITCODE) { throw 'Wokwi admin initialization failed.' }
    Remove-Item Env:TCP_LOCK_ADMIN_PASSWORD
    Remove-Item Env:TCP_LOCK_MQTT_DEVICE_PASSWORD
    if ($Hardware) {
        $env:TCP_LOCK_MQTT_DEVICE_ID = 'ESP32-AS608'
        foreach ($suffix in @('BACKEND_PASSWORD', 'DEVICE_PASSWORD', 'POLICY_KEY')) {
            $value = $TcpLockValues['TCP_LOCK_HW_MQTT_' + $suffix]
            if ($value -notmatch '^[A-Za-z0-9_-]{24,128}$') {
                throw 'Set separate TCP_LOCK_HW_MQTT_* credentials in .env.'
            }
        }
        $env:TCP_LOCK_MQTT_BACKEND_PASSWORD = $TcpLockValues.TCP_LOCK_HW_MQTT_BACKEND_PASSWORD
        $env:TCP_LOCK_MQTT_POLICY_KEY = $TcpLockValues.TCP_LOCK_HW_MQTT_POLICY_KEY
    }

    $env:TCP_LOCK_MQTT_HOST = '127.0.0.1'
    [Environment]::SetEnvironmentVariable('TCP_LOCK_MQTT_CA_FILE', $null, 'Process')
    if ($BrokerHostName) {
        $env:TCP_LOCK_MQTT_HOST = $BrokerHostName
        $env:TCP_LOCK_MQTT_PORT = [string]$BrokerPort
        $env:TCP_LOCK_MQTT_CA_FILE = $BrokerCaFile
    }
    $env:TCP_LOCK_MQTT_TRACE = '1'
    $env:TCP_LOCK_PACKET_SKEW = if ($Hardware) { '5' } else { '15' }
    $api = Start-Process $python -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 18082' -WorkingDirectory $backend -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'api.stdout.log') -RedirectStandardError (Join-Path $logs 'api.stderr.log')
    $started += $api
    Wait-DemoHealth "$apiUrl/api/health" $api

    foreach ($name in @('DATABASE_URL', 'TEST_DATABASE_URL', 'TCP_LOCK_MQTT_BACKEND_PASSWORD', 'TCP_LOCK_MQTT_POLICY_KEY')) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    $env:TCP_LOCK_API_TARGET = $apiUrl
    $env:VITE_TCP_LOCK_DOOR_ID = if ($Hardware) { 'DOOR-HW' } else { 'DOOR-WOKWI' }
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    $web = Start-Process $node -ArgumentList 'node_modules/vite/bin/vite.js --mode api --host 127.0.0.1 --port 5175 --strictPort' -WorkingDirectory $frontend -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'web.stdout.log') -RedirectStandardError (Join-Path $logs 'web.stderr.log')
    $started += $web
    Wait-DemoHealth "$webUrl/api/health" $web
    Write-Output "TCP-Lock demo $webUrl (API PID $($api.Id), Web PID $($web.Id))"
    Write-Output "Logs: $logs"
    if (!$NoBrowser) {
        Start-Process $webUrl
        if (!$Hardware) { Start-Process $WokwiUrl.AbsoluteUri }
    }
} catch {
    foreach ($process in $started) {
        if (!$process.HasExited) { Stop-Process -Id $process.Id -ErrorAction SilentlyContinue }
    }
    throw
} finally {
    Pop-Location
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
}
