#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "hooks"))
sys.path.insert(0, str(PLUGIN / "engine"))
import project_brain_gate as lifecycle
from execution_guard import start, add_observation


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        active=root/".codemium/tasks/active.json"
        lifecycle.begin_gate(root,"session","turn")
        lifecycle.atomic_json(active,{"id":"T1","type":"FIX","created_at":lifecycle.now_iso()})
        payload={"hook_event_name":"PreToolUse","tool_name":"apply_patch","cwd":str(root),
                 "session_id":"session","turn_id":"turn","tool_input":{"command":"patch"}}
        def invoke(**changes):
            p=subprocess.run([sys.executable,"-c",
                "import os,runpy; runpy.run_path(os.path.join(os.environ['PLUGIN_ROOT'],'hooks','execution_pre_tool.py'), run_name='__main__')"],
                env={**os.environ,"PLUGIN_ROOT":str(PLUGIN)},cwd=root,
                input=json.dumps({**payload,**changes}),capture_output=True,text=True,check=True)
            return json.loads(p.stdout)
        def denied(value):
            return value.get("hookSpecificOutput",{}).get("permissionDecision") == "deny"
        assert denied(invoke())
        start(root,"T1","FIX")
        assert denied(invoke())
        add_observation(root,"menu","open","dom",True)
        assert not denied(invoke())
        add_observation(root,"menu","open","screenshot",False,stabilized=False)
        assert denied(invoke())
        assert denied(invoke(tool_name="Bash",tool_input={"command":"npm run build"}))
        assert not denied(invoke(tool_name="Bash",tool_input={"command":"git status"}))
        assert not denied(invoke(turn_id="other"))
        add_observation(root,"menu","open","screenshot",True,stabilized=True)
        assert not denied(invoke())
    print("PASS: native pre-tool payload fixture")


if __name__ == "__main__":
    main()
