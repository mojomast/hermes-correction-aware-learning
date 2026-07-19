"""Append-only SQLite store and effective-evidence queries."""

from __future__ import annotations
import math
import re
import sqlite3
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from .model import (
    CorrectionPair,
    EvidenceSource,
    EventType,
    OPERATOR_RELATION_PRODUCER,
    OutcomeEvent,
    OutcomeRelation,
    Polarity,
    RelationKind,
    TaxonomyCode,
    TraceContext,
)
from .schema import SCHEMA

OPAQUE = re.compile(r"^[A-Za-z0-9._:-]{1,256}$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
MAX_QUERY_LIMIT = 200


def _rw(path):
    con = sqlite3.connect(str(Path(path)), timeout=3)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _ro(path):
    # as_uri() quotes URI delimiters and Unicode. mode=ro prevents redirects
    # and accidental creation when a path contains ?, #, or literal %.
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=3)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    return con


def _exists(con, table):
    return (
        con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        is not None
    )


def init_store(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with _rw(path) as con:
        con.executescript(SCHEMA)


def _id(name, value, maxlen=256):
    if not isinstance(value, str) or len(value) > maxlen or not OPAQUE.fullmatch(value):
        raise ValueError(f"{name} must be an opaque identifier")


def _finite(name, value):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or float(value) < 0
    ):
        raise ValueError(f"{name} must be finite and non-negative")
    return float(value)


def _enum(cls, value, name):
    try:
        return cls(value)
    except (ValueError, TypeError):
        raise ValueError(f"invalid {name}: {value!r}") from None


def append_trace_context(path, *, trace_id, session_id=None, created_at=None):
    _id("trace_id", trace_id)
    if session_id is not None:
        _id("session_id", session_id)
    created_at = _finite(
        "created_at", time.time() if created_at is None else created_at
    )
    init_store(path)
    with _rw(path) as con:
        row = con.execute(
            "SELECT * FROM trace_contexts WHERE trace_id=?", (trace_id,)
        ).fetchone()
        if row:
            existing = TraceContext(**dict(row))
            if existing == TraceContext(trace_id, session_id, created_at):
                return existing
            raise ValueError("conflicting trace context")
        con.execute(
            "INSERT INTO trace_contexts VALUES(?,?,?)",
            (trace_id, session_id, created_at),
        )
    return TraceContext(trace_id, session_id, created_at)


def append_outcome_event(
    path,
    *,
    trace_id,
    event_type,
    source,
    polarity,
    confidence,
    taxonomy_code=None,
    evidence_digest=None,
    supersedes_event_id=None,
    event_id=None,
    created_at=None,
):
    _id("trace_id", trace_id)
    event_type = _enum(EventType, event_type, "event_type")
    source = _enum(EvidenceSource, source, "source")
    polarity = _enum(Polarity, polarity, "polarity")
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not math.isfinite(float(confidence))
        or not 0 <= float(confidence) <= 1
    ):
        raise ValueError("confidence must be finite and between 0 and 1")
    taxonomy_code = (
        None
        if taxonomy_code is None
        else _enum(TaxonomyCode, taxonomy_code, "taxonomy_code")
    )
    if evidence_digest is not None and (
        not isinstance(evidence_digest, str) or not DIGEST.fullmatch(evidence_digest)
    ):
        raise ValueError("invalid evidence digest")
    event_id = event_id or str(uuid.uuid4())
    _id("event_id", event_id, 128)
    if supersedes_event_id is not None:
        _id("supersedes_event_id", supersedes_event_id, 128)
    created_at = _finite(
        "created_at", time.time() if created_at is None else created_at
    )
    init_store(path)
    with _rw(path) as con:
        if not con.execute(
            "SELECT 1 FROM trace_contexts WHERE trace_id=?", (trace_id,)
        ).fetchone():
            raise ValueError("trace context does not exist")
        if (
            supersedes_event_id
            and not con.execute(
                "SELECT 1 FROM outcome_events WHERE event_id=?", (supersedes_event_id,)
            ).fetchone()
        ):
            raise ValueError("superseded event does not exist")
        con.execute(
            "INSERT INTO outcome_events VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                event_id,
                trace_id,
                event_type.value,
                source.value,
                polarity.value,
                float(confidence),
                None if taxonomy_code is None else taxonomy_code.value,
                created_at,
                evidence_digest,
                supersedes_event_id,
            ),
        )
    return OutcomeEvent(
        event_id,
        trace_id,
        event_type,
        source,
        polarity,
        float(confidence),
        taxonomy_code,
        created_at,
        evidence_digest,
        supersedes_event_id,
    )


