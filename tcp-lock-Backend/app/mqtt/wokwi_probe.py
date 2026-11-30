"""Verify the Wokwi broker/bridge contract from a local Python client."""

from datetime import UTC, datetime
from hmac import compare_digest
from json import loads
from os import environ
from queue import Queue
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient
from paho.mqtt import client as mqtt

from app.main import create_app
from app.mqtt.wire import canonical, envelope, signed
from app.mqtt.wokwi_registry import DEVICE, configure

PREFIX = f"iot/v1/devices/{DEVICE}/"


def probe():
    configure()
    app = create_app()
    subscribed = Event()
    incoming = Queue()
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id="wokwi-contract-probe", protocol=mqtt.MQTTv5
    )
    client.username_pw_set(DEVICE, environ["TCP_LOCK_MQTT_DEVICE_PASSWORD"])

    def on_connect(active, _data, _flags, reason, _properties):
        if not reason.is_failure:
            active.subscribe([(PREFIX + "clock/response", 1), (PREFIX + "policy/sync", 1)])

    def on_subscribe(_client, _data, _mid, reasons, _properties):
        if reasons and all(not reason.is_failure for reason in reasons):
            subscribed.set()

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = lambda _c, _d, message: incoming.put((message.topic, loads(message.payload)))

    with TestClient(app):
        if not app.state.bridge.ready.wait(8):
            raise RuntimeError("Bridge subscription unavailable.")
        client.connect("127.0.0.1", 18886, keepalive=10)
        client.loop_start()
        try:
            if not subscribed.wait(5):
                raise RuntimeError("Probe subscription unavailable.")
            key = environ["TCP_LOCK_MQTT_POLICY_KEY"].encode()
            session, nonce = uuid4(), str(uuid4())
            clock = {
                "schema_version": 1,
                "device_id": DEVICE,
                "connection_id": str(session),
                "nonce": nonce,
            }
            client.publish(PREFIX + "clock/request", canonical(clock), qos=1)
            topic, response = incoming.get(timeout=5)
            body = {key: value for key, value in response.items() if key != "signature"}
            if (
                topic != PREFIX + "clock/response"
                or response["nonce"] != nonce
                or response["connection_id"] != str(session)
                or not compare_digest(response["signature"], signed(body, key)["signature"])
                or abs((datetime.now(UTC) - datetime.fromisoformat(response["timestamp"])).total_seconds())
                > 5
            ):
                raise RuntimeError("Clock challenge failed.")

            heartbeat = envelope(
                DEVICE,
                session,
                event_id=str(uuid4()),
                firmware="wokwi-broker-probe/1.0",
                sensor_ok=True,
                actuator_ok=True,
                position="CLOSED",
                actuator="LOCKED",
            )
            client.publish(PREFIX + "heartbeat", canonical(heartbeat), qos=1)
            topic, response = incoming.get(timeout=5)
            body = {key: value for key, value in response.items() if key != "signature"}
            if (
                topic != PREFIX + "policy/sync"
                or response["connection_id"] != str(session)
                or not compare_digest(response["signature"], signed(body, key)["signature"])
                or response["policy_version"] < 1
            ):
                raise RuntimeError("Policy round-trip failed.")
        finally:
            client.disconnect()
            client.loop_stop()
    print("PASS local Mosquitto: signed clock nonce, heartbeat, signed policy. Python probe, not Wokwi.")


if __name__ == "__main__":
    probe()
