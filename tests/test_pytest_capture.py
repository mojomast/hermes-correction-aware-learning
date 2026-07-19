from dataclasses import FrozenInstanceError
import pytest
from correction_aware_learning.pytest_capture import (
    FOREGROUND_PYTEST_PRODUCER,
    PytestCandidate,
    classify_foreground_pytest,
    review_direct_pytest_command,
)
from correction_aware_learning.model import EventType


def classify(command="pytest tests -q", code=0, **kw):
    args = dict(
        trace_id="trace",
        tool_call_id="call",
        tool_name="terminal",
        tool_arguments={"command": command, "background": False},
        tool_result={"exit_code": code, "output": "CANARY SECRET"},
    )
    args.update(kw)
    return classify_foreground_pytest(**args)


@pytest.mark.parametrize(
    "command",
    [
        "pytest tests",
        "py.test tests",
        "/x/pytest tests",
        "python -m pytest tests",
        "python3.12 -m pytest tests",
    ],
)
def test_reviewed_grammar_accepts_only_direct_execution(command):
    review = review_direct_pytest_command(command)
    assert review.accepted is True and review.grammar_version == "direct_pytest.v1"
    assert classify(command) is not None


@pytest.mark.parametrize(
    "command",
    [
        "pytest --collect-only",
        "pytest --collectonly",
        "pytest --fixtures-per-test",
        "pytest --fixturespertest",
        "pytest --setup-plan",
        "pytest --setupplan",
        "pytest --setup-only",
        "pytest --setuponly",
        "pytest --setup-show",
        "pytest --setupshow",
        "pytest --trace-config",
        "pytest --traceconfig",
        "pytest -h",
        "pytest tests | tee x",
        "pytest tests && echo x",
        "bash -c 'pytest'",
        "PYTHONPATH=. pytest",
        "python -m pytestx",
        "pytest 'bad",
    ],
)
def test_reviewed_grammar_rejects_ambiguous_or_nonexecution(command):
    assert review_direct_pytest_command(command).accepted is False
    assert classify(command) is None


@pytest.mark.parametrize("code", [2, 3, 4, 5, None, "0", True, False])
def test_classifier_accepts_only_integer_pass_and_test_failure(code):
    assert classify(code=code) is None


def test_candidate_is_frozen_minimal_and_structural():
    passed = classify(code=0)
    failed = classify(command="pytest other", code=1)
    assert isinstance(passed, PytestCandidate)
    assert passed.event_type is EventType.VERIFICATION_PASSED
    assert failed.event_type is EventType.VERIFICATION_FAILED
    assert passed.event_id == failed.event_id
    assert passed.producer == FOREGROUND_PYTEST_PRODUCER
    assert set(passed.__dataclass_fields__) == {
        "event_id",
        "trace_id",
        "tool_call_id",
        "producer",
        "event_type",
    }
    assert "CANARY" not in repr(passed) and "other" not in repr(passed)
    with pytest.raises(FrozenInstanceError):
        passed.event_id = "x"


def test_background_shapes_and_opaque_ids_fail_closed():
    assert classify(tool_arguments={"command": "pytest", "background": True}) is None
    assert classify(tool_arguments={"command": "pytest", "background": 0}) is None
    assert classify(tool_name="process") is None
    assert classify(trace_id="raw id") is None
