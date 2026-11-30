$ErrorActionPreference = 'Stop'
$tcpLockNames = @(
    'APP_ENV', 'DATABASE_URL', 'TEST_DATABASE_URL', 'TCP_LOCK_MQTT_ENABLED',
    'TCP_LOCK_MQTT_PORT', 'TCP_LOCK_MQTT_DEVICE_ID', 'TCP_LOCK_MQTT_BACKEND_PASSWORD',
    'TCP_LOCK_MQTT_DEVICE_PASSWORD', 'TCP_LOCK_MQTT_POLICY_KEY'
)
$tcpLockPrevious = @{}
foreach ($name in $tcpLockNames) {
    $tcpLockPrevious[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

try {
    . (Join-Path $PSScriptRoot 'mqtt-env.ps1') -Test
    $tcpLockPython = Join-Path $TcpLockRoot 'tcp-lock-Backend/.venv/Scripts/python.exe'
    Push-Location (Join-Path $TcpLockRoot 'tcp-lock-Backend')
    try {
        & $tcpLockPython -m ruff check app alembic tests '../tcp-lock-Simulator/src' '../tcp-lock-Simulator/tests'
        if ($LASTEXITCODE -ne 0) { throw 'Python lint failed.' }
        $env:TCP_LOCK_MQTT_ENABLED = '0'
        & $tcpLockPython -m pytest -m 'not mqtt' -q
        if ($LASTEXITCODE -ne 0) { throw 'Backend regression tests failed.' }

        $env:TCP_LOCK_MQTT_ENABLED = '1'
        & $tcpLockPython -m pytest -m mqtt -q -s
        if ($LASTEXITCODE -ne 0) { throw 'Real MQTT integration tests failed.' }
    } finally {
        Pop-Location
    }

    Push-Location (Join-Path $TcpLockRoot 'tcp-lock-Simulator')
    try {
        & $tcpLockPython -m pytest -q
        if ($LASTEXITCODE -ne 0) { throw 'Simulator offline tests failed.' }
    } finally {
        Pop-Location
    }
} finally {
    foreach ($name in $tcpLockNames) {
        [Environment]::SetEnvironmentVariable($name, $tcpLockPrevious[$name], 'Process')
    }
}
