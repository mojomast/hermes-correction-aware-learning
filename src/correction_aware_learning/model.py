"""Strict immutable value objects for correction-aware learning."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum

class StrEnum(str, Enum):
    def __str__(self) -> str: return self.value

class EventType(StrEnum):
    USER_CORRECTION="user_correction"; USER_REJECTION="user_rejection"; USER_CONFIRMATION="user_confirmation"
    VERIFICATION_PASSED="verification_passed"; VERIFICATION_FAILED="verification_failed"
    ASSUMPTION_INVALIDATED="assumption_invalidated"; WRONG_SCOPE="wrong_scope"
    DUPLICATE_PROPOSAL="duplicate_proposal"; UNSUPPORTED_CLAIM="unsupported_claim"
    PREMATURE_COMPLETION="premature_completion"; ROLLBACK_REQUIRED="rollback_required"
    REPEATED_TOOL_FAILURE="repeated_tool_failure"
class EvidenceSource(StrEnum): USER="user"; VERIFIER="verifier"; EVALUATOR="evaluator"; OPERATOR="operator"; SYSTEM="system"
class Polarity(StrEnum): POSITIVE="positive"; NEGATIVE="negative"; NEUTRAL="neutral"
class RelationKind(StrEnum): CORRECTS="corrects"; RETRACTS="retracts"; REPLACES="replaces"
class TaxonomyCode(StrEnum):
    DUPLICATE_EXISTING_CAPABILITY="duplicate_existing_capability"; WRONG_LIVE_CHECKOUT="wrong_live_checkout"
    WRONG_SCOPE="wrong_scope"; INSPECT_BEFORE_EDIT="inspect_before_edit"; PREREQUISITE_NOT_CHECKED="prerequisite_not_checked"
    PREMATURE_COMPLETION="premature_completion"; VERIFICATION_MISSING="verification_missing"
    UNSUPPORTED_CLAIM="unsupported_claim"; STALE_CONTEXT="stale_context"; REPEATED_TOOL_FAILURE="repeated_tool_failure"

OPERATOR_RELATION_PRODUCER="structural_operator.v1"

@dataclass(frozen=True)
class TraceContext: trace_id:str; session_id:str|None; created_at:float
@dataclass(frozen=True)
class OutcomeEvent:
    event_id:str; trace_id:str; event_type:EventType; source:EvidenceSource; polarity:Polarity
    confidence:float; taxonomy_code:TaxonomyCode|None; created_at:float
    evidence_digest:str|None=None; supersedes_event_id:str|None=None
@dataclass(frozen=True)
class OutcomeRelation:
    relation_id:str; source_event_id:str; target_event_id:str; relation_kind:RelationKind; producer:str; created_at:float
@dataclass(frozen=True)
class CorrectionPair: replacement_trace_id:str; original_trace_id:str; taxonomy_code:TaxonomyCode
