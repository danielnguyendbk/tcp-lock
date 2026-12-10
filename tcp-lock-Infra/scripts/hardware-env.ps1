$TcpLockRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$TcpLockConfig = Join-Path $TcpLockRoot '.env'
if (-not (Test-Path -LiteralPath $TcpLockConfig -PathType Leaf)) {
    throw 'Create .env and run python tcp-lock-Infra/scripts/init-hardware-env.py.'
}

$TcpLockHardware = @{}
foreach ($line in Get-Content -LiteralPath $TcpLockConfig) {
    if ($line -match '^TCP_LOCK_HARDWARE_(DB_PASSWORD|MQTT_BACKEND_PASSWORD|MQTT_DEVICE_PASSWORD|MQTT_POLICY_KEY|ADMIN_PASSWORD)=(.*)$') {
        $TcpLockHardware[$Matches[1]] = $Matches[2]
    }
}
foreach ($key in 'DB_PASSWORD', 'MQTT_BACKEND_PASSWORD', 'MQTT_DEVICE_PASSWORD', 'MQTT_POLICY_KEY', 'ADMIN_PASSWORD') {
    if ($TcpLockHardware[$key] -notmatch '^[A-Za-z0-9_-]{24,128}$' -or $TcpLockHardware[$key].StartsWith('CHANGE_ME')) {
        throw 'Run python tcp-lock-Infra/scripts/init-hardware-env.py to provision hardware credentials.'
    }
}

$env:APP_ENV = 'development'
$env:DATABASE_URL = 'postgresql+psycopg://tcp_lock:' + $TcpLockHardware.DB_PASSWORD + '@127.0.0.1:55436/tcp_lock_hardware'
$env:TCP_LOCK_MQTT_HOST = '127.0.0.1'
$env:TCP_LOCK_MQTT_PORT = '18886'
$env:TCP_LOCK_MQTT_DEVICE_ID = 'ESP32-001'
$env:TCP_LOCK_MQTT_ENABLED = '1'
$env:TCP_LOCK_MQTT_BACKEND_PASSWORD = $TcpLockHardware.MQTT_BACKEND_PASSWORD
$env:TCP_LOCK_MQTT_DEVICE_PASSWORD = $TcpLockHardware.MQTT_DEVICE_PASSWORD
$env:TCP_LOCK_MQTT_POLICY_KEY = $TcpLockHardware.MQTT_POLICY_KEY
Remove-Item Env:TCP_LOCK_MQTT_CA_FILE, Env:TCP_LOCK_HEARTBEAT_TTL -ErrorAction SilentlyContinue
