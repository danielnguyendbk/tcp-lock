[CmdletBinding()]
param(
    [switch]$EnableAI,
    [ValidateSet('video_file', 'image_sequence', 'synthetic_events', 'esp32_cam')]
    [string]$CameraSource = 'video_file',
    [string]$CameraUrl = '',
    [switch]$Lan,
    [switch]$Tunnel,
    [switch]$NoBrowser,
    [ValidateRange(1024, 65535)][int]$BackendPort = 18080,
    [ValidateRange(1024, 65535)][int]$FrontendPort = 5174
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
. (Join-Path $root 'tcp-lock-Infra\scripts\local-env.ps1')

$bindHost = if ($Lan) { '0.0.0.0' } else { '127.0.0.1' }
$python = Join-Path $root 'tcp-lock-Backend\.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw "Backend Python venv not found at $python."
}

$composeFile = Join-Path $root 'tcp-lock-Infra\compose.yaml'
& docker compose -f $composeFile up -d postgres mosquitto
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed to start postgres/mosquitto.' }

$env:AI_ENABLED = if ($EnableAI) { 'true' } else { 'false' }
$env:CAMERA_SOURCE = $CameraSource
if ($CameraUrl) { $env:CAMERA_URL = $CameraUrl }
if ($EnableAI) {
    $env:PERSON_DETECTION_ENABLED = 'true'
    $env:LOITERING_ENABLED = 'true'
    $env:TAILGATING_ENABLED = 'true'
    $env:FACE_VERIFICATION_ENABLED = 'true'
}

Push-Location (Join-Path $root 'tcp-lock-Backend')
try {
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Alembic upgrade head failed.' }
} finally {
    Pop-Location
}

$env:TCP_LOCK_API_TARGET = "http://127.0.0.1:$BackendPort"
$apiProc = Start-Process -FilePath $python `
    -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', $bindHost, '--port', "$BackendPort") `
    -WorkingDirectory (Join-Path $root 'tcp-lock-Backend') `
    -PassThru

$viteProc = Start-Process -FilePath 'cmd.exe' `
    -ArgumentList @('/c', 'npm.cmd', 'run', 'dev:api', '--', '--host', $bindHost, '--port', "$FrontendPort") `
    -WorkingDirectory (Join-Path $root 'tcp-lock-Frontend') `
    -PassThru

Write-Output "Backend PID:  $($apiProc.Id) -> http://${bindHost}:$BackendPort"
Write-Output "Frontend PID: $($viteProc.Id) -> http://${bindHost}:$FrontendPort"
Write-Output "AI_ENABLED:   $($env:AI_ENABLED) ($CameraSource)"
if ($Lan) {
    Write-Output 'LAN mode enabled for authenticated Web UI/API only; PostgreSQL & Mosquitto remain bound to 127.0.0.1.'
}
if ($Tunnel) {
    Write-Output "Tunnel manual command (do not expose DB/MQTT ports): cloudflared tunnel --url http://127.0.0.1:$FrontendPort"
}
if (!$NoBrowser) {
    Start-Process "http://127.0.0.1:$FrontendPort/ai"
}

