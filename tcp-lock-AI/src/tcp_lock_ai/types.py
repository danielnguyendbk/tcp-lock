"""Shared domain dataclasses for detections, tracking, face verification, and metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

SourceType = Literal["VIDEO_SIMULATION", "SYNTHETIC_SIMULATION", "LIVE_CAMERA"]
WorkerState = Literal[
    "IDLE",
    "PERSON_PRESENT",
    "ENROLLING",
    "AUTHENTICATING",
    "ACCESS_ACTIVE",
    "ALERT_ACTIVE",
    "DEGRADED",
    "CAMERA_OFFLINE",
]


@dataclass(frozen=True)
class Detection:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float
    label: str = "person"

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) / 2.0

    @property
    def area(self) -> float:
        return self.width * self.height


@dataclass
class Track:
    track_id: int
    bbox: Detection
    first_seen: float
    last_seen: float
    hits: int = 1
    misses: int = 0
    state: Literal["TENTATIVE", "CONFIRMED", "LOST"] = "TENTATIVE"
    history: list[tuple[float, float, float]] = field(default_factory=list)
    direction: Literal["IN", "OUT", "STATIONARY", "UNKNOWN"] = "UNKNOWN"
    crossed_in: bool = False
    crossed_out: bool = False
    in_roi: bool = False
    dwell_seconds: float = 0.0
    entered_counted_in_session: str | None = None


@dataclass(frozen=True)
class FaceSampleResult:
    ok: bool
    reason: str
    face_count: int = 0
    face_box: Detection | None = None
    blur_score: float = 0.0
    quality_score: float = 0.0
    embedding: bytes | None = None
    latency_ms: float = 0.0


@dataclass(frozen=True)
class FaceVerificationResult:
    matched: bool
    reason: str
    similarity: float | None = None
    threshold: float = 0.40
    face_count: int = 0
    latency_ms: float = 0.0


@dataclass(frozen=True)
class RuntimeMetrics:
    worker_state: WorkerState
    source_type: SourceType
    runtime_name: str
    cpu_percent: float
    ram_mb: float
    capture_fps: float
    inference_fps: float
    latency_ms: float
    dropped_frames: int
    queue_size: int
    recorded_at: datetime
    bandwidth_kbps: float | None = None

