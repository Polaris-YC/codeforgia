import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from . import dispatch, workflow
from .policy import MODEL, ROLES, load_policy, waves


def summary(path, state):
    return {
        "run": str(path),
        "wave": state["wave"] + 1,
        "head": state["head"],
        "branch": state.get("branch"),
        "integration": state.get("integration"),
        "worktrees": [state[k] for k in ("baseline_dir", "integration_dir") if k in state],
        "tasks": {
            k: {
                name: t[name] for name in ("role", "cwd", "attempts", "reason", "exception") if name in t
            }
            for k, t in state["tasks"].items()
        },
    }


def execute(args):
    cmd = args.cmd
    if cmd == "roles":
        return {"model": MODEL, "efforts": ROLES}
    if cmd in ("plan", "start"):
        plan = workflow.parse(args.plan.read_text())
        if cmd == "plan":
            return {"waves": waves(plan, load_policy(args.policy))}
        path = workflow.start(args.repo, plan, args.policy, args.baseline)
    else:
        path = args.run
    if cmd == "agent":
        with workflow.locked(path) as (state, policy):
            packet = workflow.ticket(state, args.task)
        response = dispatch.invoke(packet)
    with workflow.locked(path) as (state, policy):
        if cmd == "next":
            packet = workflow.ticket(state, args.task)
            return {"prompt": dispatch.prompt(packet), **packet}
        if cmd == "submit":
            response = workflow.parse(args.reply.read_text() if args.reply else sys.stdin.read())
        if cmd in ("agent", "submit"):
            workflow.submit(state, policy, args.task, response)
        if cmd == "recheck":
            workflow.recheck(state, policy, args.task)
        if cmd == "advance":
            workflow.advance(state, policy)
        if cmd == "ratchet":
            counts = Counter(f["kind"] for t in state["tasks"].values() for f in t["failures"])
            decisions = [d for t in state["tasks"].values() for d in t["decisions"]]
            return {"counts": dict(counts), "decisions": decisions, "write_policy": False}
        return summary(path, state)


def main():
    parser = argparse.ArgumentParser(
        prog="forgia", description="CodeForgia • local verification and routing"
    )
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("roles")
    for name in ("plan", "start"):
        sub = commands.add_parser(name)
        sub.add_argument("plan", type=Path)
        sub.add_argument("--policy", type=Path, required=True)
        if name == "start":
            sub.add_argument("--repo", type=Path, default=Path.cwd())
            sub.add_argument("--baseline", action="store_true")
    for name in ("status", "next", "submit", "agent", "recheck", "advance", "ratchet"):
        sub = commands.add_parser(name)
        sub.add_argument("run", type=Path)
        if name in ("next", "submit", "agent", "recheck"):
            sub.add_argument("task")
        if name == "submit":
            sub.add_argument("reply", type=Path, nargs="?")
    try:
        result = execute(parser.parse_args())
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"forgia: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args_failed(result):
        sys.exit(1)


def args_failed(result):
    return any(t["role"] == "blocked" for t in result.get("tasks", {}).values()) or bool(
        result.get("integration") and not result.get("branch")
    )