def _event(row):
    d = dict(row)
    d.pop("append_seq", None)
    d["event_type"] = EventType(d["event_type"])
    d["source"] = EvidenceSource(d["source"])
    d["polarity"] = Polarity(d["polarity"])
    d["taxonomy_code"] = (
        TaxonomyCode(d["taxonomy_code"]) if d["taxonomy_code"] else None
    )
    return OutcomeEvent(**d)


def _relation(row):
    d = dict(row)
    d["relation_kind"] = RelationKind(d["relation_kind"])
    return OutcomeRelation(**d)


def append_relation(
    path,
    *,
    source_event_id,
    target_event_id,
    relation_kind,
    producer,
    relation_id=None,
    created_at=None,
):
    _id("source_event_id", source_event_id, 128)
    _id("target_event_id", target_event_id, 128)
    if source_event_id == target_event_id:
        raise ValueError("relation cannot self-link")
    relation_kind = _enum(RelationKind, relation_kind, "relation kind")
    if producer != OPERATOR_RELATION_PRODUCER:
        raise ValueError("unauthorized producer")
    deterministic = "relation:" + str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            "\0".join(
                (source_event_id, target_event_id, relation_kind.value, producer)
            ),
        )
    )
    relation_id = relation_id or deterministic
    _id("relation_id", relation_id, 128)
    created_at = _finite(
        "created_at", time.time() if created_at is None else created_at
    )
    init_store(path)
    with _rw(path) as con:
        row = con.execute(
            "SELECT * FROM outcome_event_relations WHERE relation_id=?", (relation_id,)
        ).fetchone()
        if row:
            existing = _relation(row)
            if (
                existing.source_event_id,
                existing.target_event_id,
                existing.relation_kind,
                existing.producer,
            ) == (source_event_id, target_event_id, relation_kind, producer):
                return existing
            raise ValueError("conflicting relation")
        rows = con.execute(
            "SELECT event_id,source FROM outcome_events WHERE event_id IN (?,?)",
            (source_event_id, target_event_id),
        ).fetchall()
        if len(rows) != 2:
            raise ValueError("relation endpoint does not exist")
        sources = {r["event_id"]: r["source"] for r in rows}
        if (
            relation_kind is RelationKind.RETRACTS
            and sources[source_event_id] != EvidenceSource.OPERATOR.value
        ):
            raise ValueError("unauthorized retraction source")
        cycle = con.execute(
            """
            WITH RECURSIVE reach(id) AS (
                SELECT target_event_id
                  FROM outcome_event_relations
                 WHERE source_event_id = ?
                UNION
                SELECT supersedes_event_id
                  FROM outcome_events
                 WHERE event_id = ? AND supersedes_event_id IS NOT NULL
                UNION
                SELECT relation.target_event_id
                  FROM outcome_event_relations AS relation
                  JOIN reach ON relation.source_event_id = reach.id
                UNION
                SELECT event.supersedes_event_id
                  FROM outcome_events AS event
                  JOIN reach ON event.event_id = reach.id
                 WHERE event.supersedes_event_id IS NOT NULL
            )
            SELECT 1 FROM reach WHERE id = ? LIMIT 1
            """,
            (target_event_id, target_event_id, source_event_id),
        ).fetchone()
        if cycle:
            raise ValueError("relation would create a cycle")
        con.execute(
            "INSERT INTO outcome_event_relations VALUES(?,?,?,?,?,?)",
            (
                relation_id,
                source_event_id,
                target_event_id,
                relation_kind.value,
                producer,
                created_at,
            ),
        )
    return OutcomeRelation(
        relation_id,
        source_event_id,
        target_event_id,
        relation_kind,
        producer,
        created_at,
    )


