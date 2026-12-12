#!/usr/bin/env python3
"""Actual Codex CLI + installed plugin; local scripted model, zero paid inference."""
from __future__ import annotations

import gzip
import json
import os
import shlex
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]


def run(args, cwd, env):
    result=subprocess.run([str(x) for x in args],cwd=cwd,env=env,
                          capture_output=True,text=True,timeout=120)
    if result.returncode:
        raise AssertionError(f"{args[0]} failed ({result.returncode}):\n{result.stdout[-6000:]}\n{result.stderr[-6000:]}")
    return result.stdout


def main():
    with tempfile.TemporaryDirectory(prefix="codemium-native-") as td:
        base=Path(td)
        workspace=base/"repo"
        workspace.mkdir()
        home=base/"codex-home"
        home.mkdir()
        env={**os.environ,"CODEX_HOME":str(home)}
        for key in ("OPENAI_API_KEY","OPENAI_BASE_URL","OPENAI_ORG_ID","OPENAI_PROJECT_ID","CODEX_API_KEY"):
            env.pop(key,None)
        for args in (["git","init","-q"],["git","config","user.email","fixture@example.invalid"],
                     ["git","config","user.name","Fixture"]):
            run(args,workspace,env)
        (workspace/"package.json").write_text(json.dumps({"name":"codemium-native-fixture",
            "scripts":{"build":"node -e \"require('fs').appendFileSync('count.txt','built\\\\n')\""}}),encoding="utf-8")
        run(["git","add","package.json"],workspace,env)
        run(["git","commit","-qm","fixture"],workspace,env)
        print(run(["codex","--version"],workspace,env).strip())
        run(["codex","plugin","marketplace","add",ROOT],workspace,env)
        run(["codex","plugin","add","codemium@codemium"],workspace,env)
        assert "codemium" in run(["codex","plugin","list","--json"],workspace,env)
        requests=[]
        errors=[]

        def gate():
            paths=list((workspace/".codemium/runtime/persistence-gates").glob("*.json"))
            assert len(paths)==1, f"expected real UserPromptSubmit gate, found {paths}"
            return json.loads(paths[0].read_text(encoding="utf-8"))

        def command_for(step):
            if step in (0,2,3):
                return "npm run build"
            current=gate()
            binding=["--session-id",current["session_id"],"--turn-id",current["turn_id"]]
            if step==1:
                return shlex.join([sys.executable,str(ROOT/"plugins/codemium/engine/task_compiler.py"),
                                   "--root",str(workspace),"--request","Build fixture",*binding])
            if step==4:
                return shlex.join([sys.executable,str(ROOT/"plugins/codemium/hooks/project_brain_gate.py"),
                                   "finalize","--root",str(workspace),*binding,"--knowledge-json","[]"])
            return None

        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_GET(self):
                if self.path.endswith("/models"):
                    payload=json.dumps({"object":"list","data":[]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type","application/json")
                    self.send_header("Content-Length",str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                else:
                    self.send_error(404)
            def do_POST(self):
                if not self.path.endswith("/responses"):
                    self.send_error(404)
                    return
                raw=self.rfile.read(int(self.headers.get("Content-Length","0")))
                if self.headers.get("Content-Encoding")=="gzip":
                    raw=gzip.decompress(raw)
                # Record request count only; never persist model input or credentials.
                try:
                    body=json.loads(raw)
                    step=len(requests)
                    requests.append(step)
                    command=command_for(step)
                    rid=f"resp-{step}"
                    if command is None:
                        item={"type":"message","role":"assistant","id":"msg-final",
                              "content":[{"type":"output_text","text":"native fixture completed"}]}
                    else:
                        item={"type":"function_call","name":"exec_command","call_id":f"call-{step}",
                              "arguments":json.dumps({"cmd":command,"workdir":str(workspace),
                                                      "yield_time_ms":1000})}
                    events=[{"type":"response.created","response":{"id":rid}},
                            {"type":"response.output_item.done","item":item},
                            {"type":"response.completed","response":{"id":rid,"usage":{
                                "input_tokens":1,"input_tokens_details":None,"output_tokens":1,
                                "output_tokens_details":None,"total_tokens":2}}}]
                    data="".join("event: "+event["type"]+"\ndata: "+json.dumps(event)+"\n\n" for event in events).encode()
                    self.send_response(200)
                    self.send_header("Content-Type","text/event-stream")
                    self.send_header("Content-Length",str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except Exception as exc:
                    errors.append(str(exc))
                    self.send_error(500,"fixture error")
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        url=f"http://127.0.0.1:{server.server_port}/v1"
        provider='model_providers.fixture={name="fixture",base_url="'+url+'",wire_api="responses",requires_openai_auth=false,supports_websockets=false,request_max_retries=0,stream_max_retries=0}'
        try:
            # Trust bypass is only for this isolated, source-reviewed test.
            # The workspace-write sandbox stays enabled.
            output=run(["codex","exec","--json","--ephemeral","--sandbox","workspace-write",
                        "--dangerously-bypass-hook-trust","-c",'model_provider="fixture"',
                        "-c",provider,"-m","gpt-6.2-sol",
                        "@Codemium Build the isolated fixture using the scripted test."],workspace,env)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
        assert not errors,errors
        assert len(requests)>=6,requests
        assert (workspace/"count.txt").exists(),output[-12000:]
        assert (workspace/"count.txt").read_text().splitlines()==["built"],output[-12000:]
        state=json.loads((workspace/".codemium/runtime/execution-intelligence.json").read_text())
        assert len(state.get("native_completions",[]))==1,state
        assert any(not g.get("allowed") and "no evidence or repository-state delta" in " ".join(g.get("blockers",[]))
                   for g in state["gate_decisions"]),state
        assert gate()["status"]=="none",gate()
        run(["codex","plugin","remove","codemium@codemium"],workspace,env)
        print("PASS: native CLI install, current-turn allow/deny, repeated build prevention, Stop finalization, uninstall")


if __name__=="__main__":
    main()
