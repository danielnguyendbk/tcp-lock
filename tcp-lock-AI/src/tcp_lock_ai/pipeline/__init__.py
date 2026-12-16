"""Event-driven Edge AI pipeline modules."""

from tcp_lock_ai.pipeline.motion import MotionGate
from tcp_lock_ai.pipeline.worker import EdgeAIWorker

__all__ = ["EdgeAIWorker", "MotionGate"]

