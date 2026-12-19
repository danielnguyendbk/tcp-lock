import logging
import math
from dataclasses import dataclass
from os import environ
from threading import Event
from time import monotonic
from uuid import UUID

from paho.mqtt import client as mqtt
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.mqtt import DeviceCommand
from app.models.schema import AuditLog, Device
from app.mqtt.commands import expire_commands, is_online
from app.mqtt.wire import MAX_PACKET, PREFIX, Heartbeat, canonical, client_id, envelope, signed, utc_now
from app.services.edge import ingest

logger = logging.getLogger(__name__)
ACTIVE_TOPICS = ("heartbeat", "clock/request")


class ClockProbe(BaseModel):
    schema_version: int = Field(strict=True, ge=1, le=1)
    device_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    connection_id: UUID
    nonce: UUID


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    device_id: str
    password: str
    policy_key: bytes
    ca_file: str | None

    @classmethod
    def load(cls):
        host = environ.get("TCP_LOCK_MQTT_HOST", "127.0.0.1")
        ca_file = environ.get("TCP_LOCK_MQTT_CA_FILE")
        if host not in {"127.0.0.1", "localhost", "::1"} and not ca_file:
            raise ValueError("A broker CA is required outside loopback")
        password = environ["TCP_LOCK_MQTT_BACKEND_PASSWORD"]
        key = environ["TCP_LOCK_MQTT_POLICY_KEY"].encode()
        if len(password) < 24 or len(key) < 24:
            raise ValueError("MQTT credentials are too short")
        return cls(
            host,
            int(environ.get("TCP_LOCK_MQTT_PORT", "18884")),
            environ.get("TCP_LOCK_MQTT_DEVICE_ID", "SIM-001"),
            password,
            key,
            ca_file,
        )


MODELS = {"heartbeat": Heartbeat, "clock/request": ClockProbe}


