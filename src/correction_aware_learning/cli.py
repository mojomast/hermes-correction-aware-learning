"""Narrow JSON CLI without generic mutation or activation commands."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .evaluation import run_demo
from .pytest_capture import classify_foreground_pytest
from .recurrence import evaluate_recurrence
from .reports import public_count_report
from .schema import verify_schema
from .store import append_authorized_pytest_candidate, append_trace_context, init_store

MAX_STDIN_BYTES = 64 * 1024
MAX_JSON_DEPTH = 20
MAX_JSON_NODES = 10_000


class InputError(ValueError):
    pass


class CaptureRejected(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError("invalid_arguments")


def _emit(value: dict) -> None:
    print(json.dumps(value, sort_keys=True, separators=(",", ":")))


def parser() -> Parser:
    root = Parser(prog="correction-aware-learning")
    root.add_argument("--version", action="store_true")
    subcommands = root.add_subparsers(dest="command", parser_class=Parser)
    for name in ("init", "register-trace", "capture-pytest", "recurrence", "verify"):
        command = subcommands.add_parser(name)
        command.add_argument("--db", required=True)
        if name == "register-trace":
            command.add_argument("--trace-id", required=True)
            command.add_argument("--session-id")
            command.add_argument("--created-at", type=float)
    subcommands.add_parser("demo")
    return root


def _validate_json_shape(value: object, depth: int = 0) -> int:
    if depth > MAX_JSON_DEPTH:
        raise InputError("invalid_input")
    nodes = 1
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise InputError("invalid_input")
            nodes += _validate_json_shape(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            nodes += _validate_json_shape(child, depth + 1)
    if nodes > MAX_JSON_NODES:
        raise InputError("invalid_input")
    return nodes


def _read_json() -> object:
    raw = sys.stdin.buffer.read(MAX_STDIN_BYTES + 1)
    if len(raw) > MAX_STDIN_BYTES:
        raise InputError("input_too_large")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise InputError("invalid_json") from exc
    _validate_json_shape(value)
    return value


def main(argv=None) -> int:
    try:
        args = parser().parse_args(argv)
        if args.version:
            _emit({"version": __version__})
            return 0
        if not args.command:
            raise InputError("invalid_arguments")
        if args.command == "init":
            init_store(args.db)
            _emit({"initialized": True})
            return 0
        if args.command == "register-trace":
            try:
                append_trace_context(
                    args.db,
                    trace_id=args.trace_id,
                    session_id=args.session_id,
                    created_at=args.created_at,
                )
            except ValueError as exc:
                raise InputError("invalid_input") from exc
            _emit({"registered": True})
            return 0
        if args.command == "capture-pytest":
            payload = _read_json()
            required = {"trace_id", "tool_call_id", "tool_name", "tool_arguments", "tool_result"}
            if not isinstance(payload, dict) or set(payload) != required:
                raise CaptureRejected("capture_rejected")
            candidate = classify_foreground_pytest(**payload)
            if candidate is None:
                raise CaptureRejected("capture_rejected")
            event = append_authorized_pytest_candidate(args.db, candidate)
            _emit({"captured": True, "event_type": event.event_type.value})
            return 0
        if args.command == "recurrence":
            _emit(public_count_report(evaluate_recurrence(args.db)))
            return 0
        if args.command == "verify":
            failures = verify_schema(args.db)
            if failures:
                _emit({"ok": False})
                return 4
            # Exercise graph and projection invariants as part of verification.
            report = public_count_report(evaluate_recurrence(args.db))
            _emit({
                "ok": True,
                "shadow_only": report["shadow_only"],
                "activation_allowed": report["activation_allowed"],
            })
            return 0
        if args.command == "demo":
            result = run_demo()
            _emit(result)
            return 0 if result["ok"] else 4
    except InputError as exc:
        _emit({"error": str(exc)})
        return 2
    except CaptureRejected as exc:
        _emit({"error": str(exc)})
        return 3
    except (TypeError, ValueError, RuntimeError, sqlite3.Error, OSError):
        _emit({"error": "operation_failed"})
        return 4
    return 4


if __name__ == "__main__":
    raise SystemExit(main())
