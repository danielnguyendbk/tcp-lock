"""Persistent state owned by the simulated lock. Called under the device mutex."""

import hashlib
import hmac
import json
import math
import re
import secrets
import sqlite3
from collections import deque
from time import monotonic
from uuid import uuid4

from .policy import DEFAULT_OPERATING, valid_operating
from .storage import MAX_QUEUE


def verifier(pin, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 100_000)
    return [salt, digest.hex()]


def valid_verifier(value):
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(x, str) for x in value)
        and re.fullmatch("[a-f0-9]{32}", value[0])
        and re.fullmatch("[a-f0-9]{64}", value[1])
    )


def matches(pin, value):
    return valid_verifier(value) and hmac.compare_digest(verifier(pin, value[0])[1], value[1])


class LocalLock:
    def __init__(self, db, *, tick=monotonic, utc=lambda: None):
        self.db, self.tick, self.utc = db, tick, utc
        db.executescript("""
            CREATE TABLE IF NOT EXISTS local_state(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS journal(sequence INTEGER PRIMARY KEY AUTOINCREMENT,
              id TEXT NOT NULL UNIQUE, priority INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS journal_loss(id INTEGER PRIMARY KEY CHECK(id=1), count INTEGER NOT NULL);
            INSERT OR IGNORE INTO journal_loss VALUES(1,0);
        """)
        row = db.execute("SELECT body FROM local_state WHERE id=1").fetchone()
        empty = dict(
            revision=0,
            people=[],
            fingerprints=[],
            mode="NORMAL",
            dual=False,
            operating=dict(DEFAULT_OPERATING),
            paired=False,
            pins={},
            failures=dict(ADMIN=0, UNLOCK=0, FINGERPRINT=0),
            remaining={},
            receipts=[],
            alerts=[],
        )
        self.damaged = False
        try:
            self.state = json.loads(row[0]) if row else empty
            state = self.state
            if (
                not isinstance(state, dict)
                or not empty.keys() <= state.keys()
                or type(state["revision"]) is not int
                or state["revision"] < 0
                or state["mode"] not in ("NORMAL", "ELEVATED", "LOCKDOWN")
                or type(state["dual"]) is not bool
                or not valid_operating(state["operating"])
                or not isinstance(state["pins"], dict)
                or not isinstance(state["remaining"], dict)
                or not isinstance(state["failures"], dict)
                or set(state["failures"]) != {"ADMIN", "UNLOCK", "FINGERPRINT"}
                or any(type(v) is not int or v < 0 for v in state["failures"].values())
                or any(
                    k not in state["failures"] or type(v) is not int or not 0 <= v <= 300
                    for k, v in state["remaining"].items()
                )
            ):
                raise ValueError("Invalid local state")
        except (KeyError, TypeError, ValueError):
            self.state = empty
            self.damaged = True
        self.fingerprints_valid = self._valid_bindings()
        self.unsaved_loss = 0
        self.deadlines = {k: tick() + v for k, v in self.state["remaining"].items()}
        self.session = 0
        self.approval = None
        self.risk = deque(maxlen=32)
        self.buzzes = 0

    def _valid_bindings(self):
        try:
            people = self.state["people"]
            bindings = self.state["fingerprints"]
            ids = {p["id"] for p in people}
            return (
                len(ids) == len(people)
                and all(type(p["active"]) is bool for p in people)
                and len({f["slot"] for f in bindings}) == len(bindings)
                and all(type(f["slot"]) is int and f["slot"] > 0 and f["userId"] in ids for f in bindings)
            )
        except (TypeError, KeyError):
            return False

    def persist(self):
        if self.damaged:
            raise ValueError("LOCAL_DATA_ERROR")
        self.state["remaining"] = {
            k: math.ceil(v - self.tick()) for k, v in self.deadlines.items() if v > self.tick()
        }
        self.db.execute(
            "INSERT INTO local_state VALUES(1,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
            (json.dumps(self.state),),
        )

    def snapshot(self):
        state = {
            k: self.state[k]
            for k in ("revision", "people", "fingerprints", "mode", "dual", "operating", "receipts", "alerts")
        }
        return {
            **state,
            "approval": {
                "user": self.approval[0],
                "seconds": max(0, math.ceil(self.approval[2] - self.tick())),
            }
            if self.approval
            else None,
            "queued": self.db.execute("SELECT count(*) FROM journal").fetchone()[0],
            "loss": self.unsaved_loss + self.db.execute("SELECT count FROM journal_loss").fetchone()[0],
            "cooldown": self.cooldown(),
        }

    def event(self, kind, method, result, reason, **details):
        event = dict(
            id=str(uuid4()),
            at=self.utc(),
            revision=self.state["revision"],
            kind=kind,
            method=method,
            result=result,
            reason=reason,
            **details,
        )
        try:
            self._append(event)
        except sqlite3.Error:
            self.unsaved_loss += 1
        return event

    def _append(self, event):
        if self.unsaved_loss:
            self.db.execute("UPDATE journal_loss SET count=count+?", (self.unsaved_loss,))
            self.unsaved_loss = 0
        if self.db.execute("SELECT count(*) FROM journal").fetchone()[0] >= MAX_QUEUE:
            self.db.execute(
                "DELETE FROM journal WHERE sequence=(SELECT sequence FROM journal ORDER BY priority,sequence LIMIT 1)"
            )
            self.db.execute("UPDATE journal_loss SET count=count+1")
        self.db.execute(
            "INSERT INTO journal(id,priority,body) VALUES(?,?,?)",
            (event["id"], int(event["kind"] != "ACCESS" or event["result"] == "DENIED"), json.dumps(event)),
        )
        return event

    def batch(self):
        return [
            {**json.loads(body), "sequence": seq}
            for seq, body in self.db.execute("SELECT sequence,body FROM journal ORDER BY sequence LIMIT 12")
        ]

    def alert(self, code, **details):
        if code not in self.state["alerts"]:
            self.state["alerts"].append(code)
            return self.event("ALERT", "SYSTEM", "OPEN", code, **details)

    def resolve(self, code):
        if code in self.state["alerts"]:
            self.state["alerts"].remove(code)
            self.event("ALERT", "SYSTEM", "RESOLVED", code)

    def cooldown(self):
        return max(0, *(math.ceil(self.deadlines.get(k, 0) - self.tick()) for k in ("FINGERPRINT", "UNLOCK")))

    def expire(self):
        changed = False
        for key, due in list(self.deadlines.items()):
            if self.tick() >= due:
                self.state["failures"][key] = 0
                del self.deadlines[key]
                changed = True
        if self.approval and self.tick() >= self.approval[2]:
            self.event("ACCESS", "FINGERPRINT", "DENIED", "DUAL_APPROVAL_TIMEOUT", user=self.approval[0])
            self.approval = None
        if changed:
            self.persist()

    def attempt(self, key, ok):
        failures = self.state["failures"]
        failures[key] = 0 if ok else failures[key] + 1
        if failures[key] == 5:
            self.buzzes += 1
            self.alert("MULTIPLE_FAILED_ATTEMPTS")
        op = self.state["operating"]
        threshold = op["failed_scan_lockout_threshold"] if key == "FINGERPRINT" else 5
        if threshold and failures[key] >= threshold:
            self.deadlines[key] = self.tick() + (
                op["failed_scan_cooldown_seconds"] if key == "FINGERPRINT" else 15
            )
        self.persist()

    def setup(self, admin, unlock):
        if (
            self.damaged
            or self.state["revision"]
            or admin == unlock
            or not all(re.fullmatch(r"[0-9]{6,8}", p) for p in (admin, unlock))
        ):
            raise ValueError("INVALID_SETUP")
        self.state["pins"] = {"ADMIN": verifier(admin), "UNLOCK": verifier(unlock)}
        self.state["revision"] = 1
        self.event("AUDIT", "LOCAL_ADMIN", "APPLIED", "INITIALIZED")
        self.persist()

    def admin(self, pin):
        self.expire()
        if "ADMIN" in self.deadlines:
            raise ValueError("ADMIN_LOCKOUT")
        valid = bool(matches(pin, self.state["pins"].get("ADMIN")))
        self.attempt("ADMIN", valid)
        if not valid:
            self.event("AUDIT", "LOCAL_ADMIN", "DENIED", "INVALID_ADMIN_PIN")
            raise ValueError("INVALID_ADMIN_PIN")
        self.session = self.tick() + 30

    def revoke_binding(self, args, source, command=None):
        bindings = self.state["fingerprints"]
        match = next((f for f in bindings if f["slot"] == args["slot"] and f["userId"] == args["user"]), None)
        if not match:
            raise ValueError("SLOT_BINDING_CHANGED")
        bindings.remove(match)
        self.state["revision"] += 1
        self.event(
            "AUDIT",
            source,
            "ERROR",
            "DELETE_PRINT_FAILED",
            slot=args["slot"],
            user=args["user"],
            command_id=command,
        )
        self.persist()

    def change(self, action, args, *, web=False, command=None):
        before = json.dumps(self.state)
        previous_session, previous_approval = self.session, self.approval
        self.db.execute("SAVEPOINT local_change")
        try:
            result = self._change(action, args, web=web, command=command)
        except sqlite3.Error:
            self.db.execute("ROLLBACK TO local_change")
            self.state = json.loads(before)
            self.session, self.approval = previous_session, previous_approval
            raise ValueError("LOCAL_DATA_ERROR") from None
        finally:
            self.db.execute("RELEASE local_change")
        return result

    def _change(self, action, args, *, web=False, command=None):
        if not self.state["revision"] or (not web and self.session <= self.tick()):
            raise ValueError("ADMIN_REQUIRED")
        state = self.state
        details = {"command_id": command} if command else {}
        uid = args.get("user")
        user = next((p for p in state["people"] if p["id"] == uid), None)
        if action == "SAVE_USER":
            if uid and not user:
                raise ValueError("UNKNOWN_USER")
            if (
                type(args.get("active")) is not bool
                or not isinstance(args.get("name"), str)
                or len(args["name"]) > 100
            ):
                raise ValueError("INVALID_USER")
            if not user:
                if len(state["people"]) >= 128:
                    raise ValueError("STORAGE_FULL")
                user = dict(id=str(uuid4()), code=f"U{state['revision'] + 1}")
                state["people"].append(user)
            user.update(name=args["name"], active=args["active"])
            details["user"] = user["id"]
        elif action in ("ENROLL", "DELETE_PRINT"):
            slot = args.get("slot")
            if slot == 0 and action == "ENROLL":
                used = {f["slot"] for f in state["fingerprints"]}
                used.update(r[0] for r in self.db.execute("SELECT slot FROM sensor_slots"))
                slot = next((n for n in range(1, 257) if n not in used), 0)
            if type(slot) is not int or not 1 <= slot <= 65535 or not user:
                raise ValueError("INVALID_SLOT")
            binding = next((f for f in state["fingerprints"] if f["slot"] == slot), None)
            if action == "ENROLL":
                if binding or not user["active"] or len(state["fingerprints"]) >= 256:
                    raise ValueError("ENROLL_FAILED")
                if self.db.execute("SELECT 1 FROM sensor_slots WHERE slot=?", (slot,)).fetchone():
                    raise ValueError("SLOT_OCCUPIED")
                self.db.execute("INSERT INTO sensor_slots(slot) VALUES(?)", (slot,))
                state["fingerprints"].append(dict(slot=slot, userId=uid))
            elif not binding or binding["userId"] != uid:
                raise ValueError("SLOT_BINDING_CHANGED")
            else:
                state["fingerprints"].remove(binding)
                self.db.execute("DELETE FROM sensor_slots WHERE slot=?", (slot,))
            details.update(slot=slot, user=uid)
        elif action == "SECURITY":
            if (
                args.get("mode") not in ("NORMAL", "ELEVATED", "LOCKDOWN")
                or type(args.get("dual")) is not bool
            ):
                raise ValueError("INVALID_SETTINGS")
            details.update(
                old={"mode": state["mode"], "dual": state["dual"]},
                new={"mode": args["mode"], "dual": args["dual"]},
            )
            state.update(mode=args["mode"], dual=args["dual"])
            self.approval = None
        elif action == "OPERATING":
            if not valid_operating(args.get("settings")):
                raise ValueError("INVALID_SETTINGS")
            details.update(old=state["operating"], new=args["settings"])
            state["operating"] = dict(args["settings"])
        elif action == "PIN":
            kind, pin = args.get("pin_type"), args.get("pin", "")
            if kind not in ("ADMIN", "UNLOCK") or not re.fullmatch(r"[0-9]{6,8}", pin):
                raise ValueError("INVALID_PIN_FORMAT")
            if kind == "ADMIN":
                previous = self.session
                try:
                    self.admin(args.get("current", ""))
                finally:
                    self.session = previous
            if matches(pin, state["pins"]["UNLOCK" if kind == "ADMIN" else "ADMIN"]):
                raise ValueError("PIN_CONFLICT")
            state["pins"][kind] = verifier(pin)
            if kind == "ADMIN":
                self.session = 0
        elif action == "PAIR" and not web and type(args.get("enable")) is bool:
            state["paired"] = args["enable"]
        elif action == "RESOLVE":
            if args["alert"] == "DOOR_LEFT_OPEN":
                raise ValueError("DOOR_OPEN")
            self.resolve(args["alert"])
        else:
            raise ValueError("UNKNOWN_COMMAND")
        state["revision"] += 1
        self.event("AUDIT", "WEB_ADMIN" if web else "LOCAL_ADMIN", "APPLIED", action, **details)
        self.persist()
        if not web and self.session:
            self.session = self.tick() + 30
        return details.get("user")

    def risk_event(self, event):
        if self.damaged:
            return
        weight = {
            "UNKNOWN_FINGERPRINT": 1,
            "INVALID_PIN": 1,
            "USER_DISABLED": 2,
            "DOOR_LEFT_OPEN": 3,
            "REMOTE_UNLOCK_BY_ADMIN": 1,
        }.get(event["reason"], 0)
        if not weight:
            return
        now = self.tick()
        self.risk.append((now, event["id"], weight))
        while self.risk and now - self.risk[0][0] >= 60:
            self.risk.popleft()
        score = sum(item[2] for item in self.risk)
        if score >= 3:
            self.alert(
                "RISK_HIGH" if score >= 8 else "RISK_MEDIUM",
                score=score,
                evidence=[item[1] for item in list(self.risk)[-20:]],
            )
        if score >= 8 and self.state["mode"] == "NORMAL":
            self.state["mode"] = "ELEVATED"
            self.state["revision"] += 1
            self.approval = None
            self.event("AUDIT", "SYSTEM", "APPLIED", "RISK_ELEVATED")
        self.persist()

    def access(self, method, *, slot=None, pin="", command=None):
        self.expire()
        state = self.state
        mapping = {f["slot"]: f["userId"] for f in state["fingerprints"]} if self.fingerprints_valid else {}
        active = {p["id"] for p in state["people"] if p["active"]} if self.fingerprints_valid else set()
        user = mapping.get(slot)
        dual = state["dual"] or state["mode"] == "ELEVATED"
        result, reason = "GRANTED", "ACCESS_GRANTED"
        approvers = []
        if method == "EXIT":
            pass
        elif (
            not state["revision"]
            or method == "FINGERPRINT"
            and not self.fingerprints_valid
            or method == "PIN"
            and not valid_verifier(state["pins"].get("UNLOCK"))
        ):
            result, reason = "ERROR", "LOCAL_DATA_ERROR"
        elif self.cooldown():
            result, reason = "DENIED", "DEVICE_LOCKOUT"
        else:
            known = slot is not None
            if method == "FINGERPRINT":
                self.attempt("FINGERPRINT", known)
            if state["mode"] == "LOCKDOWN":
                result, reason = "DENIED", "LOCKDOWN_ACTIVE"
            elif method == "FINGERPRINT" and (not user or user not in active):
                result, reason = "DENIED", "USER_DISABLED" if user else "UNKNOWN_FINGERPRINT"
            elif method in ("PIN", "REMOTE") and dual:
                result, reason = "DENIED", "DUAL_FINGERPRINT_REQUIRED"
            elif method == "PIN":
                ok = bool(matches(pin, state["pins"].get("UNLOCK")))
                self.attempt("UNLOCK", ok)
                if not ok:
                    result, reason = "DENIED", "INVALID_PIN"
            elif method == "FINGERPRINT" and dual:
                if self.approval and (
                    self.approval[0] not in active or mapping.get(self.approval[1]) != self.approval[0]
                ):
                    self.approval = None
                if not self.approval:
                    self.approval = (
                        user,
                        slot,
                        self.tick() + state["operating"]["dual_approval_window_seconds"],
                    )
                if self.approval[0] == user:
                    result, reason = "PENDING", "SECOND_APPROVER_REQUIRED"
                else:
                    approvers = [self.approval[0], user]
                    self.approval = None
            elif method == "REMOTE":
                reason = "REMOTE_UNLOCK_BY_ADMIN"
        event = self.event(
            "ACCESS", method, result, reason, user=user, slot=slot, approvers=approvers, command_id=command
        )
        self.risk_event(event)
        return event