def _effective_ids(con):
    ids = {r[0] for r in con.execute("SELECT event_id FROM outcome_events")}
    incoming = defaultdict(set)
    outgoing = defaultdict(set)
    if _exists(con, "outcome_event_relations"):
        for s, t in con.execute(
            "SELECT source_event_id,target_event_id FROM outcome_event_relations WHERE relation_kind IN ('retracts','replaces')"
        ):
            if s in ids and t in ids:
                incoming[t].add(s)
                outgoing[s].add(t)
    degree = {x: len(incoming[x]) for x in ids}
    ready = deque(sorted(x for x in ids if degree[x] == 0))
    effective = {}
    while ready:
        x = ready.popleft()
        effective[x] = not any(effective.get(s, False) for s in incoming[x])
        for t in sorted(outgoing[x]):
            degree[t] -= 1
            if degree[t] == 0:
                ready.append(t)
    if len(effective) != len(ids):
        raise RuntimeError("corrupt relation cycle")
    return frozenset(x for x, v in effective.items() if v)


def historical_events(path, *, trace_id=None, limit=MAX_QUERY_LIMIT):
    if not Path(path).exists():
        return []
    with _ro(path) as con:
        if not _exists(con, "outcome_events"):
            return []
        rows = con.execute(
            "SELECT * FROM outcome_events"
            + (" WHERE trace_id=?" if trace_id else "")
            + " ORDER BY created_at DESC,event_id DESC LIMIT ?",
            (
                (trace_id, int(min(max(limit, 1), MAX_QUERY_LIMIT)))
                if trace_id
                else (int(min(max(limit, 1), MAX_QUERY_LIMIT)),)
            ),
        ).fetchall()
    return [_event(r) for r in rows]


def effective_events(path, *, trace_id=None, limit=MAX_QUERY_LIMIT):
    if not Path(path).exists():
        return []
    with _ro(path) as con:
        if not _exists(con, "outcome_events"):
            return []
        ids = _effective_ids(con)
        rows = con.execute(
            "SELECT * FROM outcome_events"
            + (" WHERE trace_id=?" if trace_id else "")
            + " ORDER BY created_at DESC,event_id DESC",
            ((trace_id,) if trace_id else ()),
        ).fetchall()
    return [_event(r) for r in rows if r["event_id"] in ids][
        : min(max(int(limit), 1), MAX_QUERY_LIMIT)
    ]


def correction_pairs(path, replacement_trace_ids, limit=MAX_QUERY_LIMIT):
    unique = list(dict.fromkeys(replacement_trace_ids))
    if len(unique) > MAX_QUERY_LIMIT:
        raise ValueError("at most 200 trace IDs")
    if not unique or not Path(path).exists():
        return []
    with _ro(path) as con:
        if not _exists(con, "outcome_events"):
            return []
        effective = _effective_ids(con)
        records = [
            (_event(r), r["append_seq"])
            for r in con.execute(
                "SELECT rowid AS append_seq,* FROM outcome_events"
            ).fetchall()
        ]
    events = [event for event, _ in records]
    sequence = {event.event_id: seq for event, seq in records}
    byid = {e.event_id: e for e in events}
    result = []
    for c in sorted(events, key=lambda e: sequence[e.event_id], reverse=True):
        if (
            c.trace_id not in unique
            or c.event_id not in effective
            or c.event_type is not EventType.USER_CORRECTION
            or c.source is not EvidenceSource.USER
            or c.polarity is not Polarity.POSITIVE
            or c.confidence < 0.9
            or not c.taxonomy_code
            or not c.supersedes_event_id
        ):
            continue
        o = byid.get(c.supersedes_event_id)
        if (
            not o
            or o.event_id not in effective
            or o.trace_id == c.trace_id
            or o.source is not EvidenceSource.USER
            or o.polarity is not Polarity.NEGATIVE
            or o.confidence < 0.9
            or o.taxonomy_code != c.taxonomy_code
        ):
            continue
        verifiers = [
            v
            for v in events
            if v.event_id in effective
            and v.trace_id == c.trace_id
            and v.source is EvidenceSource.VERIFIER
            and v.confidence >= 0.9
            and (
                (
                    v.event_type is EventType.VERIFICATION_PASSED
                    and v.polarity is Polarity.POSITIVE
                )
                or (
                    v.event_type is EventType.VERIFICATION_FAILED
                    and v.polarity is Polarity.NEGATIVE
                )
            )
            and sequence[v.event_id] > sequence[c.event_id]
            and v.created_at >= c.created_at
        ]
        if (
            verifiers
            and max(verifiers, key=lambda v: sequence[v.event_id]).event_type
            is EventType.VERIFICATION_PASSED
        ):
            result.append(CorrectionPair(c.trace_id, o.trace_id, c.taxonomy_code))
    return result[: min(max(int(limit), 1), MAX_QUERY_LIMIT)]


