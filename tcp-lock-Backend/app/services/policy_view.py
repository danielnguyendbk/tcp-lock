from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.policy import DoorSecurity, DualSession, RiskEvent, SecurityAlert, TemporaryAccess

ALERT_TITLES = {
    "DOOR_OPEN_WHILE_LOCKED": "Cửa mở khi chốt đang khóa",
    "DOOR_LEFT_OPEN": "Cửa mở quá lâu",
    "MULTIPLE_FAILED_ATTEMPTS": "Nhiều lần quét không hợp lệ",
    "RISK_MEDIUM": "Rủi ro mức trung bình",
    "RISK_HIGH": "Rủi ro mức cao",
    "TAILGATING_SUSPECTED": "Nghi vấn đi ké qua cửa",
    "LOITERING_SUSPECTED": "Phát hiện đứng lâu trước cửa",
    "CAMERA_OFFLINE": "Camera AI mất kết nối",
}


def policy_projection(db: Session, door_id: str) -> dict:
    now = datetime.now(UTC)
    security = db.get(DoorSecurity, door_id)
    dual = db.get(DualSession, door_id)
    latest = db.scalar(
        select(RiskEvent)
        .where(RiskEvent.door_id == door_id)
        .order_by(
            RiskEvent.at.desc(),
            RiskEvent.id.desc(),
        )
        .limit(1)
    )
    grants = db.scalars(
        select(TemporaryAccess)
        .where(TemporaryAccess.door_id == door_id)
        .order_by(
            TemporaryAccess.start_at.desc(),
            TemporaryAccess.id,
        )
    )
    alerts = db.scalars(
        select(SecurityAlert)
        .where(SecurityAlert.door_id == door_id)
        .order_by(
            SecurityAlert.resolved_at.is_not(None),
            SecurityAlert.at.desc(),
            SecurityAlert.id.desc(),
        )
        .limit(100)
    )
    return {
        "security": {
            "mode": security.mode if security else None,
            "dual": security.dual_required if security else False,
            "cooldownUntil": security.cooldown_until if security else None,
        },
        "approval": (
            {"userId": dual.first_user_id, "expiry": int(dual.expires_at.timestamp() * 1000)}
            if dual and dual.expires_at > now
            else None
        ),
        "risk": (
            {"at": latest.at, "level": latest.level, "score": latest.score, "evidence": latest.evidence}
            if latest
            else None
        ),
        "temporary": [
            {
                "id": grant.id,
                "userId": grant.user_id,
                "start": grant.start_at,
                "end": grant.end_at,
                "revoked": grant.revoked_at is not None,
            }
            for grant in grants
        ],
        "alerts": [
            {
                "id": alert.id,
                "title": ALERT_TITLES.get(alert.kind, alert.kind),
                "reason": alert.kind,
                "at": alert.at,
                "resolved": alert.resolved_at is not None,
                "evidence": alert.evidence,
            }
            for alert in alerts
        ],
    }
