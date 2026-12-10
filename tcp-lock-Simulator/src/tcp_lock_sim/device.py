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

from .policy import CACHE_TTL, canonical, evaluate, instant, valid_signature
from .storage import Storage

logger = logging.getLogger(__name__)
TOPICS = ("access/response", "command", "policy/sync", "events/ack", "enrollment/ack")
FAILURES = {
    "UNKNOWN_FINGERPRINT",
    "USER_DISABLED",
    "NO_PERMISSION",
    "OUTSIDE_SCHEDULE",
    "TEMP_ACCESS_EXPIRED",
}


class Simulator:
    def __init__(self, path, *, heartbeat=10.0):
        self.device_id = environ.get("TCP_LOCK_MQTT_DEVICE_ID", "SIM-001")
        self.host = environ.get("TCP_LOCK_MQTT_HOST", "127.0.0.1")
        self.port = int(environ.get("TCP_LOCK_MQTT_PORT", "18884"))
        self.password = environ["TCP_LOCK_MQTT_DEVICE_PASSWORD"]
        self.policy_key = environ["TCP_LOCK_MQTT_POLICY_KEY"].encode()
        self.ca_file = environ.get("TCP_LOCK_MQTT_CA_FILE")
        if self.host not in {"127.0.0.1", "localhost", "::1"} and not self.ca_file:
            raise ValueError("A broker CA is required outside loopback")
        if len(self.password) < 24 or len(self.policy_key) < 24 or not 0.2 <= heartbeat <= 120:
            raise ValueError("Invalid MQTT credentials or heartbeat interval")
        self.store = Storage(path)
        self.lock = RLock()
        self.stop = Event()
        self.heartbeat = heartbeat
        self.client = None
        self.connection_id = None
        self.subscribed = False
        self.last_heartbeat = 0.0
        self.last_sync = 0.0
        self.anchor = None
        self.contact = 0.0
        self.position = "CLOSED"
        self.actuator = "LOCKED"
        self.relock = 0.0
        self.pending = {}
        self.ignore_commands = False
        self.fail_enroll = False
        self.enroll_delay = 0.25
        self.enroll_due = None
        self.drop_enrollment_result = False
        self.last_enrollment_sync = 0.0
        self.sensor_ok = True
        self.failures = []
        self.lockout = 0.0
        self.buzzes = 0
        self.last_scan = None
        self.drop_sync_ack = False
        self.thread = Thread(target=self.run, daemon=True, name="tcp-lock-simulator")

    @staticmethod
    def now():
        return datetime.now(UTC)

    def start(self):
        self.thread.start()
        self.connect()

    def connect(self):
        with self.lock:
            if self.client is not None:
                return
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
            self.fail_pending()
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
                self.contact = 0.0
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
                self.fail_pending()

    def on_message(self, client, _data, message):
        if message.retain or len(message.payload) > 65536:
            return
        prefix = self.topic("")
        if not message.topic.startswith(prefix):
            return
        try:
            body = json.loads(message.payload)
            with self.lock:
                if client is not self.client or not self.subscribed or not isinstance(body, dict):
                    return
                if (
                    body.get("schema_version") != 1
                    or body.get("device_id") != self.device_id
                    or body.get("connection_id") != self.connection_id
                ):
                    return
                channel = message.topic.removeprefix(prefix)
                if channel == "policy/sync":
                    self.receive_policy(body)
                elif channel == "access/response":
                    self.receive_access(body)
                elif channel == "command":
                    self.receive_command(body)
                elif channel == "events/ack" and not self.drop_sync_ack:
                    ids = body.get("event_ids")
                    if isinstance(ids, list) and len(ids) <= 20:
                        self.store.acknowledged([str(UUID(item)) for item in ids])
                elif channel == "enrollment/ack":
                    row = self.store.enrollment()
                    if (
                        row and row["status"] != "ACCEPTED"
                        and abs((instant(body["timestamp"]) - self.now()).total_seconds()) < 5
                        and row["command_id"] == body["command_id"]
                        and row["enrollment"]["original_connection_id"] == body["original_connection_id"]
                    ):
                        self.store.clear_enrollment()
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            logger.warning("Rejected simulator MQTT payload")

    def report_heartbeat(self):
        self.last_heartbeat = monotonic()
        self.publish(
            "heartbeat",
            event_id=str(uuid4()),
            firmware="python-sim/1.0",
            sensor_ok=self.sensor_ok,
            actuator_ok=True,
            position=self.position,
            actuator=self.actuator,
        )

    def report_state(self):
        self.publish("door/state", event_id=str(uuid4()), position=self.position, actuator=self.actuator)

    def sensor(self, position):
        if position not in {"OPEN", "CLOSED"}:
            raise ValueError("Invalid sensor position")
        with self.lock:
            self.position = position
            self.report_state()

    def receive_policy(self, body):
        if not valid_signature(body, self.policy_key):
            return
        issued = instant(body["issued_at"])
        expires = instant(body["expires_at"])
        now = self.now()
        version = body["policy_version"]
        if type(version) is not int or version < 1 or not 0 < (expires - issued).total_seconds() <= CACHE_TTL:
            return
        if abs((now - issued).total_seconds()) > 5 or now >= expires or not isinstance(body["entries"], dict):
            return
        old = self.store.cache()
        if old and valid_signature(old, self.policy_key) and version <= old["policy_version"]:
            return
        self.store.save_cache(body)
        tick = monotonic()
        self.anchor = (now, tick)
        self.contact = tick
        self.publish("policy/ack", policy_version=version, status="APPLIED")

    def clock_trusted(self, now):
        if self.anchor is None:
            return False
        original, tick = self.anchor
        return abs((now - original).total_seconds() - (monotonic() - tick)) <= 3

    def cache_status(self, now):
        body = self.store.cache()
        if body is None:
            return None, "OFFLINE_POLICY_MISSING"
        if not valid_signature(body, self.policy_key) or body.get("device_id") != self.device_id:
            return None, "OFFLINE_POLICY_UNTRUSTED"
        if not self.clock_trusted(now):
            return body, "CLOCK_UNTRUSTED"
        if not instant(body["issued_at"]) <= now + timedelta(seconds=5) or now >= instant(body["expires_at"]):
            return body, "OFFLINE_POLICY_EXPIRED"
        return body, None

    def backend_live(self):
        return (
            self.subscribed and self.contact > 0 and monotonic() - self.contact < max(2.5 * self.heartbeat, 3)
        )

    def scan(self, slot=None):
        if slot is not None and (type(slot) is not int or not 1 <= slot <= 65535):
            raise ValueError("Slot must be a number from 1 to 65535")
        with self.lock:
            request = str(uuid4())
            if self.backend_live():
                if len(self.pending) >= 16:
                    raise ValueError("Too many pending requests")
                if self.publish("access/request", ttl=2, request_id=request, fingerprint_id=slot):
                    self.pending[request] = (monotonic() + 2, slot)
                    return request
                self.record_timeout(request, slot)
                return request
            now = self.now()
            body, reason = self.cache_status(now)
            user_id = None
            if reason is None and monotonic() < self.lockout:
                reason = "DEVICE_LOCKOUT"
            if reason is None:
                reason, user_id = evaluate(body, slot, now)
            result = "GRANTED" if reason == "ACCESS_GRANTED" else "DENIED"
            if not self.store.enqueue(
                {
                    "event_id": request,
                    "occurred_at": now.isoformat(),
                    "policy_version": body["policy_version"] if body else 0,
                    "fingerprint_id": slot,
                    "user_id": user_id,
                    "result": result,
                    "reason": reason,
                }
            ):
                self.last_scan = (request, "DENIED", "QUEUE_FULL")
                return request
            self.last_scan = (request, result, reason)
            if result == "GRANTED":
                self.failures.clear()
                self.unlock()
            elif reason in FAILURES:
                tick = monotonic()
                self.failures = [value for value in self.failures if value > tick - 60] + [tick]
                if len(self.failures) >= 3:
                    self.start_lockout(30)
                    self.failures.clear()
            return request

    def record_timeout(self, request, slot):
        saved = self.store.enqueue(
            {
                "event_id": request,
                "occurred_at": self.now().isoformat(),
                "policy_version": 0,
                "fingerprint_id": slot,
                "user_id": None,
                "result": "DENIED",
                "reason": "DEVICE_TIMEOUT",
            }
        )
        self.last_scan = (request, "DENIED", "DEVICE_TIMEOUT" if saved else "QUEUE_FULL")

    def fail_pending(self):
        for request, (_, slot) in self.pending.items():
            self.record_timeout(request, slot)
        self.pending.clear()

    def receive_access(self, body):
        request = str(UUID(body["request_id"]))
        pending = self.pending.pop(request, None)
        if pending is None:
            return
        if monotonic() >= pending[0]:
            self.record_timeout(request, pending[1])
            return
        result, reason = body["result"], body["reason"]
        now = self.now()
        if result not in {"GRANTED", "DENIED", "PENDING"}:
            return
        if result == "GRANTED":
            expiry = instant(body["expires_at"])
            if not self.clock_trusted(now) or not now < expiry:
                self.last_scan = (request, "DENIED", "REQUEST_EXPIRED")
                return
            self.failures.clear()
            self.unlock()
        cooldown = body.get("cooldown_until")
        if cooldown:
            seconds = (instant(cooldown) - now).total_seconds()
            if seconds > 0 and monotonic() + seconds > self.lockout + 1:
                self.start_lockout(min(30, seconds))
        self.last_scan = (request, result, reason)

    def receive_command(self, body):
        id_ = str(UUID(body["command_id"]))
        expiry = instant(body["expires_at"])
        now = self.now()
        kind = body["kind"]
        if (
            self.ignore_commands
            or not self.backend_live()
            or not self.clock_trusted(now)
            or not 0 < (expiry - now).total_seconds() <= 5
        ):
            return
        if kind not in {"REMOTE_UNLOCK", "ENROLL"}:
            return
        if kind == "ENROLL":
            self.start_enrollment(body, id_, expiry, now)
            return
        if not self.store.first_receipt(id_, expiry.timestamp(), now.timestamp()):
            return
        self.publish("command/ack", command_id=id_, status="ACCEPTED")
        reason = None
        policy, reason = self.cache_status(now)
        if reason is None and (
            policy["mode"] != "NORMAL"
            or policy["dual"]
            or monotonic() < self.lockout
            or (policy["cooldown_until"] and now < instant(policy["cooldown_until"]))
        ):
            reason = "POLICY_BLOCKED"
        if reason is None:
            self.unlock()
        self.publish("command/ack", command_id=id_, status="FAILED" if reason else "EXECUTED", reason=reason)

    def start_enrollment(self, body, id_, expiry, now):
        slot = body["fingerprint_id"]
        complete_by = instant(body["complete_by"])
        if (
            self.store.enrollment()
            or not 5 <= (complete_by - expiry).total_seconds() <= 115
            or abs((instant(body["timestamp"]) - now).total_seconds()) >= 5
            or type(slot) is not int or not 1 <= slot <= 65535
            or not self.store.first_receipt(id_, expiry.timestamp(), now.timestamp())
        ):
            return
        self.store.save_enrollment({
            "command_id": id_, "status": "ACCEPTED", "complete_by": complete_by.isoformat(),
            "enrollment": {
                "original_connection_id": self.connection_id, "user_id": str(UUID(body["user_id"])),
                "fingerprint_id": slot, "accepted_at": now.isoformat(),
            },
        })
        self.enroll_due = monotonic() + self.enroll_delay
        if self.sensor_ok:
            self.publish("command/ack", command_id=id_, status="ACCEPTED")

    def advance_enrollment(self, tick):
        row = self.store.enrollment()
        if not row:
            return
        if row["status"] == "ACCEPTED":
            proof = row["enrollment"]
            slot = proof["fingerprint_id"]
            now = self.now()
            reason, state = None, "UNCHANGED"
            if self.enroll_due is None or not self.subscribed or proof["original_connection_id"] != self.connection_id:
                reason = "ENROLLMENT_INTERRUPTED"
            elif now >= instant(row["complete_by"]):
                reason = "ENROLLMENT_TIMEOUT"
            elif not self.sensor_ok:
                reason = "SENSOR_UNAVAILABLE"
            elif self.store.slot_occupied(slot) or str(slot) in (self.store.cache() or {}).get("entries", {}):
                reason, state = "SLOT_OCCUPIED", "OCCUPIED"
            elif tick < self.enroll_due:
                return
            elif self.fail_enroll:
                reason = "ENROLL_FAILED"
            else:
                proof["stored_at"] = now.isoformat()
                state = "STORED"
            proof["slot_state"] = state
            row["status"] = "FAILED" if reason else "EXECUTED"
            row["reason"] = reason
            self.store.save_enrollment(row, save_template=state == "STORED")
            self.enroll_due = None
        if not self.drop_enrollment_result and self.backend_live() and tick - self.last_enrollment_sync >= 1:
            self.last_enrollment_sync = tick
            self.publish("command/ack", **{k: row[k] for k in ("command_id", "status", "reason", "enrollment")})

    def unlock(self):
        self.actuator = "UNLOCKED"
        self.relock = monotonic() + 5
        self.report_state()

    def start_lockout(self, seconds):
        self.lockout = monotonic() + seconds
        self.buzzes += 1
        logger.info("Virtual buzzer. Cooldown %.1f s.", seconds)

    def status(self):
        with self.lock:
            body = self.store.cache()
            return {
                "online": self.backend_live(),
                "position": self.position,
                "actuator": self.actuator,
                "policyVersion": body["policy_version"] if body else None,
                "queued": self.store.count(),
                "buzzes": self.buzzes,
                "lastScan": self.last_scan,
            }

    def run(self):
        while not self.stop.wait(0.1):
            with self.lock:
                tick = monotonic()
                self.advance_enrollment(tick)
                if self.relock and tick >= self.relock:
                    self.relock, self.actuator = 0.0, "LOCKED"
                    self.report_state()
                if self.subscribed and tick - self.last_heartbeat >= self.heartbeat:
                    self.report_heartbeat()
                if self.backend_live() and tick - self.last_sync >= 1:
                    self.last_sync = tick
                    batch = self.store.first_batch()
                    if batch:
                        self.publish("events/sync", events=batch)
                for key, (deadline, slot) in list(self.pending.items()):
                    if tick >= deadline:
                        del self.pending[key]
                        self.record_timeout(key, slot)
