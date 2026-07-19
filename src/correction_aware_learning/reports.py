"""Strict count-only public recurrence projection."""
from __future__ import annotations

from .recurrence import POLICY_VERSION, SCHEMA_VERSION

PUBLIC_SCHEMA_VERSION = "shadow_recurrence_public.v1"
FIXED_POLICY = {
    "observed_minimum_roots": 1,
    "candidate_minimum_roots": 2,
    "eligibility_minimum_roots": 3,
    "eligibility_minimum_sessions": 2,
    "strict_corrected_pair_required": True,
}
COUNT_FIELDS = (
    "historical_event_count",
    "effective_event_count",
    "candidate_lesson_count",
    "activation_eligible_lesson_count",
    "active_lesson_count",
)
VERIFIER_FIELDS = (
    "historical_pass",
    "historical_fail",
    "effective_pass",
    "effective_fail",
)
PRIVACY_FIELDS = (
    "raw_content_exported",
    "raw_user_text_read",
    "raw_prompt_read",
    "raw_tool_payloads_read",
)
INTERNAL_PRIVACY_FIELDS = PRIVACY_FIELDS + (
    "evidence_digests_exported",
    "store_identifiers_exported",
)
REPORT_FIELDS = {
    "schema_version", "policy_version", "policy", "shadow_only",
    "activation_allowed", "prompt_modified", "historical_event_count",
    "effective_event_count", "captured_verifier_counts",
    "candidate_lesson_count", "activation_eligible_lesson_count",
    "active_lesson_count", "lessons", "privacy",
}


def _count(container: dict, key: str) -> int:
    value = container.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RuntimeError(f"invalid count: {key}")
    return value


def public_count_report(report: dict) -> dict:
    """Validate the complete fixed internal contract before projecting counts."""
    if not isinstance(report, dict):
        raise RuntimeError("invalid recurrence report")
    if set(report) != REPORT_FIELDS:
        raise RuntimeError("invalid recurrence report schema")
    if report.get("schema_version") != SCHEMA_VERSION:
        raise RuntimeError("unexpected recurrence schema")
    if report.get("policy_version") != POLICY_VERSION or report.get("policy") != FIXED_POLICY:
        raise RuntimeError("unexpected recurrence policy")
    if (
        report.get("shadow_only") is not True
        or report.get("activation_allowed") is not False
        or report.get("prompt_modified") is not False
    ):
        raise RuntimeError("shadow safety invariants failed closed")

    counts = {key: _count(report, key) for key in COUNT_FIELDS}
    if counts["active_lesson_count"] != 0:
        raise RuntimeError("shadow safety invariants failed closed")

    verifier = report.get("captured_verifier_counts")
    if not isinstance(verifier, dict) or set(verifier) != set(VERIFIER_FIELDS):
        raise RuntimeError("invalid verifier count schema")
    verifier_counts = {key: _count(verifier, key) for key in VERIFIER_FIELDS}

    privacy = report.get("privacy")
    if not isinstance(privacy, dict) or set(privacy) != set(INTERNAL_PRIVACY_FIELDS):
        raise RuntimeError("invalid privacy schema")
    if any(privacy[key] is not False for key in INTERNAL_PRIVACY_FIELDS):
        raise RuntimeError("privacy invariants failed closed")

    return {
        "schema_version": PUBLIC_SCHEMA_VERSION,
        "policy_version": POLICY_VERSION,
        "shadow_only": True,
        "activation_allowed": False,
        "prompt_modified": False,
        **counts,
        "active_lesson_count": 0,
        "captured_verifier_counts": verifier_counts,
        "privacy": {key: False for key in PRIVACY_FIELDS},
    }