class Bridge:
    def __init__(self, settings: Settings, notify):
        self.settings = settings
        self.notify = notify
        self.ready = Event()
        self.client = self.make_client()
        self.client.reconnect_delay_set(1, 5)
        self.client.on_connect = self.on_connect
        self.client.on_subscribe = self.on_subscribe
        self.client.on_disconnect = lambda *_: self.on_disconnect()
        self.client.on_message = self.on_message

    def make_client(self, reconnect=True):
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id(),
            protocol=mqtt.MQTTv5,
            reconnect_on_failure=reconnect,
        )
        client.username_pw_set("backend", self.settings.password)
        if self.settings.ca_file:
            client.tls_set(ca_certs=self.settings.ca_file)
        client.max_queued_messages_set(32)
        return client

    def topic(self, suffix: str) -> str:
        return f"{PREFIX}/{self.settings.device_id}/{suffix}"

    def start(self):
        self.client.connect_async(self.settings.host, self.settings.port, keepalive=10, clean_start=True)
        self.client.loop_start()

    def stop(self):
        self.ready.clear()
        self.client.disconnect()
        self.client.loop_stop()

    def on_connect(self, client, _data, _flags, reason, _properties):
        if not reason.is_failure:
            client.subscribe([(self.topic(topic), 1) for topic in ACTIVE_TOPICS])

    def on_subscribe(self, _client, _data, _mid, reasons, _properties):
        if reasons and all(not reason.is_failure for reason in reasons):
            self.ready.set()

    def on_disconnect(self):
        self.ready.clear()
        self.notify()

    def on_message(self, _client, _data, message):
        if message.retain or len(message.payload) > MAX_PACKET:
            return
        prefix = self.topic("")
        suffix = message.topic.removeprefix(prefix)
        if not message.topic.startswith(prefix) or suffix not in MODELS:
            return
        try:
            incoming = MODELS[suffix].model_validate_json(message.payload)
            if incoming.device_id != self.settings.device_id:
                return
            outgoing, changed = self.process(incoming)
            if outgoing and self.ready.is_set():
                response_topic, payload, expiry = outgoing
                props = Properties(PacketTypes.PUBLISH)
                props.MessageExpiryInterval = expiry
                self.client.publish(
                    self.topic(response_topic), canonical(payload), qos=1, retain=False, properties=props
                )
            if changed:
                self.notify()
        except (ValueError, LookupError):
            logger.warning("Rejected MQTT message on %s", suffix)
        except Exception:
            logger.exception("MQTT event processing failed on %s", suffix)

    def tick(self):
        now = utc_now()
        with Session(engine()) as db, db.begin():
            device = db.get(Device, self.settings.device_id, with_for_update=True)
            if device is None:
                return
            changed = expire_commands(db, device.id, now)
            if device.online and (not self.ready.is_set() or not is_online(device, now)):
                device.online = False
                db.add(AuditLog(action="DEVICE_OFFLINE", target=device.id, at=now))
                changed = True
        if changed:
            self.notify()

    def publish_command(self, command: DeviceCommand, *, edge_body) -> bool:
        # A dedicated clean client never reconnects and never resends a command.
        if not self.ready.is_set() or command.connection_id is None:
            return False
        accepted = None
        connected = None
        client = self.make_client(reconnect=False)
        deadline = monotonic() + 1.25

        def on_connect(_client, _data, _flags, reason, _properties):
            nonlocal connected
            connected = not reason.is_failure

        def on_publish(_client, _data, _mid, reason, _properties):
            nonlocal accepted
            accepted = not reason.is_failure and str(reason) != "No matching subscribers"

        client.on_connect = on_connect
        client.on_publish = on_publish
        client.connect_timeout = 1.0
        try:
            # The local TLS listener binds IPv4. Keep "localhost" for SAN verification
            # while avoiding a Windows IPv6 connection timeout in the short publish window.
            bind = "127.0.0.1" if self.settings.host == "localhost" else ""
            client.connect(
                self.settings.host, self.settings.port, keepalive=10, clean_start=True, bind_address=bind
            )
            while connected is None and monotonic() < deadline:
                if client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                    return False
            remaining = (command.expires_at - utc_now()).total_seconds()
            if not connected or remaining <= 0:
                return False
            properties = Properties(PacketTypes.PUBLISH)
            properties.MessageExpiryInterval = math.ceil(remaining)
            body = edge_body
            if body is None:
                return False
            published = client.publish(
                self.topic("command"), canonical(body), qos=1, retain=False, properties=properties
            )
            if published.rc != mqtt.MQTT_ERR_SUCCESS:
                return False
            while accepted is None and monotonic() < deadline:
                if client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                    return False
            if accepted is not True:
                logger.warning("Broker did not confirm command publication: %s", command.id)
            return accepted is True
        except OSError:
            return False
        finally:
            client.disconnect()

    def process(self, packet):
        if isinstance(packet, ClockProbe):
            with Session(engine()) as db:
                device = db.get(Device, packet.device_id)
                if not device or not device.active:
                    return None, False
            return (
                "clock/response",
                signed(
                    envelope(packet.device_id, packet.connection_id, nonce=str(packet.nonce)),
                    self.settings.policy_key,
                ),
                2,
            ), False
        now = utc_now()
        if (
            not isinstance(packet, Heartbeat)
            or packet.edge is None
            or abs((now - packet.timestamp).total_seconds()) > 5
        ):
            return None, False
        with Session(engine()) as db, db.begin():
            device = db.get(Device, packet.device_id, with_for_update=True)
            if (
                not device
                or not device.active
                or (device.heartbeat_at and packet.timestamp <= device.heartbeat_at)
            ):
                return None, False
            if not is_online(device, now) or device.connection_id != packet.connection_id:
                db.add(AuditLog(action="DEVICE_RECOVERED", target=device.id, at=now))
            device.connection_id, device.last_seen, device.heartbeat_at = (
                packet.connection_id,
                now,
                packet.timestamp,
            )
            device.online, device.firmware = True, packet.firmware
            device.sensor_ok, device.actuator_ok = packet.sensor_ok, packet.actuator_ok
            device.actuator, device.actuator_at = packet.actuator, packet.timestamp
            ids = ingest(db, device, packet, now)
            return ("events/ack", envelope(device.id, packet.connection_id, event_ids=ids), 5), True
