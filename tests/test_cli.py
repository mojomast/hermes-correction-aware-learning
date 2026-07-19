import json, os, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).parents[1]
def run(*args, stdin=None, env=None):
    e=os.environ.copy();e["PYTHONPATH"]=str(ROOT/"src");e.update(env or {})
    return subprocess.run([sys.executable,"-m","correction_aware_learning",*args],input=stdin,text=True,capture_output=True,env=e)

def test_version_init_register_recurrence_and_verify(tmp_path):
    db=tmp_path/"x.db"
    assert json.loads(run("--version").stdout)["version"] == "0.1.0"
    assert run("init","--db",str(db)).returncode == 0
    assert run("register-trace","--db",str(db),"--trace-id","t","--session-id","s","--created-at","1").returncode == 0
    report=json.loads(run("recurrence","--db",str(db)).stdout)
    assert "lessons" not in report and report["shadow_only"] is True
    assert json.loads(run("verify","--db",str(db)).stdout)["ok"] is True

def test_capture_pytest_json_stdin_is_count_only_and_idempotent(tmp_path):
    db=tmp_path/"x.db"; run("init","--db",str(db)); run("register-trace","--db",str(db),"--trace-id","t","--created-at","1")
    payload={"trace_id":"t","tool_call_id":"call","tool_name":"terminal","tool_arguments":{"command":"pytest -q","background":False,"canary":"SECRET"},"tool_result":{"exit_code":0,"output":"SECRET"}}
    first=run("capture-pytest","--db",str(db),stdin=json.dumps(payload)); second=run("capture-pytest","--db",str(db),stdin=json.dumps(payload))
    assert first.returncode==second.returncode==0 and json.loads(first.stdout)==json.loads(second.stdout)=={"captured":True,"event_type":"verification_passed"}
    assert "SECRET" not in first.stdout+first.stderr

def test_fixed_error_codes_and_no_unsafe_commands(tmp_path):
    bad=run("capture-pytest","--db",str(tmp_path/"x"),stdin="{")
    assert bad.returncode==2 and json.loads(bad.stdout)["error"]=="invalid_json"
    rejected=run("capture-pytest","--db",str(tmp_path/"x"),stdin=json.dumps({}))
    assert rejected.returncode==3
    help_text=run("--help").stdout
    assert "append-event" not in help_text and "activate" not in help_text and "list-events" not in help_text

def test_demo_is_deterministic_count_only():
    a=run("demo");b=run("demo")
    assert a.returncode==b.returncode==0 and a.stdout==b.stdout
    blob=a.stdout
    assert "trace_id" not in blob and "session_id" not in blob and "CANARY" not in blob
