"""Narrow JSON CLI; deliberately excludes generic mutation and activation commands."""
from __future__ import annotations
import argparse,json,sqlite3,sys
from pathlib import Path
from . import __version__
from .evaluation import run_demo
from .pytest_capture import classify_foreground_pytest
from .recurrence import evaluate_recurrence
from .reports import public_count_report
from .store import append_authorized_pytest_candidate,append_trace_context,init_store

class Parser(argparse.ArgumentParser):
    def error(self,message): raise ValueError("invalid_arguments")
def _emit(value): print(json.dumps(value,sort_keys=True,separators=(",",":")))
def parser():
    p=Parser(prog="correction-aware-learning")
    p.add_argument("--version",action="store_true")
    sub=p.add_subparsers(dest="command")
    for name in ("init","register-trace","capture-pytest","recurrence","verify"):
        q=sub.add_parser(name);q.add_argument("--db",required=True)
        if name=="register-trace":
            q.add_argument("--trace-id",required=True);q.add_argument("--session-id");q.add_argument("--created-at",type=float)
    sub.add_parser("demo")
    return p
def main(argv=None):
    try:
        args=parser().parse_args(argv)
        if args.version:
            _emit({"version":__version__});return 0
        if not args.command: raise ValueError("invalid_arguments")
        if args.command=="init": init_store(args.db);_emit({"initialized":True});return 0
        if args.command=="register-trace":
            append_trace_context(args.db,trace_id=args.trace_id,session_id=args.session_id,created_at=args.created_at)
            _emit({"registered":True});return 0
        if args.command=="capture-pytest":
            try: payload=json.load(sys.stdin)
            except (json.JSONDecodeError,UnicodeError): _emit({"error":"invalid_json"});return 2
            if not isinstance(payload,dict): _emit({"error":"invalid_input"});return 2
            required={"trace_id","tool_call_id","tool_name","tool_arguments","tool_result"}
            if set(payload)!=required: _emit({"error":"capture_rejected"});return 3
            candidate=classify_foreground_pytest(**payload)
            if candidate is None: _emit({"error":"capture_rejected"});return 3
            event=append_authorized_pytest_candidate(args.db,candidate)
            _emit({"captured":True,"event_type":event.event_type.value});return 0
        if args.command=="recurrence": _emit(public_count_report(evaluate_recurrence(args.db)));return 0
        if args.command=="verify":
            if not Path(args.db).exists(): raise ValueError("database_not_found")
            with sqlite3.connect(args.db) as con: integrity=con.execute("PRAGMA integrity_check").fetchone()[0]
            report=public_count_report(evaluate_recurrence(args.db));_emit({"ok":integrity=="ok","shadow_only":report["shadow_only"],"activation_allowed":report["activation_allowed"]});return 0 if integrity=="ok" else 4
        if args.command=="demo":
            result=run_demo();_emit(result);return 0 if result["ok"] else 4
    except (TypeError,ValueError,sqlite3.Error) as exc:
        code="invalid_arguments" if str(exc)=="invalid_arguments" else "operation_failed"
        _emit({"error":code});return 2 if code=="invalid_arguments" else 4
if __name__=="__main__": raise SystemExit(main())
