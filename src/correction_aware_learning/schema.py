"""Canonical SQLite schema and exact schema verification."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .model import EventType, EvidenceSource, Polarity, RelationKind, TaxonomyCode

SCHEMA_VERSION = 1


def _values(enum: type) -> str:
    return ",".join(f"'{item.value}'" for item in enum)


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS trace_contexts(trace_id TEXT PRIMARY KEY,session_id TEXT,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcome_events(
 event_id TEXT PRIMARY KEY,trace_id TEXT NOT NULL,event_type TEXT NOT NULL,source TEXT NOT NULL,polarity TEXT NOT NULL,
 confidence REAL NOT NULL,taxonomy_code TEXT,created_at REAL NOT NULL,evidence_digest TEXT,supersedes_event_id TEXT,
 FOREIGN KEY(trace_id) REFERENCES trace_contexts(trace_id),
 CHECK(event_type IN ({_values(EventType)})),CHECK(source IN ({_values(EvidenceSource)})),CHECK(polarity IN ({_values(Polarity)})),
 CHECK(confidence>=0 AND confidence<=1),CHECK(taxonomy_code IS NULL OR taxonomy_code IN ({_values(TaxonomyCode)})));
CREATE TABLE IF NOT EXISTS outcome_event_relations(
 relation_id TEXT PRIMARY KEY,source_event_id TEXT NOT NULL,target_event_id TEXT NOT NULL,relation_kind TEXT NOT NULL,
 producer TEXT NOT NULL,created_at REAL NOT NULL,CHECK(source_event_id<>target_event_id),CHECK(relation_kind IN ({_values(RelationKind)})));
CREATE INDEX IF NOT EXISTS outcome_trace_order ON outcome_events(trace_id,created_at DESC,event_id DESC);
CREATE INDEX IF NOT EXISTS relation_source ON outcome_event_relations(source_event_id);
CREATE INDEX IF NOT EXISTS relation_target ON outcome_event_relations(target_event_id);
CREATE TRIGGER IF NOT EXISTS trace_no_update BEFORE UPDATE ON trace_contexts BEGIN SELECT RAISE(ABORT,'trace_contexts are immutable'); END;
CREATE TRIGGER IF NOT EXISTS trace_no_delete BEFORE DELETE ON trace_contexts BEGIN SELECT RAISE(ABORT,'trace_contexts are immutable'); END;
CREATE TRIGGER IF NOT EXISTS trace_no_replace BEFORE INSERT ON trace_contexts WHEN EXISTS(SELECT 1 FROM trace_contexts WHERE trace_id=NEW.trace_id) BEGIN SELECT RAISE(ABORT,'trace context exists'); END;
CREATE TRIGGER IF NOT EXISTS event_no_update BEFORE UPDATE ON outcome_events BEGIN SELECT RAISE(ABORT,'outcome_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS event_no_delete BEFORE DELETE ON outcome_events BEGIN SELECT RAISE(ABORT,'outcome_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS event_no_replace BEFORE INSERT ON outcome_events WHEN EXISTS(SELECT 1 FROM outcome_events WHERE event_id=NEW.event_id) BEGIN SELECT RAISE(ABORT,'event exists'); END;
CREATE TRIGGER IF NOT EXISTS relation_no_update BEFORE UPDATE ON outcome_event_relations BEGIN SELECT RAISE(ABORT,'relations are append-only'); END;
CREATE TRIGGER IF NOT EXISTS relation_no_delete BEFORE DELETE ON outcome_event_relations BEGIN SELECT RAISE(ABORT,'relations are append-only'); END;
CREATE TRIGGER IF NOT EXISTS relation_no_replace BEFORE INSERT ON outcome_event_relations WHEN EXISTS(SELECT 1 FROM outcome_event_relations WHERE relation_id=NEW.relation_id) BEGIN SELECT RAISE(ABORT,'relation exists'); END;
CREATE TRIGGER IF NOT EXISTS relation_validate BEFORE INSERT ON outcome_event_relations BEGIN
 SELECT CASE WHEN NEW.producer<>'structural_operator.v1' THEN RAISE(ABORT,'unauthorized relation producer') END;
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM outcome_events WHERE event_id=NEW.source_event_id)
                   OR NOT EXISTS(SELECT 1 FROM outcome_events WHERE event_id=NEW.target_event_id)
             THEN RAISE(ABORT,'relation endpoint does not exist') END;
 SELECT CASE WHEN NEW.relation_kind='retracts'
                   AND NOT EXISTS(SELECT 1 FROM outcome_events WHERE event_id=NEW.source_event_id AND source='operator')
             THEN RAISE(ABORT,'retraction source must be operator') END;
 SELECT CASE WHEN EXISTS(
   WITH RECURSIVE reach(id) AS (
    SELECT target_event_id FROM outcome_event_relations WHERE source_event_id=NEW.target_event_id
    UNION SELECT supersedes_event_id FROM outcome_events WHERE event_id=NEW.target_event_id AND supersedes_event_id IS NOT NULL
    UNION SELECT r.target_event_id FROM outcome_event_relations r JOIN reach x ON r.source_event_id=x.id
    UNION SELECT e.supersedes_event_id FROM outcome_events e JOIN reach x ON e.event_id=x.id WHERE e.supersedes_event_id IS NOT NULL
   ) SELECT 1 FROM reach WHERE id=NEW.source_event_id
 ) THEN RAISE(ABORT,'relation cycle') END;
END;
PRAGMA user_version={SCHEMA_VERSION};
"""


def _normalized(sql: str) -> str:
    return re.sub(r"\s+", " ", sql.strip()).lower()


def _objects(connection: sqlite3.Connection) -> dict[tuple[str, str], str]:
    rows = connection.execute(
        "SELECT type,name,sql FROM sqlite_master "
        "WHERE name NOT LIKE 'sqlite_%' AND type IN ('table','index','trigger','view')"
    )
    return {(kind, name): _normalized(sql) for kind, name, sql in rows}


def _expected_objects() -> dict[tuple[str, str], str]:
    with sqlite3.connect(":memory:") as connection:
        connection.executescript(SCHEMA)
        return _objects(connection)


EXPECTED_OBJECTS = _expected_objects()


def verify_schema(path: str | Path) -> list[str]:
    """Return integrity/schema failures; an empty list means the owned DB is exact."""
    database = Path(path)
    if not database.is_file():
        return ["database_not_found"]
    failures: list[str] = []
    try:
        uri = database.resolve().as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True) as connection:
            connection.execute("PRAGMA query_only=ON")
            if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                failures.append("integrity_check")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                failures.append("foreign_key_check")
            if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                failures.append("schema_version")
            if _objects(connection) != EXPECTED_OBJECTS:
                failures.append("schema_objects")
    except sqlite3.Error:
        failures.append("database_unreadable")
    return failures
