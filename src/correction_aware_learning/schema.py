"""SQLite schema owned exclusively by this package."""
from .model import EventType, EvidenceSource, Polarity, RelationKind, TaxonomyCode

def values(enum): return ",".join("'"+x.value+"'" for x in enum)
SCHEMA=f"""
CREATE TABLE IF NOT EXISTS trace_contexts(trace_id TEXT PRIMARY KEY,session_id TEXT,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS outcome_events(
 event_id TEXT PRIMARY KEY,trace_id TEXT NOT NULL,event_type TEXT NOT NULL,source TEXT NOT NULL,polarity TEXT NOT NULL,
 confidence REAL NOT NULL,taxonomy_code TEXT,created_at REAL NOT NULL,evidence_digest TEXT,supersedes_event_id TEXT,
 FOREIGN KEY(trace_id) REFERENCES trace_contexts(trace_id),
 CHECK(event_type IN ({values(EventType)})),CHECK(source IN ({values(EvidenceSource)})),CHECK(polarity IN ({values(Polarity)})),
 CHECK(confidence>=0 AND confidence<=1),CHECK(taxonomy_code IS NULL OR taxonomy_code IN ({values(TaxonomyCode)})));
CREATE TABLE IF NOT EXISTS outcome_event_relations(
 relation_id TEXT PRIMARY KEY,source_event_id TEXT NOT NULL,target_event_id TEXT NOT NULL,relation_kind TEXT NOT NULL,
 producer TEXT NOT NULL,created_at REAL NOT NULL,CHECK(source_event_id<>target_event_id),CHECK(relation_kind IN ({values(RelationKind)})));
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
"""
