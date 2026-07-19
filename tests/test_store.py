import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace

import pytest

from correction_aware_learning import (
    EventType,
    EvidenceSource,
    Polarity,
    RelationKind,
    TaxonomyCode,
    TraceContext,
    OutcomeEvent,
    append_trace_context,
    append_outcome_event,
    append_relation,
    append_authorized_pytest_candidate,
    classify_foreground_pytest,
    effective_events,
    historical_events,
    correction_pairs,
    outcome_counts,
)
from correction_aware_learning.model import OPERATOR_RELATION_PRODUCER


def trace(path, trace_id="t", session_id="s"):
    return append_trace_context(
        path, trace_id=trace_id, session_id=session_id, created_at=1
    )


def event(path, event_id, trace_id="t", **kw):
    values = dict(
        event_type=EventType.VERIFICATION_PASSED,
        source=EvidenceSource.VERIFIER,
        polarity=Polarity.POSITIVE,
        confidence=1.0,
        created_at=2,
    )
    values.update(kw)
    return append_outcome_event(path, trace_id=trace_id, event_id=event_id, **values)


def test_trace_context_is_owned_immutable_and_events_append_only(tmp_path):
    path = tmp_path / "core.db"
    ctx = trace(path)
    assert isinstance(ctx, TraceContext)
    assert append_trace_context(path, trace_id="t", session_id="s", created_at=1) == ctx
    with pytest.raises(ValueError, match="conflicting"):
        append_trace_context(path, trace_id="t", session_id="different", created_at=1)
    row = event(path, "e")
    assert isinstance(row, OutcomeEvent)
    with sqlite3.connect(path) as con:
        with pytest.raises(sqlite3.IntegrityError):
            con.execute("UPDATE trace_contexts SET session_id='x'")
        with pytest.raises(sqlite3.IntegrityError):
            con.execute("DELETE FROM outcome_events")
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT OR REPLACE INTO outcome_events SELECT * FROM outcome_events"
            )
    with pytest.raises(FrozenInstanceError):
        row.confidence = 0.5


def test_strict_validation_and_missing_trace(tmp_path):
    path = tmp_path / "core.db"
    trace(path)
    base = dict(
        trace_id="t",
        event_type=EventType.WRONG_SCOPE,
        source=EvidenceSource.USER,
        polarity=Polarity.NEGATIVE,
        confidence=0.9,
    )
    for key, value in [
        ("event_type", "invented"),
        ("source", "model"),
        ("polarity", "bad"),
        ("confidence", float("nan")),
        ("confidence", True),
        ("confidence", 1.1),
        ("taxonomy_code", "invented"),
        ("event_id", "raw id with spaces"),
    ]:
        with pytest.raises(ValueError):
            append_outcome_event(path, **{**base, key: value})
    with pytest.raises(ValueError, match="trace context"):
        append_outcome_event(path, **{**base, "trace_id": "missing"})
    with pytest.raises(TypeError):
        append_outcome_event(path, **base, raw_text="forbidden")


def test_missing_path_reads_never_create_database(tmp_path):
    path = tmp_path / "missing.db"
    assert historical_events(path) == []
    assert effective_events(path) == []
    assert correction_pairs(path, ["x"]) == []
    assert outcome_counts(path)["event_count"] == 0
    assert not path.exists()


@pytest.mark.parametrize(
    "name", ["question?.db", "fragment#.db", "percent%.db", "unicodé-数据.db"]
)
def test_uri_delimiters_and_unicode_are_read_literally(tmp_path, name):
    path = tmp_path / name
    trace(path)
    event(path, "literal")
    assert [row.event_id for row in historical_events(path)] == ["literal"]
    assert {child.name for child in tmp_path.iterdir()} == {name}


