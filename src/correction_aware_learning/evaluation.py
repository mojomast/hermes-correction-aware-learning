"""Deterministic end-to-end evaluation using a caller-selected fresh database."""

from __future__ import annotations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .model import (
    EvidenceSource,
    EventType,
    OPERATOR_RELATION_PRODUCER,
    Polarity,
    RelationKind,
    TaxonomyCode,
)
from .pytest_capture import classify_foreground_pytest
from .recurrence import evaluate_recurrence
from .reports import public_count_report
from .store import (
    append_authorized_pytest_candidate,
    append_outcome_event,
    append_relation,
    append_trace_context,
    correction_pairs,
)

_CANARIES = ("CANARY_COMMAND_PATH", "CANARY_TOOL_OUTPUT", "CANARY_WORKDIR_PATH")


def _lesson(report):
    return next(
        x
        for x in report["lessons"]
        if x["taxonomy_code"] == TaxonomyCode.WRONG_SCOPE.value
    )


def run_demo(path=None) -> dict:
    """Run the release smoke scenario and return only booleans and aggregate counts."""
    if path is None:
        with TemporaryDirectory(prefix="cal-demo-") as directory:
            return run_demo(Path(directory) / "demo.db")
    path = Path(path)
    if path.exists():
        raise ValueError("demo requires a fresh database path")
    for trace, session in (
        ("original-a", "session-a"),
        ("original-b", "session-a"),
        ("original-c", "session-b"),
        ("replacement", "session-b"),
        ("operator", "session-op"),
    ):
        append_trace_context(path, trace_id=trace, session_id=session, created_at=1)
    negatives = []
    for trace, eid in (
        ("original-a", "negative-a"),
        ("original-b", "negative-b"),
        ("original-c", "negative-c"),
    ):
        negatives.append(
            append_outcome_event(
                path,
                trace_id=trace,
                event_id=eid,
                event_type=EventType.WRONG_SCOPE,
                source=EvidenceSource.USER,
                polarity=Polarity.NEGATIVE,
                confidence=0.99,
                taxonomy_code=TaxonomyCode.WRONG_SCOPE,
                created_at=2,
            )
        )
    correction = append_outcome_event(
        path,
        trace_id="replacement",
        event_id="correction",
        event_type=EventType.USER_CORRECTION,
        source=EvidenceSource.USER,
        polarity=Polarity.POSITIVE,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
        supersedes_event_id="negative-a",
        created_at=3,
    )
    passed = classify_foreground_pytest(
        trace_id="replacement",
        tool_call_id="pytest-pass",
        tool_name="terminal",
        tool_arguments={
            "command": f"pytest /tmp/{_CANARIES[0]}.py",
            "background": False,
            "cwd": f"/tmp/{_CANARIES[2]}",
        },
        tool_result={"exit_code": 0, "output": _CANARIES[1]},
    )
    failed = classify_foreground_pytest(
        trace_id="original-b",
        tool_call_id="pytest-fail",
        tool_name="terminal",
        tool_arguments={"command": "python -m pytest tests", "background": False},
        tool_result={"exit_code": 1, "output": _CANARIES[1]},
    )
    first = append_authorized_pytest_candidate(path, passed)
    again = append_authorized_pytest_candidate(path, passed)
    append_authorized_pytest_candidate(path, failed)
    eligible = _lesson(evaluate_recurrence(path))["activation_eligible"]
    op1 = append_outcome_event(
        path,
        trace_id="operator",
        event_id="retractor",
        event_type=EventType.ROLLBACK_REQUIRED,
        source=EvidenceSource.OPERATOR,
        polarity=Polarity.NEUTRAL,
        confidence=1,
        created_at=5,
    )
    append_relation(
        path,
        source_event_id=op1.event_id,
        target_event_id="negative-b",
        relation_kind=RelationKind.RETRACTS,
        producer=OPERATOR_RELATION_PRODUCER,
        created_at=6,
    )
    downgraded = _lesson(evaluate_recurrence(path))["state"] == "candidate"
    op2 = append_outcome_event(
        path,
        trace_id="operator",
        event_id="recovery",
        event_type=EventType.ROLLBACK_REQUIRED,
        source=EvidenceSource.OPERATOR,
        polarity=Polarity.NEUTRAL,
        confidence=1,
        created_at=7,
    )
    append_relation(
        path,
        source_event_id=op2.event_id,
        target_event_id=op1.event_id,
        relation_kind=RelationKind.RETRACTS,
        producer=OPERATOR_RELATION_PRODUCER,
        created_at=8,
    )
    report = evaluate_recurrence(path)
    public = public_count_report(report)
    pairs = correction_pairs(path, ["replacement"])
    checks = {
        "pytest_pass_fail": public["captured_verifier_counts"]["historical_pass"] == 1
        and public["captured_verifier_counts"]["historical_fail"] == 1,
        "idempotency": first.event_id == again.event_id
        and public["captured_verifier_counts"]["historical_pass"] == 1,
        "correction_pair": len(pairs) == 1,
        "recurrence_eligibility": eligible,
        "retraction": downgraded,
        "downgrade_recovery": _lesson(report)["activation_eligible"],
        "privacy_canaries": False,
    }
    result = {
        "ok": False,
        "checks": checks,
        "counts": {
            "historical_events": public["historical_event_count"],
            "effective_events": public["effective_event_count"],
            "candidate_lessons": public["candidate_lesson_count"],
            "activation_eligible_lessons": public["activation_eligible_lesson_count"],
        },
        "shadow_only": True,
        "activation_allowed": False,
    }
    persisted = path.read_bytes()
    exported = json.dumps({"public": public, "result": result}, sort_keys=True).encode()
    checks["privacy_canaries"] = not any(
        token.encode() in persisted or token.encode() in exported for token in _CANARIES
    )
    result["ok"] = all(checks.values())
    return result
