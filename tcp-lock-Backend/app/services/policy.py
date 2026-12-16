from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.engines.policy import (
    RISK_WEIGHTS,
    Mode,
    PolicyRules,
    TemporaryWindow,
    Window,
    identity_denial,
    remote_denial,
)
from app.models.ai import AIConfiguration
from app.models.policy import DoorSecurity, DoorSignal, DualSession, RiskEvent, SecurityAlert, TemporaryAccess
from app.models.schema import (
    AccessLog,
    AuditLog,
    Device,
    Door,
    Fingerprint,
    Permission,
    Person,
    PinCredential,
    Schedule,
)


class EventConflict(ValueError):
    """An existing event ID was used for different input."""


@dataclass(frozen=True)
class Decision:
    event_id: UUID
    result: str
    reason: str
    expires_at: datetime | None
    first: UUID | None = None
    second: UUID | None = None


class PolicyService:
    def __init__(self, db: Session, rules: PolicyRules = PolicyRules()):
        self.db = db
        self.rules = rules

    def lock(self, door_id: str) -> DoorSecurity:
        security = self.db.get(DoorSecurity, door_id, with_for_update=True)
        if security is None:
            raise LookupError("Unknown door or missing security policy")
        return security

    def remote_block(self, door_id: str, now: datetime) -> str | None:
        require_aware(now)
        security = self.lock(door_id)
        door = self.db.get(Door, door_id)
        device = self.device_for_door(door_id)
        if door is None or not door.active or device is None or not device.active:
            return "DEVICE_DISABLED"
        return remote_denial(
            cast(Mode, security.mode), security.dual_required, self.cooling_down(security, now)
        )

    def device_for_door(self, door_id: str) -> Device | None:
        return self.db.scalar(select(Device).where(Device.door_id == door_id))

    @staticmethod
    def cooling_down(security: DoorSecurity, now: datetime) -> bool:
        return security.cooldown_until is not None and now < security.cooldown_until

    def access(
        self,
        device_id: str,
        event_id: UUID,
        slot: int | None,
        now: datetime,
        pin_digest: str | None = None,
        face_verifier: Callable[[UUID, str, UUID, str, float], tuple[bool, str]] | None = None,
    ) -> Decision:
        require_aware(now)
        if slot is not None and pin_digest is not None:
            raise ValueError("Access request cannot combine fingerprint_id and pin_digest")
        auth_method = "PIN" if pin_digest is not None else "FINGERPRINT"
        device = self.db.get(Device, device_id)
        if device is None:
            raise LookupError("Unknown device")
        security = self.lock(device.door_id)
        self.db.refresh(device)
        previous = self.db.get(AccessLog, event_id)
        if previous is not None:
            if (
                previous.device_id != device_id
                or previous.auth_method != auth_method
                or previous.fingerprint_id != slot
                or previous.decision_expires_at is None
            ):
                raise EventConflict("Access request ID was reused")

            if now >= previous.decision_expires_at:
                return Decision(event_id, "DENIED", "REQUEST_EXPIRED", None)
            if previous.result == "GRANTED":
                reason = self.replay_denial(previous, device, security, now)
                if reason:
                    return Decision(event_id, "DENIED", reason, None)
            return self.decision(previous)

        pending = self.expire_dual(device.door_id, now)
        door = self.db.get(Door, device.door_id)
        if auth_method == "PIN":
            pin_row = self.db.scalar(
                select(PinCredential).where(
                    PinCredential.door_id == device.door_id,
                    PinCredential.pin_digest == pin_digest,
                )
            )
            credential_user_id = pin_row.user_id if pin_row else None
        else:
            mapping = self.db.get(Fingerprint, (device.id, slot)) if slot is not None else None
            credential_user_id = mapping.user_id if mapping else None
        people_ids = {credential_user_id} if credential_user_id else set()
        if pending:
            people_ids.add(pending.first_user_id)
        people = self.lock_people(people_ids)
        person = people.get(credential_user_id) if credential_user_id else None
        first_id = second_id = None
        actor = person.name if person else "Chưa xác định"
        result = "DENIED"
        if not device.active or door is None or not door.active:
            reason = "DEVICE_DISABLED"
        elif security.mode == "LOCKDOWN":
            reason = "LOCKDOWN_ACTIVE"
        elif self.cooling_down(security, now):
            reason = "DEVICE_LOCKOUT"
        elif person is None:
            reason = "UNKNOWN_PIN" if auth_method == "PIN" else "UNKNOWN_FINGERPRINT"
        else:
            reason = self.identity_denial(person, security, now)
            if reason is None:
                ai_cfg = self.db.get(AIConfiguration, device.door_id)
                needs_face = bool(
                    ai_cfg
                    and ai_cfg.ai_enabled
                    and (
                        ai_cfg.face_verification_mode == "FINGERPRINT_AND_FACE"
                        or (ai_cfg.face_verification_mode == "ADAPTIVE_FACE_REQUIRED" and security.mode == "ELEVATED")
                    )
                )
                if needs_face:
                    assert ai_cfg is not None
                    if face_verifier is None:
                        reason = "AI_UNAVAILABLE"
                    else:
                        face_ok, face_reason = face_verifier(
                            person.id,
                            device.door_id,
                            event_id,
                            ai_cfg.face_verification_mode,
                            ai_cfg.face_threshold,
                        )
                        if not face_ok:
                            reason = face_reason
            if reason is None:
                result, reason, first_id, second_id, actor = self.authorize(
                    person, slot, device, security, pending, people, now
                )

        event = AccessLog(
            event_id=event_id,
            user_id=person.id if person else None,
            door_id=device.door_id,
            device_id=device.id,
            fingerprint_id=slot,
            auth_method=auth_method,
            actor=actor,
            at=now,
            result=result,
            reason=reason,
            approver_1_id=first_id,
            approver_2_id=second_id,
            decision_expires_at=now + self.rules.decision_lifetime,
        )
        self.db.add(event)
        self.db.flush()
        if result == "DENIED" and reason in RISK_WEIGHTS:
            self.failed_attempts(security, now)
            self.evaluate_risk(security, now)
        return self.decision(event)

    def lock_people(self, ids: set[UUID]) -> dict[UUID, Person]:
        if not ids:
            return {}
        people = self.db.scalars(
            select(Person).where(Person.id.in_(ids)).order_by(Person.id).with_for_update()
        )
        return {person.id: person for person in people}

    def replay_denial(
        self, event: AccessLog, device: Device, security: DoorSecurity, now: datetime
    ) -> str | None:
        door = self.db.get(Door, device.door_id)
        if not device.active or door is None or not door.active:
            return "DEVICE_DISABLED"
        if security.mode == "LOCKDOWN":
            return "LOCKDOWN_ACTIVE"
        if self.cooling_down(security, now):
            return "DEVICE_LOCKOUT"
        if (security.mode == "ELEVATED" or security.dual_required) and event.approver_2_id is None:
            return "SECOND_APPROVER_REQUIRED"
        if event.auth_method == "PIN":
            if event.user_id is None or self.db.get(PinCredential, (device.door_id, event.user_id)) is None:
                return "UNKNOWN_PIN"
        else:
            mapping = self.db.get(Fingerprint, (device.id, event.fingerprint_id))
            if mapping is None or mapping.user_id != event.user_id:
                return "UNKNOWN_FINGERPRINT"
        ids = {id_ for id_ in (event.user_id, event.approver_1_id) if id_ is not None}
        people = self.lock_people(ids)
        if event.approver_1_id is not None:
            has_fp = (
                self.db.scalar(
                    select(Fingerprint.slot)
                    .where(
                        Fingerprint.device_id == device.id,
                        Fingerprint.user_id == event.approver_1_id,
                    )
                    .limit(1)
                )
                is not None
            )
            has_pin = self.db.get(PinCredential, (device.door_id, event.approver_1_id)) is not None
            if not has_fp and not has_pin:
                return "UNKNOWN_PIN" if event.auth_method == "PIN" else "UNKNOWN_FINGERPRINT"
        for person in people.values():
            reason = self.identity_denial(person, security, now)
            if reason:
                return reason
        return None

    @staticmethod
    def decision(event: AccessLog) -> Decision:
        return Decision(
            event.event_id,
            event.result,
            event.reason,
            event.decision_expires_at,
            event.approver_1_id,
            event.approver_2_id,
        )

    def identity_denial(self, person: Person, security: DoorSecurity, now: datetime) -> str | None:
        grant = self.db.get(Permission, (person.id, security.door_id))
        windows = self.db.scalars(
            select(Schedule).where(Schedule.user_id == person.id, Schedule.door_id == security.door_id)
        )
        temporary = self.db.scalars(
            select(TemporaryAccess).where(
                TemporaryAccess.user_id == person.id,
                TemporaryAccess.door_id == security.door_id,
                TemporaryAccess.revoked_at.is_(None),
            )
        )
        return identity_denial(
            active=person.active,
            permission=grant.allow if grant else None,
            windows=[Window(row.days, row.start_time, row.end_time) for row in windows],
            temporary=[TemporaryWindow(row.start_at, row.end_at) for row in temporary],
            mode=cast(Mode, security.mode),
            now=now,
        )

    def authorize(self, person, slot, device, security, pending, people, now):
        if security.mode == "NORMAL" and not security.dual_required:
            return "GRANTED", "ACCESS_GRANTED", None, None, person.name
        if pending:
            first = people[pending.first_user_id]
            if pending.first_slot is not None:
                mapping = self.db.get(Fingerprint, (pending.device_id, pending.first_slot))
                first_ok = mapping is not None and mapping.user_id == first.id
            else:
                first_ok = self.db.get(PinCredential, (device.door_id, first.id)) is not None
            if not first_ok or self.identity_denial(first, security, now):
                self.end_dual(pending, now, "DUAL_POLICY_CHANGED")
                self.db.flush()
            elif first.id == person.id:
                return "PENDING", "SECOND_APPROVER_REQUIRED", first.id, None, person.name
            else:
                self.db.delete(pending)
                return "GRANTED", "ACCESS_GRANTED", first.id, person.id, first.name + " + " + person.name
        self.db.add(
            DualSession(
                door_id=security.door_id,
                device_id=device.id,
                first_user_id=person.id,
                first_slot=slot,
                expires_at=now + self.rules.dual_window,
            )
        )
        return "PENDING", "SECOND_APPROVER_REQUIRED", person.id, None, person.name

    def expire_dual(self, door_id: str, now: datetime) -> DualSession | None:
        pending = self.db.get(DualSession, door_id)
        if pending and pending.expires_at <= now:
            self.end_dual(pending, pending.expires_at, "DUAL_APPROVAL_TIMEOUT")
            self.db.flush()
            return None
        return pending

    def end_dual(self, pending: DualSession, at: datetime, reason: str) -> None:
        person = self.db.get(Person, pending.first_user_id)
        self.db.add(
            AccessLog(
                event_id=uuid4(),
                user_id=pending.first_user_id,
                door_id=pending.door_id,
                device_id=pending.device_id,
                fingerprint_id=pending.first_slot,
                actor=person.name,
                at=at,
                result="DENIED",
                reason=reason,
                approver_1_id=person.id,
            )
        )
        self.db.delete(pending)

    def set_security(
        self, security: DoorSecurity, mode: Mode, dual: bool, now: datetime, admin_id: UUID | None
    ) -> None:
        if admin_id is None and (
            security.mode != "NORMAL" or mode != "ELEVATED" or dual != security.dual_required
        ):
            raise ValueError("Automated policy can only raise NORMAL to ELEVATED")
        if security.mode == mode and security.dual_required == dual:
            return
        pending = self.expire_dual(security.door_id, now)
        if pending:
            self.end_dual(pending, now, "DUAL_POLICY_CHANGED")
        previous = f"{security.mode}, dual={security.dual_required}"
        security.mode, security.dual_required = mode, dual
        self.db.add(
            AuditLog(
                admin_id=admin_id,
                action="SECURITY_POLICY_CHANGED" if admin_id else "RISK_ELEVATED",
                target=f"{security.door_id}: {previous} -> {mode}, dual={dual}",
                at=now,
            )
        )

    def failed_attempts(self, security: DoorSecurity, now: datetime) -> None:
        last_grant = self.db.scalar(
            select(func.max(AccessLog.at)).where(
                AccessLog.door_id == security.door_id,
                AccessLog.result == "GRANTED",
            )
        )
        start = max(
            t
            for t in (now - self.rules.failure_window, last_grant, security.failures_reset_at)
            if t is not None
        )
        failures = list(
            self.db.scalars(
                select(AccessLog)
                .where(
                    AccessLog.door_id == security.door_id,
                    AccessLog.at > start,
                    AccessLog.at <= now,
                    AccessLog.result == "DENIED",
                    AccessLog.reason.in_(RISK_WEIGHTS.keys()),
                )
                .order_by(AccessLog.at, AccessLog.event_id)
            )
        )
        if len(failures) >= self.rules.failures_to_cooldown:
            security.cooldown_until = now + self.rules.cooldown
            security.failures_reset_at = now
            self.alert(
                security.door_id,
                "MULTIPLE_FAILED_ATTEMPTS",
                now,
                [
                    evidence(event.event_id, event.reason, event.at, RISK_WEIGHTS[event.reason])
                    for event in failures
                ],
            )

    def evaluate_risk(self, security: DoorSecurity, now: datetime) -> None:
        start = now - self.rules.risk_window
        denials = self.db.scalars(
            select(AccessLog).where(
                AccessLog.door_id == security.door_id,
                AccessLog.at > start,
                AccessLog.at <= now,
                AccessLog.result == "DENIED",
                AccessLog.reason.in_(RISK_WEIGHTS.keys()),
            )
        )
        door_alerts = self.db.scalars(
            select(SecurityAlert).where(
                SecurityAlert.door_id == security.door_id,
                SecurityAlert.kind.in_(("DOOR_LEFT_OPEN", "LOITERING_SUSPECTED", "TAILGATING_SUSPECTED")),
                SecurityAlert.at > start,
                SecurityAlert.at <= now,
            )
        )
        sources = [
            evidence(item.event_id, item.reason, item.at, RISK_WEIGHTS[item.reason]) for item in denials
        ]
        sources.extend(source for alert in door_alerts for source in alert.evidence)
        sources.sort(key=lambda item: (item["at"], item["eventId"]))
        score = sum(source["weight"] for source in sources)
        if score < 1:
            return
        level = (
            "HIGH"
            if score >= self.rules.high_risk
            else "MEDIUM"
            if score >= self.rules.medium_risk
            else "LOW"
        )
        self.db.add(RiskEvent(door_id=security.door_id, at=now, level=level, score=score, evidence=sources))
        if level != "LOW":
            self.alert(security.door_id, "RISK_" + level, now, sources)
        if level == "HIGH" and security.mode == "NORMAL":
            self.set_security(security, "ELEVATED", security.dual_required, now, None)

    def open_alert(self, door_id: str, kind: str) -> SecurityAlert | None:
        return self.db.scalar(
            select(SecurityAlert).where(
                SecurityAlert.door_id == door_id,
                SecurityAlert.kind == kind,
                SecurityAlert.resolved_at.is_(None),
            )
        )

    def alert(self, door_id: str, kind: str, now: datetime, sources: list[dict]) -> None:
        if self.open_alert(door_id, kind) is None:
            self.db.add(SecurityAlert(door_id=door_id, kind=kind, at=now, evidence=sources))

    def observe_door(
        self, device_id: str, event_id: UUID, position: str, at: datetime, now: datetime
    ) -> None:
        require_aware(at)
        require_aware(now)
        if position not in {"OPEN", "CLOSED"} or at > now:
            raise ValueError("Invalid door observation")
        device = self.db.get(Device, device_id)
        if device is None:
            raise LookupError("Unknown device")
        security = self.lock(device.door_id)
        self.db.refresh(device)
        door = self.db.get(Door, device.door_id)
        if not device.active or door is None or not door.active:
            raise ValueError("Inactive door or device")
        previous = self.db.get(DoorSignal, event_id)
        if previous is not None:
            if previous.device_id != device.id or previous.position != position or previous.at != at:
                raise EventConflict("Door event ID was reused")
            return
        self.db.add(DoorSignal(event_id=event_id, device_id=device.id, position=position, at=at))
        if device.sensor_at is not None and at <= device.sensor_at:
            return
        if position == "OPEN" and device.position != "OPEN":
            device.opened_at = at
        if position == "CLOSED":
            self.check_held_open(device, security, at)
            alert = self.open_alert(device.door_id, "DOOR_LEFT_OPEN")
            if alert is not None:
                alert.resolved_at = now
            device.opened_at = None
        device.position, device.sensor_at = position, at
        if position == "OPEN":
            self.check_held_open(device, security, now)

    def check_held_open(self, device: Device, security: DoorSecurity, now: datetime) -> None:
        if device.opened_at is None or now < device.opened_at + self.rules.door_open_timeout:
            return
        if self.open_alert(device.door_id, "DOOR_LEFT_OPEN") is not None:
            return
        event_id = self.db.scalar(
            select(DoorSignal.event_id)
            .where(
                DoorSignal.device_id == device.id,
                DoorSignal.at == device.opened_at,
                DoorSignal.position == "OPEN",
            )
            .limit(1)
        )
        if event_id is None:
            return
        source = evidence(event_id, "DOOR_LEFT_OPEN", device.opened_at, RISK_WEIGHTS["DOOR_LEFT_OPEN"])
        self.alert(device.door_id, "DOOR_LEFT_OPEN", now, [source])
        self.db.flush()
        self.evaluate_risk(security, now)

    def check_deadlines(self, door_id: str, now: datetime) -> None:
        require_aware(now)
        security = self.lock(door_id)
        self.expire_dual(door_id, now)
        device = self.device_for_door(door_id)
        door = self.db.get(Door, door_id)
        if door and door.active and device and device.active:
            self.check_held_open(device, security, now)


def require_aware(instant: datetime) -> None:
    if instant.utcoffset() is None:
        raise ValueError("Access policy requires a timezone-aware timestamp")


def evidence(event_id: UUID, reason: str, at: datetime, weight: int) -> dict:
    return {"eventId": str(event_id), "reason": reason, "at": at.isoformat(), "weight": weight}
