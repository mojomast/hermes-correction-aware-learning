"""Count-only public report projection with fixed shadow invariants."""
def public_count_report(report:dict)->dict:
    if report.get("shadow_only") is not True or report.get("activation_allowed") is not False or report.get("prompt_modified") is not False or report.get("active_lesson_count") != 0:
        raise RuntimeError("shadow safety invariants failed closed")
    verifier=report.get("captured_verifier_counts",{})
    return {"schema_version":"shadow_recurrence_public.v1","policy_version":str(report.get("policy_version","")),
      "shadow_only":True,"activation_allowed":False,"prompt_modified":False,
      "historical_event_count":int(report.get("historical_event_count",0)),"effective_event_count":int(report.get("effective_event_count",0)),
      "candidate_lesson_count":int(report.get("candidate_lesson_count",0)),"activation_eligible_lesson_count":int(report.get("activation_eligible_lesson_count",0)),"active_lesson_count":0,
      "captured_verifier_counts":{k:int(verifier.get(k,0)) for k in ("historical_pass","historical_fail","effective_pass","effective_fail")},
      "privacy":{k:False for k in ("raw_content_exported","raw_user_text_read","raw_prompt_read","raw_tool_payloads_read")}}
