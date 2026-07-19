"""Thread-safe process-local bounded capture queue with count-only diagnostics."""
from __future__ import annotations

from collections import OrderedDict, deque
from collections.abc import Callable
from threading import RLock

from .pytest_capture import PytestCandidate


class CaptureBuffer:
    def __init__(self, capacity: int = 256):
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._pending: OrderedDict[str, PytestCandidate] = OrderedDict()
        self._quarantined: set[str] = set()
        self.disabled = False
        self.diagnostics = deque(maxlen=capacity)
        self._lock = RLock()

    @property
    def quarantine_count(self) -> int:
        with self._lock:
            return len(self._quarantined)

    def _diag(self, stage: str, error: Exception, pending: int, attempt: int) -> None:
        self.diagnostics.append({
            "stage": stage,
            "error_class": type(error).__name__,
            "pending_count": pending,
            "attempt_count": attempt,
        })

    def queue(self, candidate: PytestCandidate) -> bool:
        with self._lock:
            if self.disabled or candidate.event_id in self._quarantined:
                return False
            old = self._pending.get(candidate.event_id)
            if old is not None and old != candidate:
                self._pending.pop(candidate.event_id, None)
                if len(self._quarantined) >= self.capacity:
                    self.disabled = True
                    self._pending.clear()
                else:
                    self._quarantined.add(candidate.event_id)
                self._diag("queue_conflict", ValueError(), len(self._pending), 2)
                return False
            if old is not None:
                return True
            if len(self._pending) >= self.capacity:
                self._pending.popitem(last=False)
                self._diag("queue_capacity", OverflowError(), len(self._pending), 1)
            self._pending[candidate.event_id] = candidate
            return True

    def pending_snapshot(self) -> tuple[PytestCandidate, ...]:
        with self._lock:
            return tuple(self._pending.values())

    def retry(self, append: Callable[[PytestCandidate], object]) -> dict[str, int]:
        # Hold the reentrant lock through callbacks so queue/retry cannot race
        # and remove a newly replaced item. Callbacks may queue recursively.
        with self._lock:
            attempted = succeeded = 0
            for event_id, candidate in tuple(self._pending.items()):
                attempted += 1
                try:
                    append(candidate)
                except Exception as exc:
                    self._diag("append", exc, len(self._pending), attempted)
                else:
                    if self._pending.get(event_id) == candidate:
                        self._pending.pop(event_id, None)
                    succeeded += 1
            return {"attempted": attempted, "succeeded": succeeded, "pending": len(self._pending)}
