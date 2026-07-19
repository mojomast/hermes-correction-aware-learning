"""Privacy-preserving contrastive projections over caller-supplied facts.

This module never reads episode stores.  Callers must first freeze and minimize their
own data into :class:`EpisodeFact`; arbitrary payloads are intentionally unsupported.
"""
from __future__ import annotations
from dataclasses import dataclass
import math, re
from typing import Iterable
from .model import TaxonomyCode

SAFE_TOOLS=frozenset({"terminal","pytest","operator","unknown"})
SAFE_CATEGORIES=frozenset({"verification","scope","prerequisite","claim","completion","tool_failure","duplicate"})
SAFE_TAXONOMIES=frozenset(x.value for x in TaxonomyCode)
OUTCOMES=frozenset({"positive","negative","corrected"})
HINTS=("Prefer verified outcomes over repeated failures.","Treat corrections as evidence, not permission to activate behavior.")
OPAQUE=re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
# Half-open intervals are exhaustive and cannot overlap.
RECURRENCE_THRESHOLDS=(("isolated",0.0,2.0),("recurring",2.0,4.0),("established",4.0,math.inf))

@dataclass(frozen=True)
class EpisodeFact:
    episode_id:str
    tool_name:str
    category:str
    taxonomy_code:str
    outcome:str
    recurrence:float
    def __post_init__(self):
        if not isinstance(self.episode_id,str) or not OPAQUE.fullmatch(self.episode_id): raise ValueError("episode_id must be opaque")
        for name,value,allowed in (("tool_name",self.tool_name,SAFE_TOOLS),("category",self.category,SAFE_CATEGORIES),("taxonomy_code",self.taxonomy_code,SAFE_TAXONOMIES),("outcome",self.outcome,OUTCOMES)):
            if value not in allowed: raise ValueError(f"unsafe {name}")
        if isinstance(self.recurrence,bool) or not isinstance(self.recurrence,(int,float)) or not math.isfinite(float(self.recurrence)) or self.recurrence<0: raise ValueError("recurrence must be finite and non-negative")
        object.__setattr__(self,"recurrence",float(self.recurrence))

@dataclass(frozen=True)
class ContrastiveSet:
    positive:tuple[EpisodeFact,...]
    negative:tuple[EpisodeFact,...]
    corrected:tuple[EpisodeFact,...]
    hints:tuple[str,...]=HINTS

def recurrence_band(value:float)->str:
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(float(value)) or value<0: raise ValueError("recurrence must be finite and non-negative")
    return next(name for name,lower,upper in RECURRENCE_THRESHOLDS if lower<=float(value)<upper)

def build_contrastive_set(facts:Iterable[EpisodeFact])->ContrastiveSet:
    """Validate, deduplicate and partition minimal facts in stable ID order."""
    if isinstance(facts,(str,bytes)): raise TypeError("facts must contain EpisodeFact objects")
    unique={}
    for fact in facts:
        if not isinstance(fact,EpisodeFact): raise TypeError("facts must contain EpisodeFact objects")
        old=unique.get(fact.episode_id)
        if old is not None and old!=fact: raise ValueError("conflicting duplicate episode_id")
        unique[fact.episode_id]=fact
    pools={name:[] for name in OUTCOMES}
    for fact in sorted(unique.values(),key=lambda x:x.episode_id): pools[fact.outcome].append(fact)
    return ContrastiveSet(tuple(pools["positive"]),tuple(pools["negative"]),tuple(pools["corrected"]))
