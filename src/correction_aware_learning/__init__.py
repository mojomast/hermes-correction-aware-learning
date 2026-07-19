"""Public API for the standalone correction-aware-learning core."""
from .model import *
from .store import (init_store,append_trace_context,append_outcome_event,append_relation,
 historical_events,effective_events,correction_pairs,outcome_counts,append_authorized_pytest_candidate)
from .pytest_capture import classify_foreground_pytest
from .capture_buffer import CaptureBuffer
from .recurrence import evaluate_recurrence
from .reports import public_count_report
from .contrastive import EpisodeFact, ContrastiveSet, build_contrastive_set, recurrence_band
from .evaluation import run_demo
__version__="0.1.0"
