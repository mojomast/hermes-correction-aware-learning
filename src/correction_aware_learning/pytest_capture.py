"""Fail-closed classification for reviewed direct foreground pytest grammar."""
from __future__ import annotations
import hashlib,re,shlex
from dataclasses import dataclass
from typing import Any,Mapping
from .model import EventType
FOREGROUND_PYTEST_PRODUCER="foreground_pytest.v1"
OPAQUE=re.compile(r"^[A-Za-z0-9._:-]{1,256}$")
PYTHON=re.compile(r"^python(?:3(?:\.\d+)?)?$")
SHELL=frozenset(";&|<>`$\n\r\x00")
NONEXEC=frozenset({
    "--help","-h","--version","--collect-only","--collectonly","--co",
    "--fixtures","--funcargs","--fixtures-per-test","--fixturespertest","--markers",
    "--setup-plan","--setupplan","--setup-only","--setuponly",
    "--setup-show","--setupshow","--trace-config","--traceconfig",
})
@dataclass(frozen=True)
class PytestCommandReview: accepted:bool; grammar_version:str="direct_pytest.v1"
@dataclass(frozen=True)
class PytestCandidate: event_id:str; trace_id:str; tool_call_id:str; producer:str; event_type:EventType

def review_direct_pytest_command(command:object)->PytestCommandReview:
    if not isinstance(command,str) or not command.strip() or any(c in command for c in SHELL): return PytestCommandReview(False)
    try: words=shlex.split(command,posix=True)
    except ValueError: return PytestCommandReview(False)
    if not words:return PytestCommandReview(False)
    exe=words[0].rsplit("/",1)[-1]
    if exe in ("pytest","py.test"): args=words[1:]
    elif len(words)>=3 and PYTHON.fullmatch(exe) and words[1:3]==["-m","pytest"]: args=words[3:]
    else:return PytestCommandReview(False)
    accepted=not any(w in NONEXEC or any(w.startswith(x+"=") for x in NONEXEC if x.startswith("--")) for w in args)
    return PytestCommandReview(accepted)

def structural_event_id(trace_id:str,tool_call_id:str,producer:str=FOREGROUND_PYTEST_PRODUCER)->str:
    framed="".join(f"{len(v)}:{v}" for v in (trace_id,tool_call_id,producer))
    return "shadow:"+hashlib.sha256(framed.encode()).hexdigest()
def candidate_structure_valid(c:object)->bool:
    return isinstance(c,PytestCandidate) and c.producer==FOREGROUND_PYTEST_PRODUCER and bool(OPAQUE.fullmatch(c.trace_id) and OPAQUE.fullmatch(c.tool_call_id)) and c.event_id==structural_event_id(c.trace_id,c.tool_call_id)
def classify_foreground_pytest(*,trace_id:str,tool_call_id:str,tool_name:str,tool_arguments:Mapping[str,Any],tool_result:Mapping[str,Any])->PytestCandidate|None:
    if not isinstance(trace_id,str) or not OPAQUE.fullmatch(trace_id) or not isinstance(tool_call_id,str) or not OPAQUE.fullmatch(tool_call_id):return None
    if tool_name!="terminal" or not isinstance(tool_arguments,Mapping) or not isinstance(tool_result,Mapping):return None
    if tool_arguments.get("background",False) is not False or not review_direct_pytest_command(tool_arguments.get("command")).accepted:return None
    code=tool_result.get("exit_code")
    if isinstance(code,bool) or not isinstance(code,int) or code not in (0,1):return None
    typ=EventType.VERIFICATION_PASSED if code==0 else EventType.VERIFICATION_FAILED
    return PytestCandidate(structural_event_id(trace_id,tool_call_id),trace_id,tool_call_id,FOREGROUND_PYTEST_PRODUCER,typ)
