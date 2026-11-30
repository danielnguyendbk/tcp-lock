#!/bin/sh
set -eu
umask 077
: "${MQTT_DEVICE_ID:?}" "${MQTT_BACKEND_PASSWORD:?}" "${MQTT_DEVICE_PASSWORD:?}"
case "$MQTT_DEVICE_ID" in *[!A-Za-z0-9_-]*|backend|'') exit 1;; esac
printf '%s:%s\n%s:%s\n' backend "$MQTT_BACKEND_PASSWORD" "$MQTT_DEVICE_ID" "$MQTT_DEVICE_PASSWORD" > /run/tcp-lock/passwords
mosquitto_passwd -U /run/tcp-lock/passwords
cp /etc/tcp-lock/acl /run/tcp-lock/acl
chown mosquitto:mosquitto /run/tcp-lock /run/tcp-lock/passwords /run/tcp-lock/acl
chmod 0750 /run/tcp-lock
chmod 0600 /run/tcp-lock/passwords /run/tcp-lock/acl
unset MQTT_BACKEND_PASSWORD MQTT_DEVICE_PASSWORD
exec mosquitto -c /etc/tcp-lock/mosquitto.conf
