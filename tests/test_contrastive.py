from dataclasses import FrozenInstanceError
import math
import pytest
from correction_aware_learning.contrastive import EpisodeFact, build_contrastive_set, recurrence_band


def fact(i, outcome, recurrence=1, tool="terminal", category="verification", taxonomy="wrong_scope"):
    return EpisodeFact(i, tool, category, taxonomy, outcome, recurrence)


def test_facts_are_frozen_minimal_and_pools_are_deterministic_and_deduplicated():
    facts=[fact("b","negative",3),fact("a","positive",1),fact("c","corrected",4),fact("b","negative",3)]
    result=build_contrastive_set(facts)
    assert [x.episode_id for x in result.positive]==["a"]
    assert [x.episode_id for x in result.negative]==["b"]
    assert [x.episode_id for x in result.corrected]==["c"]
    assert result.hints == ("Prefer verified outcomes over repeated failures.", "Treat corrections as evidence, not permission to activate behavior.")
    with pytest.raises(FrozenInstanceError): facts[0].tool_name="x"

@pytest.mark.parametrize("field,value", [("tool_name","browser"),("category","secret"),("taxonomy_code","made_up"),("outcome","raw")])
def test_allowlists_fail_closed(field,value):
    args=dict(episode_id="x",tool_name="terminal",category="verification",taxonomy_code="wrong_scope",outcome="positive",recurrence=1)
    args[field]=value
    with pytest.raises(ValueError): EpisodeFact(**args)

@pytest.mark.parametrize("value", [float("nan"),float("inf"),-1,True])
def test_recurrence_is_finite(value):
    with pytest.raises(ValueError): fact("x","positive",value)

def test_bands_are_non_overlapping_at_boundaries():
    assert [recurrence_band(x) for x in (0,1,2,3,4,5)] == ["isolated","isolated","recurring","recurring","established","established"]
