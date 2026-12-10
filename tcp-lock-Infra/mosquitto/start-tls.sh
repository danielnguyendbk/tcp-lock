#!/bin/sh
set -eu
install -o mosquitto -g mosquitto -m 0600 /etc/tcp-lock/roles.json /run/tcp-lock/roles.json
for file in server.pem expired.pem server.key; do
    install -o mosquitto -g mosquitto -m 0600 "/etc/tcp-lock/listeners/$file" "/run/tcp-lock/$file"
done
exec mosquitto -c /etc/tcp-lock/mosquitto.conf
