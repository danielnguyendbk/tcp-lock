import json
import logging
from datetime import UTC, datetime, timedelta
from os import environ
from threading import Event, RLock, Thread
from time import monotonic
from uuid import UUID, uuid4

from paho.mqtt import client as mqtt
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.properties import Properties

from .local import LocalLock
from .policy import canonical, instant
from .storage import Storage

logger = logging.getLogger(__name__)
TOPICS = ("command", "events/ack")


class Simulator:
    def __init__(self, path, *, heartbeat=10.0):
        self.device_id = environ.get("TCP_LOCK_MQTT_DEVICE_ID", "SIM-001")
        self.host = environ.get("TCP_LOCK_MQTT_HOST", "127.0.0.1")
        self.port = int(environ.get("TCP_LOCK_MQTT_PORT", "18884"))
        self.password = environ.get("TCP_LOCK_MQTT_DEVICE_PASSWORD", "")
        self.ca_file = environ.get("TCP_LOCK_MQTT_CA_FILE")
        if self.host not in {"127.0.0.1", "localhost", "::1"} and not self.ca_file:
            raise ValueError("A broker CA is required outside loopback")
        if not 0.2 <= heartbeat <= 120:
            raise ValueError("Invalid MQTT credentials or heartbeat interval")
        self.store = Storage(path)
        self.lock = RLock()
        self.stop = Event()
        self.heartbeat = heartbeat
        self.client = None
        self.connection_id = None
        self.subscribed = False
        self.last_heartbeat = 0.0
        self.position = "CLOSED"
        self.actuator = "LOCKED"
        self.relock = 0.0
        self.opened_since_unlock = False
        self.ignore_commands = False
        self.fail_enroll = False
        self.enroll_delay = 0.25
        self.sensor_ok = True
        self.buzzes = 0
        self.last_scan = None
        self.drop_sync_ack = False
        self.thread = Thread(target=self.run, daemon=True, name="tcp-lock-simulator")
        self.trusted_time = True
        self.local = LocalLock(
            self.store.db, utc=lambda: self.now().isoformat() if self.trusted_time else None
        )
        self.open_alarm = None
        self.pending_print = None
        self.offered = set()
        for receipt in self.local.state["receipts"]:
            if receipt["status"] == "ACCEPTED":
                with self.store.db:
                    receipt.update(status="FAILED", reason="ENROLLMENT_INTERRUPTED")
                    self.local.persist()

    @staticmethod
    def now():
        return datetime.now(UTC)

    def start(self):
        self.thread.start()
        if self.password and self.local.state.get("paired"):
            self.connect()

    def connect(self):
        if not self.local.state.get("paired"):
            raise ValueError("PAIRING_REQUIRED")
        with self.lock:
            if self.client is not None:
                return
            if len(self.password) < 24:
                raise ValueError("Thiếu thông tin ghép nối MQTT.")
            client = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2,
                client_id="tcp-sim-" + uuid4().hex[:16],
                protocol=mqtt.MQTTv5,
            )
            client.username_pw_set(self.device_id, self.password)
            if self.ca_file:
                client.tls_set(ca_certs=self.ca_file)
            client.reconnect_delay_set(1, 5)
            client.max_queued_messages_set(32)
            client.on_connect = self.on_connect
            client.on_subscribe = self.on_subscribe
            client.on_disconnect = self.on_disconnect
            client.on_message = self.on_message
            self.client = client
            client.connect_async(self.host, self.port, keepalive=10, clean_start=True)
            client.loop_start()

    def disconnect(self):
        with self.lock:
            client = self.client
            self.client = None
            self.subscribed = False
            self.connection_id = None
        if client:
            client.disconnect()
            client.loop_stop()

    def close(self):
        self.stop.set()
        self.disconnect()
        if self.thread.is_alive():
            self.thread.join(timeout=3)
        with self.lock:
            self.store.close()

    def topic(self, channel):
        return f"iot/v1/devices/{self.device_id}/{channel}"

    def publish(self, channel, *, ttl=5, **payload):
        if not self.subscribed or self.client is None:
            return False
        message = {
            "schema_version": 1,
            "device_id": self.device_id,
            "connection_id": self.connection_id,
            "timestamp": self.now().isoformat(),
            **payload,
        }
        props = Properties(PacketTypes.PUBLISH)
        props.MessageExpiryInterval = ttl
        return (
            self.client.publish(
                self.topic(channel), canonical(message), qos=1, retain=False, properties=props
            ).rc
            == mqtt.MQTT_ERR_SUCCESS
        )

    def on_connect(self, client, _data, _flags, reason, _properties):
        if reason.is_failure:
            return
        with self.lock:
            if client is self.client:
                self.connection_id = str(uuid4())
                client.subscribe([(self.topic(topic), 1) for topic in TOPICS])

    def on_subscribe(self, client, _data, _mid, reasons, _properties):
        with self.lock:
            if client is self.client and reasons and all(not reason.is_failure for reason in reasons):
                self.subscribed = True
                self.report_heartbeat()

    def on_disconnect(self, client, _data, _flags, _reason, _properties):
        with self.lock:
            if client is self.client:
                self.subscribed = False
                self.connection_id = None

    def on_message(self, client, _data, message):
        if message.retain or len(message.payload) > 65536:
            return
        try:
            body = json.loads(message.payload)
            with self.lock, self.store.db:
                if (
                    client is not self.client
                    or not self.subscribed
                    or body.get("schema_version") != 1
                    or body.get("device_id") != self.device_id
                    or body.get("connection_id") != self.connection_id
                ):
                    return
                if message.topic == self.topic("command") and body.get("kind") == "EDGE":
                    self.receive_command(body)
                elif message.topic == self.topic("events/ack") and not self.drop_sync_ack:
                    ids = self.offered.intersection(body.get("event_ids", []))
                    self.store.db.executemany("DELETE FROM journal WHERE id=?", ((i,) for i in ids))
                    self.offered.difference_update(ids)
        except (ValueError, KeyError, TypeError, OverflowError):
            logger.warning("Rejected local-first MQTT packet")

    def report_heartbeat(self):
        with self.lock:
            if not self.subscribed:
                return
            self.store.db.commit()
            self.last_heartbeat = monotonic()
            batch = self.local.batch()
            self.offered = {item["id"] for item in batch}
            self.publish(
                "heartbeat",
                event_id=str(uuid4()),
                firmware="python-sim/local-first",
                sensor_ok=self.sensor_ok,
                actuator_ok=True,
                position=self.position,
                actuator=self.actuator,
                edge=self.local.snapshot(),
                journal=batch,
            )

    def report_state(self):
        self.last_heartbeat = 0

    def sensor(self, position):
        with self.lock, self.store.db:
            if position != self.position:
                if position == "OPEN":
                    self.open_alarm = monotonic() + self.operating()["door_open_alarm_seconds"]
                elif position == "CLOSED":
                    self.open_alarm = None
                    self.local.resolve("DOOR_LEFT_OPEN")
                    self.local.persist()
            previous = self.position
            self.position = position
            if self.actuator == "UNLOCKED" and position != previous:
                if position == "OPEN":
                    self.opened_since_unlock = True
                    self.relock = 0.0
                elif self.opened_since_unlock:
                    self.relock = monotonic() + 1.5
            self.report_state()

    def setup(self, admin, unlock):
        with self.lock, self.store.db:
            self.local.setup(admin, unlock)
        self.report_heartbeat()

    def admin(self, pin):
        # Failed attempts and cooldown must commit even when authentication fails.
        with self.lock:
            try:
                self.local.admin(pin)
            finally:
                self.store.db.commit()

    def manage(self, action, args):
        with self.lock:
            try:
                if action == "DELETE_PRINT" and (not self.sensor_ok or self.fail_enroll):
                    if self.local.session <= self.local.tick():
                        raise ValueError("ADMIN_REQUIRED")
                    self.local.revoke_binding(args, "LOCAL_ADMIN")
                    raise ValueError("DELETE_PRINT_FAILED")
                if action == "ENROLL" and (not self.sensor_ok or self.fail_enroll):
                    raise ValueError("ENROLL_FAILED")
                value = self.local.change(action, args)
            finally:
                self.store.db.commit()
            self.report_heartbeat()
        if action == "PAIR" and not args["enable"]:
            self.disconnect()
        return value

    def authenticate(self, method, **args):
        if method not in ("FINGERPRINT", "PIN", "EXIT", "REMOTE"):
            raise ValueError("Unknown method")
        with self.lock, self.store.db:
            if method == "FINGERPRINT" and not self.sensor_ok:
                event = self.local.event("ACCESS", method, "ERROR", "DEVICE_ERROR")
            else:
                event = self.local.access(method, **args)
            if event["result"] == "GRANTED":
                self.unlock()
            self.last_scan = event
            self.buzzes = self.local.buzzes
            self.last_heartbeat = 0
            return event

    def scan(self, slot=None):
        if slot is not None and (type(slot) is not int or not 1 <= slot <= 65535):
            raise ValueError("INVALID_SLOT")
        return self.authenticate("FINGERPRINT", slot=slot)

    def operating(self):
        return self.local.state["operating"]

    def backend_live(self):
        return self.subscribed

    def status(self):
        with self.lock:
            return {
                **self.local.snapshot(),
                "online": self.subscribed,
                "position": self.position,
                "actuator": self.actuator,
                "lastScan": self.last_scan,
            }

    def receipt(self, id_, status, reason=None):
        receipts = self.local.state["receipts"]
        receipts[:] = [r for r in receipts if r["id"] != id_][-11:]
        receipts.append(dict(id=id_, status=status, revision=self.local.state["revision"], reason=reason))
        self.local.persist()

    def receive_command(self, body):
        now = self.now()
        id_ = str(UUID(body["command_id"]))
        existing = any(r["id"] == id_ for r in self.local.state["receipts"])
        if existing:
            self.report_heartbeat()
            return
        expires = instant(body["expires_at"])
        if (
            self.ignore_commands
            or not self.trusted_time
            or not now < expires <= now + timedelta(seconds=5)
            or abs((instant(body["timestamp"]) - now).total_seconds()) >= 5
        ):
            return
        if not self.store.first_receipt(id_, expires.timestamp(), now.timestamp()):
            return
        action, args = body["action"], body["args"]
        try:
            if body["expected_revision"] != self.local.state["revision"] or not self.local.state["revision"]:
                raise ValueError("REVISION_CONFLICT")
            if self.pending_print:
                raise ValueError("DEVICE_BUSY")
            if action in ("ENROLL", "DELETE_PRINT"):
                complete = instant(body["complete_by"])
                if not expires < complete <= now + timedelta(seconds=120):
                    raise ValueError("ENROLLMENT_TIMEOUT")
                self.pending_print = (body, monotonic() + self.enroll_delay)
                self.receipt(id_, "ACCEPTED")
                self.report_heartbeat()
                return
            if action == "REMOTE_UNLOCK":
                event = self.authenticate("REMOTE", command=id_)
                if event["result"] != "GRANTED":
                    raise ValueError(event["reason"])
            else:
                if action == "PIN" and not self.ca_file:
                    raise ValueError("SECURE_CHANNEL_REQUIRED")
                self.local.change(action, args, web=True, command=id_)
            self.receipt(id_, "EXECUTED")
        except ValueError as err:
            self.receipt(id_, "FAILED", str(err))
        self.report_heartbeat()

    def run(self):
        while not self.stop.wait(0.05):
            with self.lock, self.store.db:
                tick = monotonic()
                self.local.expire()
                if self.pending_print and tick >= self.pending_print[1]:
                    body, _ = self.pending_print
                    self.pending_print = None
                    try:
                        if body["expected_revision"] != self.local.state["revision"]:
                            raise ValueError("REVISION_CONFLICT")
                        if self.now() >= instant(body["complete_by"]):
                            raise ValueError("ENROLLMENT_TIMEOUT")
                        if not self.sensor_ok or self.fail_enroll:
                            if body["action"] == "DELETE_PRINT":
                                self.local.revoke_binding(body["args"], "WEB_ADMIN", body["command_id"])
                                raise ValueError("DELETE_PRINT_FAILED")
                            raise ValueError("ENROLL_FAILED")
                        self.local.change(body["action"], body["args"], web=True, command=body["command_id"])
                        self.receipt(body["command_id"], "EXECUTED")
                    except ValueError as err:
                        self.receipt(body["command_id"], "FAILED", str(err))
                    self.report_heartbeat()
                if self.relock and tick >= self.relock and self.position == "CLOSED":
                    self.actuator, self.relock = "LOCKED", 0.0
                    self.report_state()
                if self.open_alarm and tick >= self.open_alarm:
                    self.open_alarm = None
                    event = self.local.alert("DOOR_LEFT_OPEN")
                    self.local.buzzes += 1
                    if event:
                        self.local.risk_event(event)
                    self.local.persist()
                    self.report_heartbeat()
                if self.subscribed and tick - self.last_heartbeat >= self.heartbeat:
                    self.report_heartbeat()

    def unlock(self):
        self.actuator = "UNLOCKED"
        self.opened_since_unlock = self.position == "OPEN"
        self.relock = (
            0.0 if self.opened_since_unlock else monotonic() + self.operating()["relock_if_not_open_seconds"]
        )
        self.report_state()
