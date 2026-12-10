import logging
import math
from dataclasses import dataclass
from datetime import timedelta
from os import environ
from threading import Event
from time import monotonic
from typing import Literal
from uuid import UUID

from paho.mqtt import client as mqtt
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import engine
from app.engines.policy import RISK_WEIGHTS
from app.models.mqtt import DeviceCommand
from app.models.policy import DualSession
from app.models.schema import AccessLog, AuditLog, Device, Fingerprint, Person
from app.mqtt.cache import make_policy
from app.mqtt.commands import CommandAck, expire_commands, is_online, receive_ack, reconcile_enrollment
from app.mqtt.wire import (
    MAX_PACKET,
    MAX_SLOT,
    PREFIX,
    Heartbeat,
    WireMessage,
    canonical,
    client_id,
    envelope,
    signed,
    utc_now,
)
from app.services.policy import EventConflict, PolicyService

logger = logging.getLogger(__name__)
ACTIVE_TOPICS = (
    "heartbeat",
    "access/request",
    "door/state",
    "command/ack",
    "policy/ack",
    "events/sync",
    "clock/request",
)
SLOT = Field(ge=1, le=MAX_SLOT, strict=True)


class ClockProbe(BaseModel):
    schema_version: int = Field(strict=True, ge=1, le=1)
    device_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    connection_id: UUID
    nonce: UUID


class Scan(WireMessage):
    request_id: UUID
    fingerprint_id: int | None = SLOT


class DoorReport(WireMessage):
    event_id: UUID
    position: Literal["OPEN", "CLOSED"]
    actuator: Literal["LOCKED", "UNLOCKED"]


class PolicyAck(WireMessage):
    policy_version: int = Field(ge=1, strict=True)
    status: Literal["APPLIED", "REJECTED"]


class OfflineEvent(BaseModel):
    event_id: UUID
    occurred_at: AwareDatetime
    policy_version: int = Field(ge=0, strict=True)
    fingerprint_id: int | None = SLOT
    user_id: UUID | None
    result: Literal["GRANTED", "DENIED"]
    reason: Literal[
        "ACCESS_GRANTED",
        "UNKNOWN_FINGERPRINT",
        "USER_DISABLED",
        "NO_PERMISSION",
        "OUTSIDE_SCHEDULE",
        "TEMP_ACCESS_EXPIRED",
        "OFFLINE_POLICY_EXPIRED",
        "OFFLINE_POLICY_UNTRUSTED",
        "OFFLINE_POLICY_MISSING",
        "OFFLINE_POLICY_BLOCKED",
        "CLOCK_UNTRUSTED",
        "DEVICE_LOCKOUT",
        "DEVICE_TIMEOUT",
    ]


class OfflineBatch(WireMessage):
    events: list[OfflineEvent] = Field(min_length=1, max_length=20)


