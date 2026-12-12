#!/usr/bin/env python3
"""Measure helper overhead on reproducible synthetic repositories, not agent savings."""
from __future__ import annotations
import json
import math
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "plugins/codemium/engine"
sys.path.insert(0,str(ENGINE))
from common import repo_state


def summary(samples):
    ordered=sorted(samples)
    return {"n":len(samples),"p50_ms":round(statistics.median(samples),2),
            "p95_ms":round(ordered[math.ceil(.95*len(ordered))-1],2)}


def measure(fn,n):
    values=[]
    for _ in range(n):
        before=time.perf_counter()
        fn()
        values.append((time.perf_counter()-before)*1000)
    return summary(values)


def git(root,*args):
    subprocess.run(["git","-C",str(root),*args],check=True,
                   stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)


def run_case(count):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        git(root,"init","-q")
        git(root,"config","user.email","fixture@example.com")
        git(root,"config","user.name","Fixture")
        for i in range(count):
            (root/f"module_{i}.py").write_text(f"def f_{i}(): return {i}\n",encoding="utf-8")
        git(root,"add",".")
        git(root,"commit","-qm","fixture")
        def graph():
            subprocess.run([sys.executable,str(ENGINE/"repo_graph.py"),"build","--root",str(root)],
                           check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        cold=measure(graph,1)
        warm=measure(graph,5)
        clean=measure(lambda:repo_state(root),20)
        (root/"untracked.bin").write_bytes(b"x"*1024*1024)
        dirty=measure(lambda:repo_state(root),20)
        return {"source_files":count,"graph_cold":cold,"graph_warm":warm,
                "fingerprint_clean":clean,"fingerprint_untracked_1MiB":dirty}


if __name__=="__main__":
    print(json.dumps({"kind":"measured_helper_overhead","scope":"synthetic fixture; not competitive agent performance",
                      "cases":[run_case(40),run_case(400)]},indent=2))
