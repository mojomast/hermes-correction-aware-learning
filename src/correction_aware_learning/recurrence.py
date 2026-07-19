"""Read-only trusted-root recurrence lifecycle evaluation."""

from __future__ import annotations
import uuid
from pathlib import Path
from .model import TaxonomyCode, EventType, EvidenceSource, Polarity
from .store import (
    _effective_ids,
    _event,
    _exists,
    _ro,
    correction_pairs,
    MAX_QUERY_LIMIT,
)

SCHEMA_VERSION = "shadow_recurrence_report.v1"
POLICY_VERSION = "shadow_lesson_lifecycle.v1"
NAMESPACE = uuid.UUID("fb89fe52-8894-59ca-9f84-568982895cca")


def _lifecycle(roots: int, eligible: bool) -> tuple[int, str]:
    if eligible:
        return 3, "activation_eligible"
    if roots >= 2:
        return 2, "candidate"
    if roots == 1:
        return 1, "observed"
    return 0, "absent"


def _lesson(code, historical, effective, sessions, pairs, h_events, e_events):
    roots = len(effective)
    eligible = roots >= 3 and len(sessions) >= 2 and pairs > 0
    lifecycle_state, state = _lifecycle(roots, eligible)
    return {
        "lesson_id": "lesson:"
        + str(uuid.uuid5(NAMESPACE, POLICY_VERSION + "\0" + code.value)),
        "taxonomy_code": code.value,
        "lifecycle_state": lifecycle_state,
        "state": state,
        "historical_event_count": h_events,
        "effective_event_count": e_events,
        "historical_root_count": len(historical),
        "effective_root_count": roots,
        "session_count": len(sessions),
        "valid_strict_corrected_pair_count": pairs,
        "activation_eligible": eligible,
        "active": False,
        "rejected": False,
        "shadow_only": True,
        "activation_allowed": False,
        "prompt_modified": False,
    }


def evaluate_recurrence(path, *, limit=MAX_QUERY_LIMIT):
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be positive")
    data = []
    sessions_by_trace = {}
    effective_ids = set()
    historical_count = 0
    if Path(path).exists():
        con = _ro(path)
        with con:
            if _exists(con, "outcome_events"):
                rows = con.execute("SELECT * FROM outcome_events").fetchall()
                data = [_event(r) for r in rows]
                effective_ids = set(_effective_ids(con))
                historical_count = len(data)
                if _exists(con, "trace_contexts"):
                    sessions_by_trace = {
                        r[0]: r[1]
                        for r in con.execute(
                            "SELECT trace_id,session_id FROM trace_contexts WHERE session_id IS NOT NULL"
                        )
                    }
    historical = {c: set() for c in TaxonomyCode}
    effective = {c: set() for c in TaxonomyCode}
    he = {c: 0 for c in TaxonomyCode}
    ee = {c: 0 for c in TaxonomyCode}
    for e in data:
        if (
            e.taxonomy_code
            and e.source is EvidenceSource.USER
            and e.polarity is Polarity.NEGATIVE
            and e.confidence >= 0.9
        ):
            historical[e.taxonomy_code].add(e.trace_id)
            he[e.taxonomy_code] += 1
            if e.event_id in effective_ids:
                effective[e.taxonomy_code].add(e.trace_id)
                ee[e.taxonomy_code] += 1
    trace_ids = list(dict.fromkeys(e.trace_id for e in data))
    pairs = []
    for start in range(0, len(trace_ids), MAX_QUERY_LIMIT):
        pairs.extend(correction_pairs(path, trace_ids[start : start + MAX_QUERY_LIMIT]))
    pair_counts = {
        c: len(
            {
                (p.replacement_trace_id, p.original_trace_id)
                for p in pairs
                if p.taxonomy_code is c
            }
        )
        for c in TaxonomyCode
    }
    lessons = []
    for code in sorted(TaxonomyCode, key=lambda x: x.value):
        sessions = {
            sessions_by_trace[r] for r in effective[code] if r in sessions_by_trace
        }
        lessons.append(
            _lesson(
                code,
                historical[code],
                effective[code],
                sessions,
                pair_counts[code],
                he[code],
                ee[code],
            )
        )
    verifier = {
        "historical_pass": 0,
        "historical_fail": 0,
        "effective_pass": 0,
        "effective_fail": 0,
    }
    for e in data:
        if e.source is EvidenceSource.VERIFIER and e.event_type in (
            EventType.VERIFICATION_PASSED,
            EventType.VERIFICATION_FAILED,
        ):
            key = "pass" if e.event_type is EventType.VERIFICATION_PASSED else "fail"
            verifier["historical_" + key] += 1
            if e.event_id in effective_ids:
                verifier["effective_" + key] += 1
    effective_count = len(effective_ids)
    return {
        "schema_version": SCHEMA_VERSION,
        "policy_version": POLICY_VERSION,
        "policy": {
            "observed_minimum_roots": 1,
            "candidate_minimum_roots": 2,
            "eligibility_minimum_roots": 3,
            "eligibility_minimum_sessions": 2,
            "strict_corrected_pair_required": True,
        },
        "shadow_only": True,
        "activation_allowed": False,
        "prompt_modified": False,
        "historical_event_count": historical_count,
        "effective_event_count": effective_count,
        "captured_verifier_counts": verifier,
        "candidate_lesson_count": sum(x["lifecycle_state"] >= 2 for x in lessons),
        "activation_eligible_lesson_count": sum(
            x["activation_eligible"] for x in lessons
        ),
        "active_lesson_count": 0,
        "lessons": lessons[: min(limit, MAX_QUERY_LIMIT)],
        "privacy": {
            "raw_content_exported": False,
            "raw_user_text_read": False,
            "raw_prompt_read": False,
            "raw_tool_payloads_read": False,
            "evidence_digests_exported": False,
            "store_identifiers_exported": False,
        },
    }