MODELS = dict(
    zip(
        ACTIVE_TOPICS,
        (Heartbeat, Scan, DoorReport, CommandAck, PolicyAck, OfflineBatch, ClockProbe),
        strict=True,
    )
)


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

    def process(self, packet):
        now = utc_now()
        if isinstance(packet, ClockProbe):
            with Session(engine()) as db:
                device = db.get(Device, packet.device_id)
                if not device or not device.active:
                    return None, False
            body = envelope(packet.device_id, packet.connection_id, nonce=str(packet.nonce))
            return ("clock/response", signed(body, self.settings.policy_key), 2), False
        if abs((now - packet.timestamp).total_seconds()) > 5:
            return None, False
        with Session(engine()) as db, db.begin():
            device = db.get(Device, packet.device_id)
            if not device or not device.active:
                return None, False
            policy = PolicyService(db)
            security = policy.lock(device.door_id)
            db.refresh(device)
            if isinstance(packet, Heartbeat):
                if device.heartbeat_at and packet.timestamp <= device.heartbeat_at:
                    return None, False
                if packet.sensor_ok and device.position != packet.position:
                    policy.observe_door(device.id, packet.event_id, packet.position, packet.timestamp, now)
                recovered = not is_online(device, now) or device.connection_id != packet.connection_id
                if recovered:
                    device.applied_policy_version = 0
                    pending = db.get(DualSession, device.door_id)
                    if pending:
                        policy.end_dual(pending, now, "DUAL_POLICY_CHANGED")
                    db.add(AuditLog(action="DEVICE_RECOVERED", target=device.id, at=now))
                device.last_seen, device.heartbeat_at, device.connection_id = (
                    now,
                    packet.timestamp,
                    packet.connection_id,
                )
                device.online, device.firmware = True, packet.firmware
                device.sensor_ok, device.actuator_ok = packet.sensor_ok, packet.actuator_ok
                if packet.actuator_ok and (
                    device.actuator_at is None or packet.timestamp > device.actuator_at
                ):
                    device.actuator, device.actuator_at = packet.actuator, packet.timestamp
                return (
                    "policy/sync",
                    make_policy(db, device, security, now, self.settings.policy_key),
                    5,
                ), True
            if device.connection_id != packet.connection_id or not is_online(device, now):
                return None, False
            if isinstance(packet, Scan):
                decision = policy.access(device.id, packet.request_id, packet.fingerprint_id, now)
                body = envelope(
                    device.id,
                    packet.connection_id,
                    request_id=str(packet.request_id),
                    result=decision.result,
                    reason=decision.reason,
                    expires_at=(decision.expires_at or now).isoformat(),
                    cooldown_until=security.cooldown_until.isoformat()
                    if policy.cooling_down(security, now)
                    else None,
                )
                return ("access/response", body, 2), True
            if isinstance(packet, DoorReport):
                if device.sensor_ok:
                    policy.observe_door(device.id, packet.event_id, packet.position, packet.timestamp, now)
                if device.actuator_ok and (
                    device.actuator_at is None or packet.timestamp > device.actuator_at
                ):
                    device.actuator, device.actuator_at = packet.actuator, packet.timestamp
                return None, True
            if isinstance(packet, CommandAck):
                if packet.enrollment is not None:
                    recorded, changed = reconcile_enrollment(db, device, packet, now)
                    if recorded:
                        return ("enrollment/ack", envelope(
                            device.id, packet.connection_id,
                            command_id=str(packet.command_id),
                            original_connection_id=str(packet.enrollment.original_connection_id),
                        ), 5), changed
                    return None, False
                return None, receive_ack(db, device, packet, now)
            if isinstance(packet, PolicyAck):
                if (
                    packet.status == "APPLIED"
                    and device.applied_policy_version < packet.policy_version <= device.policy_version
                ):
                    device.applied_policy_version = packet.policy_version
                    return None, True
                return None, False
            if isinstance(packet, OfflineBatch):
                committed, new_denial = self.persist_offline(
                    db, device, packet, now, policy.rules.risk_window
                )
                if new_denial and security.mode != "LOCKDOWN":
                    policy.failed_attempts(security, now)
                    policy.evaluate_risk(security, now)
                return (
                    "events/ack",
                    envelope(device.id, packet.connection_id, event_ids=committed),
                    5,
                ), bool(committed)
            return None, False

    @staticmethod
    def persist_offline(db, device, packet, now, risk_window):
        committed = []
        new_denial = False
        for item in packet.events:
            if item.occurred_at > now + timedelta(seconds=1) or item.policy_version > device.policy_version:
                raise ValueError("Offline event is from an invalid time or policy")
            if (item.result == "GRANTED") != (item.reason == "ACCESS_GRANTED"):
                raise ValueError("Offline result and reason disagree")
            if item.result == "GRANTED" and (
                item.user_id is None or item.fingerprint_id is None or item.policy_version == 0
            ):
                raise ValueError("Offline grant lacks a scoped mapping or policy")
            existing = db.get(AccessLog, item.event_id)
            if existing:
                if (
                    item.reason == "DEVICE_TIMEOUT"
                    and existing.source == "ONLINE"
                    and existing.device_id == device.id
                    and existing.fingerprint_id == item.fingerprint_id
                ):
                    committed.append(str(item.event_id))
                    continue
                if (
                    existing.device_id,
                    existing.source,
                    existing.result,
                    existing.reason,
                    existing.at,
                    existing.fingerprint_id,
                    existing.policy_version,
                    existing.user_id,
                ) != (
                    device.id,
                    "OFFLINE",
                    item.result,
                    item.reason,
                    item.occurred_at,
                    item.fingerprint_id,
                    item.policy_version,
                    item.user_id,
                ):
                    raise EventConflict("Offline event ID was reused")
            else:
                if item.user_id is not None:
                    binding = (
                        db.get(Fingerprint, (device.id, item.fingerprint_id)) if item.fingerprint_id else None
                    )
                    if binding is None or binding.user_id != item.user_id:
                        raise ValueError("Offline actor does not match the device-scoped mapping")
                person = db.get(Person, item.user_id) if item.user_id else None
                new_denial |= (
                    item.result == "DENIED"
                    and item.reason in RISK_WEIGHTS
                    and now - risk_window < item.occurred_at <= now
                )
                db.add(
                    AccessLog(
                        event_id=item.event_id,
                        door_id=device.door_id,
                        device_id=device.id,
                        user_id=person.id if person else None,
                        fingerprint_id=item.fingerprint_id,
                        actor=person.name if person else "Chưa xác định",
                        at=item.occurred_at,
                        result=item.result,
                        reason=item.reason,
                        source="OFFLINE",
                        policy_version=item.policy_version,
                    )
                )
                db.flush()
            committed.append(str(item.event_id))
        return committed, new_denial

    def tick(self):
        now = utc_now()
        with Session(engine()) as db, db.begin():
            device = db.get(Device, self.settings.device_id)
            if device is None:
                return
            PolicyService(db).lock(device.door_id)
            db.refresh(device)
            changed = expire_commands(db, device.id, now)
            if device.online and (not self.ready.is_set() or not is_online(device, now)):
                device.online = False
                db.add(AuditLog(action="DEVICE_OFFLINE", target=device.id, at=now))
                changed = True
        if changed:
            self.notify()

    def publish_command(self, command: DeviceCommand) -> bool:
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
            client.connect(self.settings.host, self.settings.port, keepalive=10, clean_start=True, bind_address=bind)
            while connected is None and monotonic() < deadline:
                if client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                    return False
            remaining = (command.expires_at - utc_now()).total_seconds()
            if not connected or remaining <= 0:
                return False
            properties = Properties(PacketTypes.PUBLISH)
            properties.MessageExpiryInterval = math.ceil(remaining)
            body = envelope(
                command.device_id,
                command.connection_id,
                command_id=str(command.id),
                kind=command.kind,
                fingerprint_id=command.fingerprint_id,
                expires_at=command.expires_at.isoformat(),
            )
            if command.kind == "ENROLL":
                body.update(user_id=str(command.user_id), complete_by=command.enrollment_deadline.isoformat())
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