def test_relation_effective_graph_and_restoration(tmp_path):
    path = tmp_path / "core.db"
    for tid in ("old", "new", "audit1", "audit2"):
        trace(path, tid)
    old = event(
        path,
        "old-e",
        "old",
        event_type=EventType.WRONG_SCOPE,
        source=EvidenceSource.USER,
        polarity=Polarity.NEGATIVE,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
    )
    new = event(
        path,
        "new-e",
        "new",
        event_type=EventType.USER_CORRECTION,
        source=EvidenceSource.USER,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
        supersedes_event_id=old.event_id,
    )
    append_relation(
        path,
        source_event_id=new.event_id,
        target_event_id=old.event_id,
        relation_kind=RelationKind.CORRECTS,
        producer=OPERATOR_RELATION_PRODUCER,
    )
    assert {e.event_id for e in effective_events(path)} >= {"old-e", "new-e"}
    retractor = event(
        path,
        "r",
        "audit1",
        event_type=EventType.ASSUMPTION_INVALIDATED,
        source=EvidenceSource.OPERATOR,
        polarity=Polarity.NEUTRAL,
    )
    append_relation(
        path,
        source_event_id="r",
        target_event_id="old-e",
        relation_kind=RelationKind.RETRACTS,
        producer=OPERATOR_RELATION_PRODUCER,
    )
    assert "old-e" not in {e.event_id for e in effective_events(path)}
    undo = event(
        path,
        "undo",
        "audit2",
        event_type=EventType.ASSUMPTION_INVALIDATED,
        source=EvidenceSource.OPERATOR,
        polarity=Polarity.NEUTRAL,
    )
    append_relation(
        path,
        source_event_id="undo",
        target_event_id="r",
        relation_kind=RelationKind.RETRACTS,
        producer=OPERATOR_RELATION_PRODUCER,
    )
    ids = {e.event_id for e in effective_events(path)}
    assert "old-e" in ids and "r" not in ids


def test_relations_are_authorized_acyclic_idempotent_and_append_only(tmp_path):
    path = tmp_path / "core.db"
    trace(path)
    event(path, "a")
    event(path, "b")
    relation = append_relation(
        path,
        source_event_id="a",
        target_event_id="b",
        relation_kind=RelationKind.REPLACES,
        producer=OPERATOR_RELATION_PRODUCER,
    )
    assert (
        append_relation(
            path,
            source_event_id="a",
            target_event_id="b",
            relation_kind=RelationKind.REPLACES,
            producer=OPERATOR_RELATION_PRODUCER,
        )
        == relation
    )
    with pytest.raises(ValueError, match="unauthorized"):
        append_relation(
            path,
            source_event_id="a",
            target_event_id="b",
            relation_kind=RelationKind.CORRECTS,
            producer="user",
        )
    with pytest.raises(ValueError, match="cycle"):
        append_relation(
            path,
            source_event_id="b",
            target_event_id="a",
            relation_kind=RelationKind.CORRECTS,
            producer=OPERATOR_RELATION_PRODUCER,
        )
    with sqlite3.connect(path) as con, pytest.raises(sqlite3.IntegrityError):
        con.execute("DELETE FROM outcome_event_relations")


def test_strict_pair_uses_latest_effective_post_correction_verifier(tmp_path):
    path = tmp_path / "core.db"
    for tid in ("old", "new", "audit"):
        trace(path, tid, "s1")
    old = event(
        path,
        "original",
        "old",
        event_type=EventType.WRONG_SCOPE,
        source=EvidenceSource.USER,
        polarity=Polarity.NEGATIVE,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
        created_at=1,
    )
    event(
        path,
        "correction",
        "new",
        event_type=EventType.USER_CORRECTION,
        source=EvidenceSource.USER,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
        supersedes_event_id=old.event_id,
        created_at=2,
    )
    event(path, "pass", "new", created_at=3)
    assert len(correction_pairs(path, ["new"])) == 1
    event(
        path,
        "fail",
        "new",
        event_type=EventType.VERIFICATION_FAILED,
        polarity=Polarity.NEGATIVE,
        created_at=4,
    )
    assert correction_pairs(path, ["new"]) == []
    operator = event(
        path,
        "operator",
        "audit",
        event_type=EventType.ASSUMPTION_INVALIDATED,
        source=EvidenceSource.OPERATOR,
        polarity=Polarity.NEUTRAL,
        created_at=5,
    )
    append_relation(
        path,
        source_event_id=operator.event_id,
        target_event_id="fail",
        relation_kind=RelationKind.RETRACTS,
        producer=OPERATOR_RELATION_PRODUCER,
    )
    assert len(correction_pairs(path, ["new"])) == 1