def outcome_counts(path, historical=False):
    events = (
        historical_events(path, limit=MAX_QUERY_LIMIT)
        if historical
        else effective_events(path, limit=MAX_QUERY_LIMIT)
    )
    # complete counts, not query-cap counts
    if Path(path).exists():
        with _ro(path) as con:
            if _exists(con, "outcome_events"):
                ids = None if historical else _effective_ids(con)
                rows = con.execute(
                    "SELECT event_type,polarity,taxonomy_code,event_id FROM outcome_events"
                ).fetchall()
                rows = [r for r in rows if ids is None or r["event_id"] in ids]
            else:
                rows = []
    else:
        rows = []
    result = {
        "event_count": len(rows),
        "event_type_counts": {},
        "polarity_counts": {},
        "taxonomy_counts": {},
    }
    for r in rows:
        for key, col in (
            ("event_type_counts", "event_type"),
            ("polarity_counts", "polarity"),
            ("taxonomy_counts", "taxonomy_code"),
        ):
            if r[col] is not None:
                result[key][r[col]] = result[key].get(r[col], 0) + 1
    return result


def append_authorized_pytest_candidate(path, candidate):
    from .pytest_capture import PytestCandidate, candidate_structure_valid

    if not isinstance(candidate, PytestCandidate) or not candidate_structure_valid(
        candidate
    ):
        raise ValueError("unauthorized or invalid structural candidate")
    fixed = {
        EventType.VERIFICATION_PASSED: Polarity.POSITIVE,
        EventType.VERIFICATION_FAILED: Polarity.NEGATIVE,
    }
    if candidate.event_type not in fixed:
        raise ValueError("unauthorized event type")
    expected = dict(
        trace_id=candidate.trace_id,
        event_type=candidate.event_type,
        source=EvidenceSource.VERIFIER,
        polarity=fixed[candidate.event_type],
        confidence=1.0,
        taxonomy_code=None,
        evidence_digest=None,
        supersedes_event_id=None,
        event_id=candidate.event_id,
    )
    if Path(path).exists():
        with _ro(path) as con:
            row = (
                con.execute(
                    "SELECT * FROM outcome_events WHERE event_id=?",
                    (candidate.event_id,),
                ).fetchone()
                if _exists(con, "outcome_events")
                else None
            )
        if row:
            old = _event(row)
            if all(getattr(old, k) == v for k, v in expected.items()):
                return old
            raise ValueError("conflicting duplicate outcome event")
    try:
        return append_outcome_event(path, **expected)
    except sqlite3.IntegrityError as exc:
        # An exact concurrent deterministic insert is successful idempotency.
        with _ro(path) as con:
            row = con.execute(
                "SELECT * FROM outcome_events WHERE event_id=?", (candidate.event_id,)
            ).fetchone()
        if row:
            old = _event(row)
            if all(getattr(old, k) == v for k, v in expected.items()):
                return old
        raise ValueError("conflicting duplicate outcome event") from exc
