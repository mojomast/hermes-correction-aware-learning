import json
from correction_aware_learning.evaluation import run_demo

def test_demo_exercises_lifecycle_and_exports_counts_only(tmp_path):
    result=run_demo(tmp_path/"demo.db")
    assert result["ok"] is True
    assert all(result["checks"].values())
    assert result["checks"] == {
      "pytest_pass_fail":True,"idempotency":True,"correction_pair":True,
      "recurrence_eligibility":True,"retraction":True,"downgrade_recovery":True,
      "privacy_canaries":True}
    blob=json.dumps(result)
    for token in ("CANARY_USER","CANARY_PROMPT","CANARY_TOOL","trace_id","session_id","event_id","taxonomy_code"):
        assert token not in blob

def test_demo_rejects_existing_database(tmp_path):
    path=tmp_path/"x.db";path.write_bytes(b"x")
    import pytest
    with pytest.raises(ValueError,match="fresh"):
        run_demo(path)
