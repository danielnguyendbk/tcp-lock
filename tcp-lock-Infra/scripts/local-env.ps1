$TcpLockRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$TcpLockConfig = Join-Path $TcpLockRoot '.env'
if (-not (Test-Path -LiteralPath $TcpLockConfig)) {
    throw 'Create .env from .env.example and set the local credentials.'
}

$TcpLockValues = @{}
foreach ($TcpLockLine in Get-Content -LiteralPath $TcpLockConfig) {
    if ($TcpLockLine -match '^(TCP_LOCK_DB_PASSWORD|TCP_LOCK_ADMIN_USERNAME|TCP_LOCK_ADMIN_PASSWORD|TCP_LOCK_WOKWI_ADMIN_PASSWORD|TCP_LOCK_(?:TEST_|WOKWI_|HW_)?MQTT_(?:BACKEND_PASSWORD|DEVICE_PASSWORD|POLICY_KEY))=(.+)$') {
        $TcpLockValues[$Matches[1]] = $Matches[2]
    }
}
if ($TcpLockValues.TCP_LOCK_DB_PASSWORD -notmatch '^[A-Za-z0-9_-]{24,128}$') {
    throw 'Set TCP_LOCK_DB_PASSWORD to a random URL-safe string of at least 24 characters.'
}
$env:APP_ENV = 'development'
$env:DATABASE_URL = 'postgresql+psycopg://tcp_lock:' + $TcpLockValues.TCP_LOCK_DB_PASSWORD + '@127.0.0.1:55432/tcp_lock'
$env:TEST_DATABASE_URL = 'postgresql+psycopg://tcp_lock:' + $TcpLockValues.TCP_LOCK_DB_PASSWORD + '@127.0.0.1:55434/tcp_lock_test'
