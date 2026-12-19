"""Confirmed device metadata and the immutable journal received from a local-first lock."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import TIMESTAMP, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.schema import Base


class EdgeEvent(Base):
    __tablename__ = "edge_events"
    __table_args__ = (Index("ix_edge_sequence", "device_id", "sequence", unique=True),)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    sequence: Mapped[int]
    kind: Mapped[str] = mapped_column(String(8))
    at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    body: Mapped[dict] = mapped_column(JSONB)