def test_strict_pair_requires_causal_verifier_append_order(tmp_path):
    path = tmp_path / "causal.db"
    trace(path, "old", "s1")
    trace(path, "new", "s2")
    old = event(
        path,
        "old",
        "old",
        event_type=EventType.WRONG_SCOPE,
        source=EvidenceSource.USER,
        polarity=Polarity.NEGATIVE,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
        created_at=1,
    )
    event(path, "too-early", "new", created_at=999)
    event(
        path,
        "correction",
        "new",
        event_type=EventType.USER_CORRECTION,
        source=EvidenceSource.USER,
        confidence=0.99,
        taxonomy_code=TaxonomyCode.WRONG_SCOPE,
        supersedes_event_id=old.event_id,
        created_at=2,
    )
    assert correction_pairs(path, ["new"]) == []
    event(path, "same-time-later", "new", created_at=2)
    assert len(correction_pairs(path, ["new"])) == 1


def test_authorized_pytest_append_is_deterministic_and_fail_closed(tmp_path):
    path = tmp_path / "core.db"
    trace(path)
    candidate = classify_foreground_pytest(
        trace_id="t",
        tool_call_id="call",
        tool_name="terminal",
        tool_arguments={"command": "pytest tests", "background": False},
        tool_result={"exit_code": 0},
    )
    first = append_authorized_pytest_candidate(path, candidate)
    assert append_authorized_pytest_candidate(path, candidate) == first
    assert first.source is EvidenceSource.VERIFIER and first.confidence == 1.0
    with pytest.raises(ValueError, match="conflicting"):
        append_authorized_pytest_candidate(
            path, replace(candidate, event_type=EventType.VERIFICATION_FAILED)
        )


def test_concurrent_exact_candidate_appends_all_succeed_once(tmp_path):
    path = tmp_path / "concurrent.db"
    trace(path)
    candidate = classify_foreground_pytest(
        trace_id="t",
        tool_call_id="call",
        tool_name="terminal",
        tool_arguments={"command": "pytest -q", "background": False},
        tool_result={"exit_code": 0},
    )
    with ThreadPoolExecutor(max_workers=12) as pool:
        rows = list(
            pool.map(
                lambda _: append_authorized_pytest_candidate(path, candidate), range(36)
            )
        )
    assert {row.event_id for row in rows} == {candidate.event_id}
    with sqlite3.connect(path) as con:
        assert con.execute("SELECT count(*) FROM outcome_events").fetchone()[0] == 1


def test_injected_relation_cycle_fails_closed(tmp_path):
    path = tmp_path / "cycle.db"
    trace(path)
    event(path, "a")
    event(path, "b")
    with sqlite3.connect(path) as con:
        con.execute("DROP TRIGGER relation_validate")
        con.execute(
            "INSERT INTO outcome_event_relations VALUES('r1','a','b','replaces','structural_operator.v1',1)"
        )
        con.execute(
            "INSERT INTO outcome_event_relations VALUES('r2','b','a','replaces','structural_operator.v1',2)"
        )
    with pytest.raises(RuntimeError, match="cycle"):
        effective_events(path)
    from correction_aware_learning.recurrence import evaluate_recurrence
    from correction_aware_learning.schema import verify_schema

    assert verify_schema(path)
    with pytest.raises(RuntimeError, match="cycle"):
        evaluate_recurrence(path)
