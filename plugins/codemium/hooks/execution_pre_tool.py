#!/usr/bin/env python3
"""Native pre/post tool discipline for explicitly activated Codemium turns.

Not a shell sandbox. Unsupported tool paths remain outside its coverage.
Raw commands, tool responses and secrets are not persisted by this hook.
"""
from __future__ import annotations
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
from execution_guard import gate_action, latest_observations, load_state, record_native_completion
import project_brain_gate as lifecycle


def mutation_kind(payload: dict) -> str | None:
    name=str(payload.get("tool_name","")).lower()
    if name=="apply_patch":
        return "edit"
    # Explicit write tools and a narrow set of familiar Bash commands only.
    if re.fullmatch(r"mcp__filesystem__(?:write_file|edit_file|move_file|create_directory)",name):
        return "edit"
    if name!="bash":
        return None
    tool_input=payload.get("tool_input")
    command=tool_input.get("command") if isinstance(tool_input,dict) else None
    if not isinstance(command,str):
        return None
    if re.match(r"^\s*(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?build(?:\s|$)",command):
        return "build"
    if re.match(r"^\s*(?:git\s+push|vercel\s+deploy|firebase\s+deploy|kubectl\s+apply)(?:\s|$)",command):
        return "deploy"
    return None


def deny(reason: str) -> dict:
    return {"hookSpecificOutput":{"hookEventName":"PreToolUse",
            "permissionDecision":"deny","permissionDecisionReason":reason}}


def evaluate(payload: dict) -> dict:
    event=payload.get("hook_event_name")
    if event not in {"PreToolUse","PostToolUse"}:
        return {}
    kind=mutation_kind(payload)
    session=str(payload.get("session_id") or "")
    turn=str(payload.get("turn_id") or "")
    if not kind or not session or not turn or not payload.get("cwd"):
        return {}
    context=lifecycle.project_context(payload["cwd"])
    root=Path(context["runtime_git_root"] or context["canonical_project_root"])
    canonical=Path(context["canonical_project_root"])
    gate=lifecycle.read_json(lifecycle.gate_path(canonical,session,turn))
    if not gate:
        return {}
    pre=event=="PreToolUse"
    if gate.get("fast_path"):
        return deny("Codemium: memory-only turn cannot perform this engineering mutation.") if pre else {}
    if gate.get("status")!="pending":
        return deny("Codemium: this turn's persistence gate is already finalized; complete the turn before another mutation.") if pre else {}
    active=lifecycle.read_json(root/".codemium/tasks/active.json")
    bound={"session_id":session,"turn_id":turn}
    if not active or active.get("host_turn")!=bound:
        return deny("Codemium: compile the active engineering task with this turn's --session-id and --turn-id before mutation.") if pre else {}
    state=load_state(root)
    if state.get("task_id")!=active.get("id"):
        return deny("Codemium: initialize this task's Execution Guard before mutation.") if pre else {}
    mode=str(active.get("type","")).upper()
    material=any(o.get("material",True) and o.get("normalized_value") is not None
                 for o in latest_observations(state))
    # Hash only the identity of the exact operation, not raw command/response.
    tool_input=payload.get("tool_input")
    identity=json.dumps([payload.get("tool_name"),payload.get("cwd"),tool_input],
                         sort_keys=True,separators=(",",":"),ensure_ascii=True)
    target="native:"+hashlib.sha256(identity.encode()).hexdigest()
    if not pre:
        if kind in {"build","deploy"} and payload.get("tool_use_id") and "tool_response" in payload:
            record_native_completion(root,kind,target,str(payload["tool_use_id"]))
        return {}
    result=gate_action(root,action=kind,target=target,mutation=True,
                       ui_sensitive=bool(active.get("execution_policy",{}).get("ui_stabilization_required")),
                       basis=["evidence"] if material else (["task"] if mode not in {"FIX","REVIEW"} else []))
    if not result["allowed"]:
        return deny("Codemium: "+"; ".join(result["blockers"]))
    return {}


def main() -> None:
    payload={}
    try:
        payload=json.load(sys.stdin)
        print(json.dumps(evaluate(payload) if isinstance(payload,dict) else {}))
    except (OSError,ValueError,TypeError,KeyError):
        # A broken guard must not silently permit a recognized mutation in a
        # known activated turn. Unknown/uncovered tools remain unaffected.
        if isinstance(payload,dict) and payload.get("hook_event_name")=="PreToolUse" and mutation_kind(payload):
            print(json.dumps(deny("Codemium evidence check failed; inspect task/guard state before retrying.")))
        else:
            print(json.dumps({"systemMessage":"Codemium execution check unavailable; enforcement not confirmed."}))


if __name__=="__main__":
    main()
