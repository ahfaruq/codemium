#!/usr/bin/env python3
"""Narrow native Codex mutation interception, not a shell security boundary."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from execution_guard import latest_observations, load_state, unresolved_contradictions
import project_brain_gate as lifecycle


def mutation_kind(payload: dict) -> str | None:
    name = str(payload.get("tool_name", "")).lower()
    if name == "apply_patch":
        return "edit"
    if name != "bash":
        return None
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if not isinstance(command, str):
        return None
    # Deliberately recognize only simple, unambiguous command prefixes.
    # Compound shell, wrappers, custom scripts and MCP are not guaranteed.
    if re.match(r"^\s*(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?build(?:\s|$)", command):
        return "build"
    if re.match(r"^\s*(?:git\s+push|vercel\s+deploy|firebase\s+deploy|kubectl\s+apply)(?:\s|$)", command):
        return "deploy"
    return None


def deny(reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
            "permissionDecision": "deny", "permissionDecisionReason": reason}}


def evaluate(payload: dict) -> dict:
    if payload.get("hook_event_name") != "PreToolUse":
        return {}
    kind = mutation_kind(payload)
    session = str(payload.get("session_id") or "")
    turn = str(payload.get("turn_id") or "")
    if not kind or not session or not turn or not payload.get("cwd"):
        return {}
    context = lifecycle.project_context(payload["cwd"])
    root = Path(context["runtime_git_root"] or context["canonical_project_root"])
    canonical = Path(context["canonical_project_root"])
    # Do not carry an old task's blockers into an unrelated prompt or worktree.
    gate = lifecycle.read_json(lifecycle.gate_path(canonical, session, turn))
    if not gate or gate.get("status") != "pending":
        return {}
    active = lifecycle.read_json(root / ".codemium" / "tasks" / "active.json")
    if not active or not active.get("id") or not active.get("created_at"):
        return {}
    if active["created_at"] < gate.get("created_at", ""):
        return {}
    mode = str(active.get("type", "")).upper()
    state = load_state(root)
    if state.get("task_id") != active["id"]:
        if mode in {"FIX", "REVIEW"} and kind == "edit":
            return deny("Codemium: start Execution Guard and record material evidence before editing.")
        return {}
    if unresolved_contradictions(state):
        return deny("Codemium: resolve material evidence contradictions before mutation.")
    if mode in {"FIX", "REVIEW"} and kind == "edit":
        if not any(o.get("material", True) and o.get("normalized_value") is not None
                   for o in latest_observations(state)):
            return deny("Codemium: record material source/runtime evidence before editing.")
    return {}


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        print(json.dumps(evaluate(payload) if isinstance(payload, dict) else {}))
    except (OSError, ValueError, TypeError, KeyError):
        # Surface failure, never misrepresent uncovered actions as enforced.
        print(json.dumps({"systemMessage": "Codemium pre-tool evidence check unavailable; enforcement not confirmed."}))


if __name__ == "__main__":
    main()
