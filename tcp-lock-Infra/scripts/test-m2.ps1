$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'local-env.ps1')

$tcpLockPreviousDb = $env:DATABASE_URL
$tcpLockPreviousEnv = $env:APP_ENV
$tcpLockPreviousUser = $env:TCP_LOCK_ADMIN_USERNAME
$tcpLockPreviousPassword = $env:TCP_LOCK_ADMIN_PASSWORD
try {
    Push-Location (Join-Path $TcpLockRoot 'tcp-lock-Backend')
    try {
        $tcpLockPython = '.\.venv\Scripts\python.exe'
        & $tcpLockPython -m ruff check app alembic tests
        if ($LASTEXITCODE -ne 0) { throw 'Backend lint failed.' }
        & $tcpLockPython -m pytest -q
        if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL integration tests failed.' }

        $env:DATABASE_URL = $env:TEST_DATABASE_URL
        $env:APP_ENV = 'test'
        $env:TCP_LOCK_ADMIN_USERNAME = 'ui-' + (& $tcpLockPython -c 'from uuid import uuid4; print(uuid4().hex)')
        $env:TCP_LOCK_ADMIN_PASSWORD = & $tcpLockPython -c 'from secrets import token_urlsafe; print(token_urlsafe(24))'
        & $tcpLockPython -m app.cli create-admin $env:TCP_LOCK_ADMIN_USERNAME
        if ($LASTEXITCODE -ne 0) { throw 'Creating the test admin failed.' }
    } finally {
        Pop-Location
    }

    Push-Location (Join-Path $TcpLockRoot 'tcp-lock-Frontend')
    try {
        npm.cmd run build:api
        if ($LASTEXITCODE -ne 0) { throw 'API frontend build failed.' }
        npm.cmd run test:ui:api
        if ($LASTEXITCODE -ne 0) { throw 'Chrome API integration test failed.' }
    } finally {
        Pop-Location
    }
} finally {
    $env:DATABASE_URL = $tcpLockPreviousDb
    $env:APP_ENV = $tcpLockPreviousEnv
    $env:TCP_LOCK_ADMIN_USERNAME = $tcpLockPreviousUser
    $env:TCP_LOCK_ADMIN_PASSWORD = $tcpLockPreviousPassword
}
