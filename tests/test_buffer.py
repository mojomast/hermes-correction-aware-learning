from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from correction_aware_learning.capture_buffer import CaptureBuffer
from correction_aware_learning.pytest_capture import classify_foreground_pytest
from correction_aware_learning.model import EventType


def candidate(call="call", code=0):
    return classify_foreground_pytest(
        trace_id="trace",
        tool_call_id=call,
        tool_name="terminal",
        tool_arguments={"command": "pytest tests"},
        tool_result={"exit_code": code},
    )


def test_bounded_insertion_order_and_count_only_diagnostics():
    b = CaptureBuffer(capacity=2)
    b.queue(candidate("a"))
    b.queue(candidate("b"))
    b.queue(candidate("c"))
    assert [x.tool_call_id for x in b.pending_snapshot()] == ["b", "c"]
    diagnostic = b.diagnostics[-1]
    assert diagnostic == {
        "stage": "queue_capacity",
        "error_class": "OverflowError",
        "pending_count": 1,
        "attempt_count": 1,
    }
    assert "trace" not in str(diagnostic) and "call" not in str(diagnostic)


def test_retry_keeps_failures_and_removes_successes():
    b = CaptureBuffer()
    a = candidate("a")
    c = candidate("c")
    b.queue(a)
    b.queue(c)
    calls = []

    def append(item):
        calls.append(item.event_id)
        if item == a:
            raise OSError("secret")

    assert b.retry(append) == {"attempted": 2, "succeeded": 1, "pending": 1}
    assert b.pending_snapshot() == (a,)
    assert b.diagnostics[-1]["error_class"] == "OSError" and "secret" not in str(
        b.diagnostics[-1]
    )


def test_conflict_quarantines_then_quarantine_overflow_disables():
    b = CaptureBuffer(capacity=1)
    original = candidate()
    b.queue(original)
    assert not b.queue(replace(original, event_type=EventType.VERIFICATION_FAILED))
    assert b.quarantine_count == 1 and not b.pending_snapshot()
    other = candidate("other")
    b.queue(other)
    assert not b.queue(replace(other, event_type=EventType.VERIFICATION_FAILED))
    assert b.disabled is True and not b.pending_snapshot()


def test_concurrent_queue_and_retry_are_consistent():
    b = CaptureBuffer(capacity=128)
    candidates = [candidate(f"call-{index}") for index in range(64)]
    with ThreadPoolExecutor(max_workers=16) as pool:
        assert all(pool.map(b.queue, candidates * 4))
    assert len(b.pending_snapshot()) == 64
    appended = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: b.retry(appended.append), range(8)))
    assert len({item.event_id for item in appended}) == 64
    assert b.pending_snapshot() == ()
    assert sum(result["succeeded"] for result in results) == 64
