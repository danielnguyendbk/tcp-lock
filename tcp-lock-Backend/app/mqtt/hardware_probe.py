"""Smoke-test the hardware broker and FastAPI bridge from a laptop."""

from contextlib import contextmanager
from datetime import datetime
from hmac import compare_digest
from json import loads
from os import environ
from queue import Empty, Queue
from uuid import uuid4

from paho.mqtt import client as mqtt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.schema import Device, Fingerprint
from app.mqtt.bridge import Settings
from app.mqtt.hardware_registry import DEVICE, require_hardware
from app.mqtt.wire import PREFIX, canonical, client_id, signed, utc_now

WAIT = 5
SCOPE = f"{PREFIX}/{DEVICE}"
REQUEST = f"{SCOPE}/clock/request"
RESPONSE = f"{SCOPE}/clock/response"


def receive(queue, event):
    try:
        return queue.get(timeout=WAIT)
    except Empty:
        raise SystemExit(f"Timed out waiting for {event}.") from None


def check(condition, label):
    if not condition:
        raise SystemExit(f"FAIL: {label}")
    print(f"PASS: {label}")


@contextmanager
def connect(settings, label, username=None, password=None, accepted=True):
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id(),
        protocol=mqtt.MQTTv5,
        reconnect_on_failure=False,
    )
    connects, subs, pubs, messages = Queue(), Queue(), Queue(), Queue()
    client.on_connect = lambda _c, _u, _f, reason, props: connects.put((reason, props))
    client.on_subscribe = lambda _c, _u, mid, reasons, _p: subs.put(
        (mid, [reason.value for reason in reasons])
    )
    client.on_publish = lambda _c, _u, mid, reason, _p: pubs.put((mid, reason.value))
    client.on_message = lambda _c, _u, message: messages.put(message)
    if username is not None:
        client.username_pw_set(username, password)
    if settings.ca_file:
        client.tls_set(ca_certs=settings.ca_file)
    client.connect(settings.host, settings.port, keepalive=10, clean_start=True)
    client.loop_start()
    try:
        reason, props = receive(connects, f"{label} CONNACK")
        check(reason.is_failure != accepted, f"{label} CONNACK {reason.value}")
        if accepted:
            check(getattr(props, "RetainAvailable", 1) == 0, f"{label}: retained messages disabled")
        yield client, subs, pubs, messages
    finally:
        client.disconnect()
        client.loop_stop()


def subscribe(client, queue, topics, expected, label):
    rc, mid = client.subscribe([(topic, 1) for topic in topics])
    check(rc == mqtt.MQTT_ERR_SUCCESS and receive(queue, "SUBACK") == (mid, expected), label)


def publish(client, queue, topic, body, expected, label):
    result = client.publish(topic, canonical(body), qos=1, retain=False)
    check(result.rc == mqtt.MQTT_ERR_SUCCESS and receive(queue, "PUBACK") == (result.mid, expected), label)


def device_state():
    with Session(engine()) as db:
        device = db.get(Device, DEVICE)
        if device is None:
            raise SystemExit("Run hardware_registry before the probe.")
        count = db.scalar(
            select(func.count()).select_from(Fingerprint).where(Fingerprint.device_id == DEVICE)
        )
        return tuple(getattr(device, column.key) for column in Device.__table__.columns), count


def main():
    require_hardware()
    settings = Settings.load()
    before = device_state()
    device_password = environ["TCP_LOCK_MQTT_DEVICE_PASSWORD"]
    with connect(settings, "Anonymous", accepted=False):
        pass
    with connect(settings, "Wrong password", DEVICE, str(uuid4()), accepted=False):
        pass
    with (
        connect(settings, "Backend", "backend", settings.password) as (backend, bs, bp, incoming),
        connect(settings, "Device (laptop only)", DEVICE, device_password) as (device, ds, dp, outgoing),
    ):
        subscribe(
            backend,
            bs,
            [REQUEST, f"{PREFIX}/SIM-001/clock/request", RESPONSE],
            [1, 135, 135],
            "Backend SUBACK: request granted; foreign and wrong direction denied",
        )
        subscribe(
            device,
            ds,
            [
                RESPONSE,
                f"{PREFIX}/SIM-001/clock/response",
                f"{PREFIX}/SIM-TEST/clock/response",
                f"{SCOPE}/#",
                REQUEST,
            ],
            [1, 135, 135, 135, 135],
            "Device SUBACK: response granted; foreign, wildcard and wrong direction denied",
        )
        publish(device, dp, f"{PREFIX}/SIM-001/clock/request", {}, 135, "Device foreign PUBACK 135")
        publish(device, dp, RESPONSE, {}, 135, "Device wrong direction PUBACK 135")
        publish(backend, bp, f"{PREFIX}/SIM-TEST/clock/response", {}, 135, "Backend foreign PUBACK 135")

        request = {
            "schema_version": 1,
            "device_id": DEVICE,
            "connection_id": str(uuid4()),
            "nonce": str(uuid4()),
        }
        publish(device, dp, REQUEST, request, 0, "Device clock publish PUBACK 0")
        observed = receive(incoming, "backend subscriber delivery")
        check(
            observed.topic == REQUEST
            and observed.qos == 1
            and not observed.retain
            and loads(observed.payload) == request,
            "Clock request delivered to backend identity at QoS 1",
        )

        message = receive(outgoing, "FastAPI bridge clock response")
        body = loads(message.payload)
        signature = body.pop("signature", "")
        check(
            all(body.get(key) == value for key, value in request.items()),
            "Clock nonce and connection ID match",
        )
        check(compare_digest(signature, signed(body, settings.policy_key)["signature"]), "Clock HMAC valid")
        age = abs((utc_now() - datetime.fromisoformat(body["timestamp"])).total_seconds())
        expiry = getattr(message.properties, "MessageExpiryInterval", 0)
        check(
            message.topic == RESPONSE
            and message.qos == 1
            and not message.retain
            and age < WAIT
            and 0 < expiry <= 2,
            "Clock response UTC, QoS 1, no retain, expiry at most 2 s",
        )

    check(device_state() == before, "Device state and fingerprint count unchanged")


if __name__ == "__main__":
    main()
