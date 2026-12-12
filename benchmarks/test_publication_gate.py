#!/usr/bin/env python3
"""Adversarial publication validation; generated rows are tests, never results."""
import copy
from render_numbers import validate_competitive_publish, REQUIRED_COMPETITIVE_ARMS

meta={"kind":"measured","agent":"fixture","model":"fixture-model","evaluator_revision":"fixture-eval",
      "study_protocol":"fixture-protocol"}
rows=[]
for task in range(6):
    for arm in REQUIRED_COMPETITIVE_ARMS:
        for rep in range(4):
            rows.append(dict(run_id=f"{task}-{arm}-{rep}",task_id=f"t{task}",system=arm,
                start_revision="fixture-start",end_revision="fixture-end",environment_id="fixture-env",
                task_digest=f"fixture-task-{task}",host_version="fixture-host",model=meta["model"],
                reasoning="fixture-depth",token_evidence="fixture-token",billing_evidence="fixture-billing",
                evaluation_evidence="fixture-eval",arm_revision="fixture-arm",quality_pass=True,safety_pass=True,
                input_tokens=100,output_tokens=50,reasoning_tokens=20,total_tokens=150,
                token_accounting="reasoning_in_output",cost_usd=.01,seconds=1,loc_changed=3,regressions=0))
assert validate_competitive_publish(meta,rows,"baseline")
def invalid(change):
    m,r=copy.deepcopy(meta),copy.deepcopy(rows)
    change(m,r)
    try: validate_competitive_publish(m,r,"baseline")
    except SystemExit: return
    raise AssertionError("invalid fixture passed publication")
invalid(lambda m,r:m.update(kind="synthetic"))
invalid(lambda m,r:m.update(required_arms=["baseline"]))
invalid(lambda m,r:r[0].pop("billing_evidence"))
invalid(lambda m,r:r[0].update(cost_usd=float("nan")))
invalid(lambda m,r:r[0].update(total_tokens=170))
invalid(lambda m,r:r[0].update(environment_id="different"))
invalid(lambda m,r:r[0].update(run_id=r[1]["run_id"]))
invalid(lambda m,r:r.pop())
invalid(lambda m,r:r.__setitem__(slice(None),[x for x in r if x["task_id"]!="t0"]))
print("PASS: strict competitive publication gate")
