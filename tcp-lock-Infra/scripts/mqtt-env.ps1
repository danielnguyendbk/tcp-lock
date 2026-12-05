param([switch]$Test)
. (Join-Path $PSScriptRoot 'local-env.ps1')

$tcpLockMqttPrefix = 'TCP_LOCK_MQTT_'
$env:TCP_LOCK_MQTT_PORT = '18884'
$env:TCP_LOCK_MQTT_DEVICE_ID = 'SIM-001'
if ($Test) {
    $tcpLockMqttPrefix = 'TCP_LOCK_TEST_MQTT_'
    $env:TCP_LOCK_MQTT_PORT = '18885'
    $env:TCP_LOCK_MQTT_DEVICE_ID = 'SIM-TEST'
    $env:DATABASE_URL = $env:TEST_DATABASE_URL
    $env:APP_ENV = 'test'
}
foreach ($tcpLockSuffix in @('BACKEND_PASSWORD', 'DEVICE_PASSWORD', 'POLICY_KEY')) {
    $tcpLockMqttValue = $TcpLockValues[$tcpLockMqttPrefix + $tcpLockSuffix]
    if ($tcpLockMqttValue -notmatch '^[A-Za-z0-9_-]{24,128}$') {
        throw 'Run python tcp-lock-Infra/scripts/init-m4-env.py to provision MQTT credentials.'
    }
    Set-Item -LiteralPath ('Env:TCP_LOCK_MQTT_' + $tcpLockSuffix) -Value $tcpLockMqttValue
}
$env:TCP_LOCK_MQTT_ENABLED = '1'
