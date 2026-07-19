import copy, json
import pytest
from correction_aware_learning import *
from correction_aware_learning.recurrence import evaluate_recurrence
from correction_aware_learning.reports import public_count_report


def negative(path, trace_id, session, eid):
    append_trace_context(path, trace_id=trace_id, session_id=session, created_at=1)
    return append_outcome_event(
        path,
        trace_id=trace_id,
        event_id=eid,
        event_type=EventType.WRONG_SCOPE,
        source=EvidenceSource.USER,
        polarity=Polarity.NEGATIVE,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
        created_at=1,
    )


def item(report):
    return next(x for x in report["lessons"] if x["taxonomy_code"] == "wrong_scope")


def test_recurrence_trusted_roots_thresholds_and_missing_read(tmp_path):
    path = tmp_path / "missing.db"
    report = evaluate_recurrence(path)
    assert not path.exists() and item(report)["state"] == "absent"
    negative(path, "a", "s1", "a")
    negative(path, "a", "s1", "a2")
    assert item(evaluate_recurrence(path))["state"] == "observed"
    negative(path, "b", "s1", "b")
    assert item(evaluate_recurrence(path))["state"] == "candidate"
    append_trace_context(path, trace_id="noise", session_id="s2", created_at=1)
    append_outcome_event(
        path,
        trace_id="noise",
        event_id="noise",
        event_type=EventType.WRONG_SCOPE,
        source=EvidenceSource.SYSTEM,
        polarity=Polarity.NEGATIVE,
        confidence=1,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
    )
    assert item(evaluate_recurrence(path))["effective_root_count"] == 2


def test_activation_eligible_is_shadow_only_and_public_report_is_count_only(tmp_path):
    path = tmp_path / "core.db"
    old = negative(path, "a", "s1", "a")
    negative(path, "b", "s1", "b")
    negative(path, "c", "s2", "c")
    append_trace_context(path, trace_id="replacement", session_id="s2", created_at=1)
    append_outcome_event(
        path,
        trace_id="replacement",
        event_id="correction",
        event_type=EventType.USER_CORRECTION,
        source=EvidenceSource.USER,
        polarity=Polarity.POSITIVE,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
        supersedes_event_id=old.event_id,
        created_at=2,
    )
    append_outcome_event(
        path,
        trace_id="replacement",
        event_id="pass",
        event_type=EventType.VERIFICATION_PASSED,
        source=EvidenceSource.VERIFIER,
        polarity=Polarity.POSITIVE,
        confidence=1,
        created_at=3,
    )
    report = evaluate_recurrence(path)
    lesson = item(report)
    assert (
        lesson["state"] == "activation_eligible"
        and lesson["activation_eligible"] is True
    )
    for obj in [report, lesson]:
        assert (
            obj["shadow_only"] is True
            and obj["activation_allowed"] is False
            and obj["prompt_modified"] is False
        )
    assert lesson["active"] is False and report["active_lesson_count"] == 0
    public = public_count_report(report)
    blob = json.dumps(public)
    assert set(public) == {
        "schema_version",
        "policy_version",
        "shadow_only",
        "activation_allowed",
        "prompt_modified",
        "historical_event_count",
        "effective_event_count",
        "candidate_lesson_count",
        "activation_eligible_lesson_count",
        "active_lesson_count",
        "captured_verifier_counts",
        "privacy",
    }
    for forbidden in (
        "lessons",
        "taxonomy",
        "trace_id",
        "session_id",
        "event_id",
        "lesson:",
    ):
        assert forbidden not in blob


def test_public_report_fails_closed_if_shadow_invariants_break():
    with pytest.raises(RuntimeError):
        public_count_report(
            {
                "shadow_only": False,
                "activation_allowed": False,
                "prompt_modified": False,
                "active_lesson_count": 0,
            }
        )


def test_public_report_rejects_schema_policy_raw_text_bool_and_negative_counts(
    tmp_path,
):
    report = evaluate_recurrence(tmp_path / "missing.db")
    mutations = []
    for key, value in (
        ("schema_version", "wrong"),
        ("policy_version", "wrong"),
        ("historical_event_count", True),
        ("effective_event_count", -1),
    ):
        changed = copy.deepcopy(report)
        changed[key] = value
        mutations.append(changed)
    changed = copy.deepcopy(report)
    changed["policy"]["candidate_minimum_roots"] = 99
    mutations.append(changed)
    changed = copy.deepcopy(report)
    changed["raw_text"] = "secret"
    mutations.append(changed)
    changed = copy.deepcopy(report)
    changed["privacy"]["raw_text"] = "secret"
    mutations.append(changed)
    changed = copy.deepcopy(report)
    changed["captured_verifier_counts"]["historical_pass"] = False
    mutations.append(changed)
    for changed in mutations:
        with pytest.raises(RuntimeError):
            public_count_report(changed)
