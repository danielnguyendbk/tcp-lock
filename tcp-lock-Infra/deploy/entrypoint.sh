#!/bin/sh
set -eu

: "${DATABASE_URL:?DATABASE_URL is required}"
export APP_ENV="${APP_ENV:-production}"
export APP_TIMEZONE="${APP_TIMEZONE:-Asia/Ho_Chi_Minh}"
export PORT="${PORT:-8080}"

if [ "${TCP_LOCK_MQTT_ENABLED:-0}" = "1" ]; then
    : "${TCP_LOCK_MQTT_HOST:?TCP_LOCK_MQTT_HOST is required when MQTT is enabled}"
    : "${TCP_LOCK_MQTT_BACKEND_PASSWORD:?TCP_LOCK_MQTT_BACKEND_PASSWORD is required}"
    : "${TCP_LOCK_MQTT_POLICY_KEY:?TCP_LOCK_MQTT_POLICY_KEY is required}"
    export TCP_LOCK_MQTT_PORT="${TCP_LOCK_MQTT_PORT:-8883}"
    export TCP_LOCK_MQTT_DEVICE_ID="${TCP_LOCK_MQTT_DEVICE_ID:-ESP32-001}"
    export TCP_LOCK_MQTT_CA_FILE="${TCP_LOCK_MQTT_CA_FILE:-/etc/ssl/certs/ca-certificates.crt}"
fi

cd /app/backend
if [ "${TCP_LOCK_RUN_MIGRATIONS:-0}" = "1" ]; then
    alembic upgrade head
fi

uvicorn app.main:app --host 127.0.0.1 --port 18080 --proxy-headers --forwarded-allow-ips='127.0.0.1' &
API_PID=$!

caddy run --config /etc/caddy/Caddyfile --adapter caddyfile &
CADDY_PID=$!

cleanup() {
    kill -TERM "$API_PID" "$CADDY_PID" 2>/dev/null || true
    wait "$API_PID" "$CADDY_PID" 2>/dev/null || true
}
trap cleanup INT TERM

while kill -0 "$API_PID" 2>/dev/null && kill -0 "$CADDY_PID" 2>/dev/null; do
    sleep 1
done

cleanup
exit 1

