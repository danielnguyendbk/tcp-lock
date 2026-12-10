"""Check the Lab TLS listener with Paho without sending telemetry or commands."""

import socket
import ssl
from hmac import compare_digest
from json import loads
from os import environ
from pathlib import Path
from uuid import uuid4

from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties

from app.core.database import database_url
from app.mqtt.bridge import Settings
from app.mqtt.hardware_probe import (
    DEVICE,
    REQUEST,
    RESPONSE,
    check,
    connect,
    device_state,
    publish,
    receive,
    subscribe,
)
from app.mqtt.wire import PREFIX, canonical, signed


def expect_certificate_error(port, name, ca, code, label):
    context = ssl.create_default_context(cafile=ca)
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=5) as raw:
            with context.wrap_socket(raw, server_hostname=name):
                pass
    except ssl.SSLCertVerificationError as error:
        check(error.verify_code in code, label)
        return
    check(False, label)


def main():
    settings = Settings.load()
    db = database_url()
    if (
        (settings.host, settings.port, settings.device_id) != ("localhost", 18887, DEVICE)
        or not settings.ca_file
        or (db.host, db.port, db.database) != ("127.0.0.1", 55436, "tcp_lock_hardware")
    ):
        raise SystemExit("Use the M5.5A loopback TLS environment and hardware DB.")

    wrong_ca = Path(settings.ca_file).with_name("other-ca.pem")
    expect_certificate_error(18887, "localhost", wrong_ca, {19, 20, 21}, "Reject wrong CA")
    expect_certificate_error(18887, "127.0.0.1", settings.ca_file, {62, 64}, "Reject wrong name")
    expect_certificate_error(18888, "localhost", settings.ca_file, {10}, "Reject expired certificate")

    before = device_state()
    with connect(settings, "Wrong device password over TLS", DEVICE, str(uuid4()), accepted=False):
        pass
    with connect(settings, "Valid CA and hostname", DEVICE, environ["TCP_LOCK_MQTT_DEVICE_PASSWORD"]) as (
        client,
        subs,
        pubs,
        messages,
    ):
        subscribe(client, subs, [RESPONSE, f"{PREFIX}/SIM-001/clock/response"], [1, 135], "TLS SUBACK ACL")
        publish(client, pubs, f"{PREFIX}/SIM-001/clock/request", {}, 135, "TLS PUBACK ACL")
        request = {
            "schema_version": 1,
            "device_id": DEVICE,
            "connection_id": str(uuid4()),
            "nonce": str(uuid4()),
        }
        properties = Properties(PacketTypes.PUBLISH)
        properties.MessageExpiryInterval = 2
        sent = client.publish(REQUEST, canonical(request), qos=1, retain=False, properties=properties)
        check(receive(pubs, "PUBACK") == (sent.mid, 0), "TLS MQTT 5 QoS 1 PUBACK")
        message = receive(messages, "TLS clock response")
        check(
            message.topic == RESPONSE
            and message.qos == 1
            and not message.retain
            and 0 < message.properties.MessageExpiryInterval <= 2,
            "TLS MQTT 5 response QoS 1, no retain and expiry",
        )
        body = loads(message.payload)
        signature = body.pop("signature")
        check(
            all(body.get(key) == value for key, value in request.items())
            and compare_digest(signature, signed(body, settings.policy_key)["signature"]),
            "TLS bridge nonce, session and HMAC",
        )
    check(device_state() == before, "Device registry and fingerprints unchanged")


if __name__ == "__main__":
    main()
